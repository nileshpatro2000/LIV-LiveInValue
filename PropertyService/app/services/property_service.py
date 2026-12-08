import asyncio
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import case, delete, exists, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.integrations.supabase_storage import SupabaseStorage
from app.models.property import (
    Amenity,
    ListingStatus,
    Property,
    PropertyAmenity,
    PropertyImage,
    PropertyReviewSummary,
    PropertyVisitEvent,
    PropertyType,
    Room,
    RoomAmenity,
    RoomImage,
    RoomType,
    SavedProperty,
)
from app.services.idempotency import execute_idempotently
from app.schemas.property import (
    PropertyCreate,
    PropertyPatch,
    PropertyRead,
    PropertyDiscoveryRead,
    RoomCreate,
    RoomPatch,
    RoomRead,
    SearchFilters,
    SearchRoomRead,
    validate_patch_nulls,
)
from app.security.auth import Principal
from app.services.freshness import freshness_expressions, freshness_for_room
from app.services.inventory_service import InventoryService


class PropertyService:
    def __init__(
        self,
        settings: Settings,
        storage: SupabaseStorage,
        inventory: InventoryService,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.inventory = inventory

    async def create_property(
        self,
        session: AsyncSession,
        principal: Principal,
        payload: PropertyCreate,
        idempotency_key: str,
    ) -> dict:
        async def create() -> dict:
            now = datetime.now(timezone.utc)
            values = payload.model_dump()
            amenity_ids = values.pop("amenity_ids")
            values.update(owner_id=principal.user_id, details_verified_at=now)
            property_row = Property(**values)
            session.add(property_row)
            await session.flush()
            await self._replace_property_amenities(session, property_row.id, amenity_ids)
            return await self._property_read(session, property_row)

        return await execute_idempotently(
            session,
            "property:create",
            idempotency_key,
            {"owner_id": str(principal.user_id), "body": payload.model_dump(mode="json")},
            create,
        )

    async def get_property(
        self,
        session: AsyncSession,
        property_id: uuid.UUID,
        principal: Principal | None,
    ) -> dict:
        property_row = await self._get_property_row(session, property_id)
        self._require_visible(property_row, principal)
        return await self._property_read(session, property_row)

    async def record_visit(
        self,
        session: AsyncSession,
        event_id: uuid.UUID,
        property_id: uuid.UUID | None,
    ) -> dict[str, bool]:
        async with session.begin():
            if property_id is not None:
                is_published = await session.scalar(
                    select(Property.id).where(
                        Property.id == property_id,
                        Property.listing_status == ListingStatus.PUBLISHED,
                        Property.deleted_at.is_(None),
                    )
                )
                if is_published is None:
                    raise AppError("NOT_FOUND", "Published listing was not found.", 404)

            await session.execute(
                insert(PropertyVisitEvent)
                .values(event_id=event_id, property_id=property_id)
                .on_conflict_do_nothing()
            )
        return {"recorded": True}

    async def patch_property(
        self,
        session: AsyncSession,
        principal: Principal,
        property_id: uuid.UUID,
        payload: PropertyPatch,
    ) -> dict:
        validate_patch_nulls(
            payload,
            {"description", "address_line2", "latitude", "longitude", "contact_phone"},
        )
        values = payload.model_dump(exclude_unset=True)
        amenity_ids = values.pop("amenity_ids", None)
        async with session.begin():
            property_row = await self._owned_property(session, property_id, principal.user_id, lock=True)
            for key, value in values.items():
                setattr(property_row, key, value)
            if amenity_ids is not None:
                await self._replace_property_amenities(session, property_id, amenity_ids)
            if values:
                property_row.details_verified_at = datetime.now(timezone.utc)
                property_row.updated_at = property_row.details_verified_at
            elif amenity_ids is not None:
                property_row.details_verified_at = datetime.now(timezone.utc)
                property_row.updated_at = property_row.details_verified_at
            await session.flush()
        return await self._property_read(session, property_row)

    async def archive_property(
        self,
        session: AsyncSession,
        principal: Principal,
        property_id: uuid.UUID,
    ) -> dict:
        async with session.begin():
            property_row = await self._owned_property(session, property_id, principal.user_id, lock=True)
            now = datetime.now(timezone.utc)
            property_row.listing_status = ListingStatus.ARCHIVED
            property_row.deleted_at = now
            property_row.updated_at = now
        return {"archived": True, "property_id": property_id}

    async def publish_property(
        self,
        session: AsyncSession,
        principal: Principal,
        property_id: uuid.UUID,
    ) -> dict:
        async with session.begin():
            property_row = await self._owned_property(session, property_id, principal.user_id, lock=True)
            rooms = await self._validate_publish(session, property_row)
            now = datetime.now(timezone.utc)
            property_row.listing_status = ListingStatus.PUBLISHED
            property_row.details_verified_at = now
            property_row.updated_at = now
            for room in rooms:
                room.listing_status = ListingStatus.PUBLISHED
                room.updated_at = now
            await session.flush()
        return await self._property_read(session, property_row)

    async def create_room(
        self,
        session: AsyncSession,
        principal: Principal,
        property_id: uuid.UUID,
        payload: RoomCreate,
        idempotency_key: str,
    ) -> dict:
        async def create() -> dict:
            now = datetime.now(timezone.utc)
            property_row = await self._owned_property(session, property_id, principal.user_id, lock=True)
            status = (
                ListingStatus.PUBLISHED
                if property_row.listing_status == ListingStatus.PUBLISHED
                else ListingStatus.DRAFT
            )
            values = payload.model_dump()
            amenity_ids = values.pop("amenity_ids")
            room = Room(
                property_id=property_id,
                **values,
                listing_status=status,
                details_verified_at=now,
                rent_verified_at=now,
                availability_verified_at=now,
            )
            session.add(room)
            await session.flush()
            await self._replace_room_amenities(session, room.id, amenity_ids)
            return await self._room_read(session, room, property_row)

        return await execute_idempotently(
            session,
            "property:room:create",
            idempotency_key,
            {
                "owner_id": str(principal.user_id),
                "property_id": str(property_id),
                "body": payload.model_dump(mode="json"),
            },
            create,
        )

    async def get_room(
        self,
        session: AsyncSession,
        room_id: uuid.UUID,
        principal: Principal | None,
    ) -> dict:
        room, property_row = await self._get_room_and_property(session, room_id)
        self._require_visible(property_row, principal, room)
        return await self._room_read(session, room, property_row)

    async def patch_room(
        self,
        session: AsyncSession,
        principal: Principal,
        room_id: uuid.UUID,
        payload: RoomPatch,
    ) -> dict:
        validate_patch_nulls(payload, {"title", "description", "floor_number", "available_from"})
        values = payload.model_dump(exclude_unset=True)
        amenity_ids = values.pop("amenity_ids", None)
        async with session.begin():
            room = await self._owned_room(session, room_id, principal.user_id, lock=True)
            if "total_beds" in values and values["total_beds"] is not None:
                minimum_beds = room.occupied_beds + room.reserved_beds
                if values["total_beds"] < minimum_beds:
                    raise AppError(
                        "ROOM_CAPACITY_UNAVAILABLE",
                        "Total beds cannot be lower than occupied and reserved beds.",
                        409,
                        {"minimum_total_beds": minimum_beds},
                    )
            for key, value in values.items():
                setattr(room, key, value)
            if amenity_ids is not None:
                await self._replace_room_amenities(session, room_id, amenity_ids)
            now = datetime.now(timezone.utc)
            detail_fields = {
                "room_number",
                "title",
                "description",
                "room_type",
                "floor_number",
                "furnishing_status",
                "has_attached_bathroom",
                "has_balcony",
            }
            if detail_fields.intersection(values) or amenity_ids is not None:
                room.details_verified_at = now
            if {"monthly_rent_paise", "security_deposit_paise", "booking_deposit_paise"}.intersection(values):
                room.rent_verified_at = now
            if "available_from" in values:
                room.availability_verified_at = now
            if "total_beds" in values:
                room.availability_verified_at = now
            if values:
                room.updated_at = now
            elif amenity_ids is not None:
                room.updated_at = now
            await session.flush()
            property_row = await self._get_property_row(session, room.property_id)
        return await self._room_read(session, room, property_row)

    async def list_property_rooms(
        self,
        session: AsyncSession,
        property_id: uuid.UUID,
        principal: Principal | None,
        page: int,
        page_size: int,
        available_only: bool = False,
    ) -> dict:
        if available_only:
            await self.inventory.expire_holds(
                session, self.settings.inventory_cleanup_batch_size
            )
        property_row = await self._get_property_row(session, property_id)
        visible = self._is_owner_or_admin(property_row, principal)
        if not visible and property_row.listing_status != ListingStatus.PUBLISHED:
            raise AppError("NOT_FOUND", "Property was not found.", 404)
        conditions = [Room.property_id == property_id, Room.deleted_at.is_(None)]
        if not visible:
            conditions.append(Room.listing_status == ListingStatus.PUBLISHED)
        if available_only:
            conditions.append(
                Room.total_beds - Room.occupied_beds - Room.reserved_beds > 0
            )
        total = await session.scalar(select(func.count()).select_from(Room).where(*conditions)) or 0
        rooms = (
            await session.scalars(
                select(Room)
                .where(*conditions)
                .order_by(Room.room_number, Room.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = [await self._room_read(session, room, property_row) for room in rooms]
        return self._page(items, page, page_size, total)

    async def list_owner_properties(
        self,
        session: AsyncSession,
        principal: Principal,
        page: int,
        page_size: int,
    ) -> dict:
        conditions = [Property.owner_id == principal.user_id, Property.deleted_at.is_(None)]
        total = await session.scalar(select(func.count()).select_from(Property).where(*conditions)) or 0
        rows = (
            await session.scalars(
                select(Property)
                .where(*conditions)
                .order_by(Property.updated_at.desc(), Property.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = [await self._property_read(session, row) for row in rows]
        return self._page(items, page, page_size, total)

    async def owner_inventory(
        self,
        session: AsyncSession,
        principal: Principal,
    ) -> dict:
        properties = (
            await session.scalars(
                select(Property)
                .where(Property.owner_id == principal.user_id, Property.deleted_at.is_(None))
                .order_by(Property.name, Property.id)
            )
        ).all()
        items = []
        for property_row in properties:
            rooms = (
                await session.scalars(
                    select(Room)
                    .where(Room.property_id == property_row.id, Room.deleted_at.is_(None))
                    .order_by(Room.room_number, Room.id)
                )
            ).all()
            items.append(
                {
                    "property_id": property_row.id,
                    "property_name": property_row.name,
                    "listing_status": property_row.listing_status.value,
                    "rooms": [
                        await self._room_read(session, room, property_row) for room in rooms
                    ],
                }
            )
        return {"items": items, "total": len(items)}

    async def list_amenities(self, session: AsyncSession) -> list[dict]:
        rows = (
            await session.scalars(
                select(Amenity).where(Amenity.is_active.is_(True)).order_by(Amenity.category, Amenity.name)
            )
        ).all()
        return [self._amenity_data(item) for item in rows]

    async def search(
        self,
        session: AsyncSession,
        filters: SearchFilters,
        page: int,
        page_size: int,
    ) -> dict:
        await self.inventory.expire_holds(session, self.settings.inventory_cleanup_batch_size)
        query, _, freshness = self._search_query(filters)
        count_query = select(func.count()).select_from(query.subquery())
        total = await session.scalar(count_query) or 0
        order = self._search_order(filters.sort, freshness)
        rows = (
            await session.execute(
                query.order_by(*order)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = await self._search_items(session, rows)
        return self._page(items, page, page_size, total)

    async def discover_properties(
        self,
        session: AsyncSession,
        filters: SearchFilters,
        page: int,
        page_size: int,
    ) -> dict:
        await self.inventory.expire_holds(session, self.settings.inventory_cleanup_batch_size)
        room_query, _, _ = self._search_query(filters)
        grouped_query = room_query.with_only_columns(
            Property.id,
            Property.name,
            Property.property_type,
            Property.gender_preference,
            Property.locality,
            Property.city,
            func.min(Room.monthly_rent_paise).label("min_rent_paise"),
            func.max(Room.monthly_rent_paise).label("max_rent_paise"),
            func.count(Room.id).label("available_room_count"),
            func.sum(Room.total_beds - Room.occupied_beds - Room.reserved_beds).label("available_beds"),
            func.coalesce(PropertyReviewSummary.average_rating, Decimal("0.00")).label("average_rating"),
            func.coalesce(PropertyReviewSummary.review_count, 0).label("review_count"),
        ).group_by(
            Property.id,
            Property.name,
            Property.property_type,
            Property.gender_preference,
            Property.locality,
            Property.city,
            PropertyReviewSummary.average_rating,
            PropertyReviewSummary.review_count,
        )
        total = await session.scalar(
            select(func.count()).select_from(grouped_query.subquery())
        ) or 0

        if filters.sort == "rent_asc":
            ordering = [func.min(Room.monthly_rent_paise).asc(), Property.id]
        elif filters.sort == "rent_desc":
            ordering = [func.max(Room.monthly_rent_paise).desc(), Property.id]
        elif filters.sort == "rating_desc":
            ordering = [
                func.coalesce(PropertyReviewSummary.average_rating, 0).desc(),
                func.coalesce(PropertyReviewSummary.review_count, 0).desc(),
                Property.id,
            ]
        else:
            ordering = [func.max(Room.details_verified_at).desc().nulls_last(), Property.id]

        rows = (
            await session.execute(
                grouped_query.order_by(*ordering)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        property_ids = [row[0] for row in rows]
        cover_images = await self._cover_images(session, property_ids)
        image_paths = [image.storage_path for image in cover_images.values()]
        image_urls = await self._signed_urls(image_paths)

        items = []
        for row in rows:
            (
                property_id,
                property_name,
                property_type,
                gender_preference,
                locality,
                city,
                min_rent_paise,
                max_rent_paise,
                available_room_count,
                available_beds,
                average_rating,
                review_count,
            ) = row
            cover_image = cover_images.get(property_id)
            item = {
                "property_id": property_id,
                "property_name": property_name,
                "property_type": property_type,
                "gender_preference": gender_preference,
                "locality": locality,
                "city": city,
                "cover_image_url": image_urls.get(cover_image.storage_path) if cover_image else None,
                "min_rent_paise": min_rent_paise,
                "max_rent_paise": max_rent_paise,
                "available_room_count": available_room_count,
                "available_beds": available_beds,
                "average_rating": average_rating,
                "review_count": review_count,
            }
            items.append(
                PropertyDiscoveryRead.model_validate(item).model_dump(mode="json")
            )
        return self._page(items, page, page_size, total)

    async def internal_search(
        self,
        session: AsyncSession,
        filters: SearchFilters,
        limit: int,
    ) -> list[dict]:
        await self.inventory.expire_holds(session, self.settings.inventory_cleanup_batch_size)
        query, _, freshness = self._search_query(filters)
        rows = (
            await session.execute(
                query.order_by(*self._search_order(filters.sort, freshness)).limit(limit)
            )
        ).all()
        return await self._search_items(session, rows, include_images=False)

    async def save_property(
        self,
        session: AsyncSession,
        principal: Principal,
        property_id: uuid.UUID,
    ) -> dict:
        async with session.begin():
            property_row = await session.scalar(
                select(Property).where(
                    Property.id == property_id,
                    Property.deleted_at.is_(None),
                    Property.listing_status == ListingStatus.PUBLISHED,
                )
            )
            if property_row is None:
                raise AppError("NOT_FOUND", "Property was not found.", 404)
            statement = insert(SavedProperty).values(
                tenant_id=principal.user_id,
                property_id=property_id,
            ).on_conflict_do_nothing(index_elements=["tenant_id", "property_id"])
            await session.execute(statement)
        return {"property_id": property_id, "saved": True}

    async def unsave_property(
        self,
        session: AsyncSession,
        principal: Principal,
        property_id: uuid.UUID,
    ) -> dict:
        async with session.begin():
            await session.execute(
                delete(SavedProperty).where(
                    SavedProperty.tenant_id == principal.user_id,
                    SavedProperty.property_id == property_id,
                )
            )
        return {"property_id": property_id, "saved": False}

    async def list_saved_properties(
        self,
        session: AsyncSession,
        principal: Principal,
        page: int,
        page_size: int,
    ) -> dict:
        conditions = [
            SavedProperty.tenant_id == principal.user_id,
            Property.listing_status == ListingStatus.PUBLISHED,
            Property.deleted_at.is_(None),
        ]
        total = await session.scalar(
            select(func.count())
            .select_from(SavedProperty)
            .join(Property, Property.id == SavedProperty.property_id)
            .where(*conditions)
        ) or 0
        rows = (
            await session.scalars(
                select(Property)
                .join(SavedProperty, SavedProperty.property_id == Property.id)
                .where(*conditions)
                .order_by(SavedProperty.created_at.desc(), Property.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = [await self._property_read(session, row) for row in rows]
        return self._page(items, page, page_size, total)

    async def admin_list_properties(
        self,
        session: AsyncSession,
        city: str | None,
        owner_id: uuid.UUID | None,
        listing_status: ListingStatus | None,
        page: int,
        page_size: int,
    ) -> dict:
        conditions = []
        if city:
            conditions.append(func.lower(Property.city) == city.lower())
        if owner_id:
            conditions.append(Property.owner_id == owner_id)
        if listing_status:
            conditions.append(Property.listing_status == listing_status)
        total = await session.scalar(
            select(func.count()).select_from(Property).where(*conditions)
        ) or 0
        rows = (
            await session.scalars(
                select(Property)
                .where(*conditions)
                .order_by(Property.created_at.desc(), Property.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = [await self._property_read(session, row) for row in rows]
        return self._page(items, page, page_size, total)

    async def admin_get_property(self, session: AsyncSession, property_id: uuid.UUID) -> dict:
        property_row = await session.get(Property, property_id)
        if property_row is None:
            raise AppError("NOT_FOUND", "Property was not found.", 404)
        return await self._property_read(session, property_row)

    async def admin_set_listing_status(
        self,
        session: AsyncSession,
        principal: Principal,
        property_id: uuid.UUID,
        status: ListingStatus,
        reason: str,
        request_id: uuid.UUID,
    ) -> dict:
        async with session.begin():
            property_row = await session.scalar(
                select(Property)
                .where(Property.id == property_id, Property.deleted_at.is_(None))
                .with_for_update()
            )
            if property_row is None:
                raise AppError("NOT_FOUND", "Property was not found.", 404)
            previous_status = property_row.listing_status
            rooms = []
            if status == ListingStatus.PUBLISHED:
                rooms = await self._validate_publish(session, property_row)
            now = datetime.now(timezone.utc)
            property_row.listing_status = status
            property_row.updated_at = now
            if status == ListingStatus.PUBLISHED:
                property_row.details_verified_at = now
                for room in rooms:
                    room.listing_status = ListingStatus.PUBLISHED
                    room.updated_at = now
            elif status in {ListingStatus.INACTIVE, ListingStatus.ARCHIVED}:
                await session.execute(
                    text(
                        "UPDATE property.rooms SET listing_status = CAST(:status AS property.listing_status), updated_at = :now "
                        "WHERE property_id = :property_id AND deleted_at IS NULL "
                        "AND listing_status != 'ARCHIVED'"
                    ),
                    {"status": status.value, "now": now, "property_id": property_id},
                )
            await session.execute(
                text(
                    "INSERT INTO platform.audit_logs "
                    "(actor_user_id, actor_role, service_name, action, resource_type, resource_id, "
                    "request_id, outcome, metadata_redacted) "
                    "VALUES (:actor_id, 'ADMIN', 'property-service', "
                    "'admin_listing_status_change', 'property', :resource_id, :request_id, "
                    "'success', CAST(:metadata AS jsonb))"
                ),
                {
                    "actor_id": principal.user_id,
                    "resource_id": property_id,
                    "request_id": request_id,
                    "metadata": json.dumps({"from": previous_status.value, "to": status.value, "reason": reason}),
                },
            )
            await session.flush()
        return await self._property_read(session, property_row)

    async def _property_read(self, session: AsyncSession, property_row: Property) -> dict:
        images = (
            await session.scalars(
                select(PropertyImage)
                .where(PropertyImage.property_id == property_row.id)
                .order_by(PropertyImage.is_cover.desc(), PropertyImage.display_order, PropertyImage.created_at)
            )
        ).all()
        amenities = await self._property_amenities(session, [property_row.id])
        image_urls = await self._signed_urls([image.storage_path for image in images])
        data = {
            "id": property_row.id,
            "owner_id": property_row.owner_id,
            "name": property_row.name,
            "description": property_row.description,
            "property_type": property_row.property_type,
            "gender_preference": property_row.gender_preference,
            "address_line1": property_row.address_line1,
            "address_line2": property_row.address_line2,
            "locality": property_row.locality,
            "city": property_row.city,
            "state": property_row.state,
            "pincode": property_row.pincode,
            "latitude": property_row.latitude,
            "longitude": property_row.longitude,
            "rules": property_row.rules,
            "contact_phone": property_row.contact_phone,
            "listing_status": property_row.listing_status,
            "details_verified_at": property_row.details_verified_at,
            "created_at": property_row.created_at,
            "updated_at": property_row.updated_at,
            "images": [
                {
                    "id": image.id,
                    "storage_path": image.storage_path,
                    "image_url": image_urls[image.storage_path],
                    "caption": image.caption,
                    "display_order": image.display_order,
                    "is_cover": image.is_cover,
                    "created_at": image.created_at,
                }
                for image in images
            ],
            "amenities": [self._amenity_data(item) for item in amenities.get(property_row.id, [])],
        }
        return PropertyRead.model_validate(data).model_dump(mode="json")

    async def _room_read(
        self,
        session: AsyncSession,
        room: Room,
        property_row: Property,
    ) -> dict:
        images = (
            await session.scalars(
                select(RoomImage)
                .where(RoomImage.room_id == room.id)
                .order_by(RoomImage.display_order, RoomImage.created_at)
            )
        ).all()
        amenities = await self._room_amenities(session, [room.id])
        image_urls = await self._signed_urls([image.storage_path for image in images])
        data = {
            "id": room.id,
            "property_id": room.property_id,
            "room_number": room.room_number,
            "title": room.title,
            "description": room.description,
            "room_type": room.room_type,
            "floor_number": room.floor_number,
            "furnishing_status": room.furnishing_status.value,
            "has_attached_bathroom": room.has_attached_bathroom,
            "has_balcony": room.has_balcony,
            "monthly_rent_paise": room.monthly_rent_paise,
            "security_deposit_paise": room.security_deposit_paise,
            "booking_deposit_paise": room.booking_deposit_paise,
            "total_beds": room.total_beds,
            "occupied_beds": room.occupied_beds,
            "reserved_beds": room.reserved_beds,
            "available_beds": room.total_beds - room.occupied_beds - room.reserved_beds,
            "available_from": room.available_from,
            "listing_status": room.listing_status,
            "details_verified_at": room.details_verified_at,
            "rent_verified_at": room.rent_verified_at,
            "availability_verified_at": room.availability_verified_at,
            "freshness": freshness_for_room(property_row, room, self.settings),
            "created_at": room.created_at,
            "updated_at": room.updated_at,
            "images": [
                {
                    "id": image.id,
                    "storage_path": image.storage_path,
                    "image_url": image_urls[image.storage_path],
                    "caption": image.caption,
                    "display_order": image.display_order,
                    "created_at": image.created_at,
                }
                for image in images
            ],
            "amenities": [self._amenity_data(item) for item in amenities.get(room.id, [])],
        }
        return RoomRead.model_validate(data).model_dump(mode="json")

    async def _search_items(
        self,
        session: AsyncSession,
        rows: list[Any],
        *,
        include_images: bool = True,
    ) -> list[dict]:
        if not rows:
            return []
        rooms = [row[0] for row in rows]
        properties = [row[1] for row in rows]
        property_amenities = await self._property_amenities(
            session, list({item.id for item in properties})
        )
        room_amenities = await self._room_amenities(session, list({item.id for item in rooms}))
        property_images = {}
        room_images = {}
        image_urls = {}
        if include_images:
            property_images = await self._cover_images(session, list({item.id for item in properties}))
            room_images = await self._first_room_images(session, list({item.id for item in rooms}))
            paths = []
            for room, property_row, _, _ in rows:
                room_image = room_images.get(room.id)
                property_image = property_images.get(property_row.id)
                path = room_image.storage_path if room_image else property_image.storage_path if property_image else None
                if path:
                    paths.append(path)
            image_urls = await self._signed_urls(paths)
        result = []
        for room, property_row, average_rating, review_count in rows:
            room_image = room_images.get(room.id)
            property_image = property_images.get(property_row.id)
            path = room_image.storage_path if room_image else property_image.storage_path if property_image else None
            data = {
                "property_id": property_row.id,
                "property_name": property_row.name,
                "room_id": room.id,
                "room_number": room.room_number,
                "room_type": room.room_type,
                "monthly_rent_paise": room.monthly_rent_paise,
                "security_deposit_paise": room.security_deposit_paise,
                "booking_deposit_paise": room.booking_deposit_paise,
                "total_beds": room.total_beds,
                "occupied_beds": room.occupied_beds,
                "reserved_beds": room.reserved_beds,
                "available_beds": room.total_beds - room.occupied_beds - room.reserved_beds,
                "available_from": room.available_from,
                "amenities": [
                    self._amenity_data(item)
                    for item in [
                        *property_amenities.get(property_row.id, []),
                        *room_amenities.get(room.id, []),
                    ]
                ],
                "property_type": property_row.property_type,
                "gender_preference": property_row.gender_preference,
                "locality": property_row.locality,
                "city": property_row.city,
                "latitude": property_row.latitude,
                "longitude": property_row.longitude,
                "cover_image_url": image_urls.get(path) if path else None,
                "average_rating": average_rating or Decimal("0.00"),
                "review_count": review_count or 0,
                "freshness": freshness_for_room(property_row, room, self.settings),
            }
            result.append(SearchRoomRead.model_validate(data).model_dump(mode="json"))
        return result

    def _search_query(self, filters: SearchFilters) -> tuple[Any, list[Any], tuple[Any, ...]]:
        details, rent, availability, overall, last_verified = freshness_expressions(self.settings)
        available_beds = Room.total_beds - Room.occupied_beds - Room.reserved_beds
        conditions = [
            Property.listing_status == ListingStatus.PUBLISHED,
            Property.deleted_at.is_(None),
            Room.listing_status == ListingStatus.PUBLISHED,
            Room.deleted_at.is_(None),
            available_beds > 0,
        ]
        if filters.city:
            conditions.append(func.lower(Property.city) == filters.city.lower())
        if filters.localities:
            conditions.append(
                func.lower(Property.locality).in_([value.lower() for value in filters.localities])
            )
        if filters.min_rent_paise is not None:
            conditions.append(Room.monthly_rent_paise >= filters.min_rent_paise)
        if filters.max_rent_paise is not None:
            conditions.append(Room.monthly_rent_paise <= filters.max_rent_paise)
        if filters.property_types:
            conditions.append(Property.property_type.in_(filters.property_types))
        if filters.room_types:
            conditions.append(Room.room_type.in_(filters.room_types))
        if filters.available_from is not None:
            conditions.append(or_(Room.available_from.is_(None), Room.available_from <= filters.available_from))
        if filters.freshness:
            conditions.append(overall.in_(filters.freshness))
        for amenity_id in filters.amenity_ids:
            property_has_amenity = exists(
                select(1)
                .select_from(PropertyAmenity)
                .where(
                    PropertyAmenity.property_id == Property.id,
                    PropertyAmenity.amenity_id == amenity_id,
                )
            )
            room_has_amenity = exists(
                select(1)
                .select_from(RoomAmenity)
                .where(RoomAmenity.room_id == Room.id, RoomAmenity.amenity_id == amenity_id)
            )
            conditions.append(or_(property_has_amenity, room_has_amenity))
        query = (
            select(
                Room,
                Property,
                func.coalesce(PropertyReviewSummary.average_rating, Decimal("0.00")),
                func.coalesce(PropertyReviewSummary.review_count, 0),
            )
            .join(Property, Property.id == Room.property_id)
            .outerjoin(PropertyReviewSummary, PropertyReviewSummary.property_id == Property.id)
            .where(*conditions)
        )
        return query, conditions, (details, rent, availability, overall, last_verified)

    def _search_order(self, sort: str, freshness: tuple[Any, ...]) -> list[Any]:
        _, _, _, overall, last_verified = freshness
        if sort == "rent_asc":
            return [Room.monthly_rent_paise.asc(), Room.id]
        if sort == "rent_desc":
            return [Room.monthly_rent_paise.desc(), Room.id]
        if sort == "rating_desc":
            return [
                func.coalesce(PropertyReviewSummary.average_rating, 0).desc(),
                func.coalesce(PropertyReviewSummary.review_count, 0).desc(),
                Room.monthly_rent_paise.asc(),
                Room.id,
            ]
        freshness_order = case(
            (overall == "FRESH", 3),
            (overall == "NEEDS_UPDATE", 2),
            else_=1,
        )
        return [freshness_order.desc(), last_verified.desc().nulls_last(), Room.id]

    async def _property_amenities(
        self,
        session: AsyncSession,
        property_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, list[Amenity]]:
        if not property_ids:
            return {}
        rows = (
            await session.execute(
                select(PropertyAmenity.property_id, Amenity)
                .join(Amenity, Amenity.id == PropertyAmenity.amenity_id)
                .where(
                    PropertyAmenity.property_id.in_(property_ids),
                    Amenity.is_active.is_(True),
                )
                .order_by(Amenity.category, Amenity.name)
            )
        ).all()
        result: dict[uuid.UUID, list[Amenity]] = {}
        for property_id, amenity in rows:
            result.setdefault(property_id, []).append(amenity)
        return result

    async def _replace_property_amenities(
        self,
        session: AsyncSession,
        property_id: uuid.UUID,
        amenity_ids: list[uuid.UUID],
    ) -> None:
        await self._validate_active_amenities(session, amenity_ids)
        await session.execute(
            delete(PropertyAmenity).where(PropertyAmenity.property_id == property_id)
        )
        session.add_all(
            PropertyAmenity(property_id=property_id, amenity_id=amenity_id)
            for amenity_id in amenity_ids
        )

    async def _replace_room_amenities(
        self,
        session: AsyncSession,
        room_id: uuid.UUID,
        amenity_ids: list[uuid.UUID],
    ) -> None:
        await self._validate_active_amenities(session, amenity_ids)
        await session.execute(delete(RoomAmenity).where(RoomAmenity.room_id == room_id))
        session.add_all(
            RoomAmenity(room_id=room_id, amenity_id=amenity_id)
            for amenity_id in amenity_ids
        )

    async def _validate_active_amenities(
        self,
        session: AsyncSession,
        amenity_ids: list[uuid.UUID],
    ) -> None:
        if not amenity_ids:
            return
        existing_ids = set(
            (
                await session.scalars(
                    select(Amenity.id).where(
                        Amenity.id.in_(amenity_ids),
                        Amenity.is_active.is_(True),
                    )
                )
            ).all()
        )
        if existing_ids != set(amenity_ids):
            raise AppError(
                "VALIDATION_ERROR",
                "One or more amenity IDs are invalid or inactive.",
                422,
            )

    async def _room_amenities(
        self,
        session: AsyncSession,
        room_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, list[Amenity]]:
        if not room_ids:
            return {}
        rows = (
            await session.execute(
                select(RoomAmenity.room_id, Amenity)
                .join(Amenity, Amenity.id == RoomAmenity.amenity_id)
                .where(RoomAmenity.room_id.in_(room_ids), Amenity.is_active.is_(True))
                .order_by(Amenity.category, Amenity.name)
            )
        ).all()
        result: dict[uuid.UUID, list[Amenity]] = {}
        for room_id, amenity in rows:
            result.setdefault(room_id, []).append(amenity)
        return result

    async def _cover_images(
        self,
        session: AsyncSession,
        property_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, PropertyImage]:
        if not property_ids:
            return {}
        rows = (
            await session.scalars(
                select(PropertyImage)
                .where(
                    PropertyImage.property_id.in_(property_ids),
                    PropertyImage.is_cover.is_(True),
                )
                .order_by(PropertyImage.created_at, PropertyImage.id)
            )
        ).all()
        return {row.property_id: row for row in rows}

    async def _first_room_images(
        self,
        session: AsyncSession,
        room_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, RoomImage]:
        if not room_ids:
            return {}
        rows = (
            await session.scalars(
                select(RoomImage)
                .where(RoomImage.room_id.in_(room_ids))
                .order_by(RoomImage.room_id, RoomImage.display_order, RoomImage.created_at, RoomImage.id)
            )
        ).all()
        result: dict[uuid.UUID, RoomImage] = {}
        for row in rows:
            result.setdefault(row.room_id, row)
        return result

    async def _signed_urls(self, paths: list[str]) -> dict[str, str]:
        unique_paths = list(dict.fromkeys(paths))
        semaphore = asyncio.Semaphore(8)

        async def sign(path: str) -> tuple[str, str]:
            async with semaphore:
                return path, await self.storage.create_signed_read_url(path)

        return dict(await asyncio.gather(*(sign(path) for path in unique_paths)))

    async def _get_property_row(
        self,
        session: AsyncSession,
        property_id: uuid.UUID,
    ) -> Property:
        property_row = await session.scalar(
            select(Property).where(Property.id == property_id, Property.deleted_at.is_(None))
        )
        if property_row is None:
            raise AppError("NOT_FOUND", "Property was not found.", 404)
        return property_row

    async def _get_room_and_property(
        self,
        session: AsyncSession,
        room_id: uuid.UUID,
    ) -> tuple[Room, Property]:
        row = (
            await session.execute(
                select(Room, Property)
                .join(Property, Property.id == Room.property_id)
                .where(Room.id == room_id, Room.deleted_at.is_(None), Property.deleted_at.is_(None))
            )
        ).first()
        if row is None:
            raise AppError("NOT_FOUND", "Room was not found.", 404)
        return row[0], row[1]

    async def _owned_property(
        self,
        session: AsyncSession,
        property_id: uuid.UUID,
        owner_id: uuid.UUID,
        lock: bool = False,
    ) -> Property:
        query = select(Property).where(
            Property.id == property_id,
            Property.owner_id == owner_id,
            Property.deleted_at.is_(None),
        )
        if lock:
            query = query.with_for_update()
        property_row = await session.scalar(query)
        if property_row is None:
            raise AppError("NOT_FOUND", "Property was not found.", 404)
        return property_row

    async def _owned_room(
        self,
        session: AsyncSession,
        room_id: uuid.UUID,
        owner_id: uuid.UUID,
        lock: bool = False,
    ) -> Room:
        query = (
            select(Room)
            .join(Property, Property.id == Room.property_id)
            .where(
                Room.id == room_id,
                Room.deleted_at.is_(None),
                Property.deleted_at.is_(None),
                Property.owner_id == owner_id,
            )
        )
        if lock:
            query = query.with_for_update(of=Room)
        room = await session.scalar(query)
        if room is None:
            raise AppError("NOT_FOUND", "Room was not found.", 404)
        return room

    async def _validate_publish(
        self,
        session: AsyncSession,
        property_row: Property,
    ) -> list[Room]:
        rooms = (
            await session.scalars(
                select(Room)
                .where(
                    Room.property_id == property_row.id,
                    Room.deleted_at.is_(None),
                    Room.listing_status != ListingStatus.ARCHIVED,
                )
                .order_by(Room.id)
                .with_for_update()
            )
        ).all()
        publishable = [room for room in rooms if room.total_beds > 0]
        if not publishable:
            raise AppError(
                "STATE_CONFLICT",
                "A property must have at least one valid room before publishing.",
                409,
            )
        if not property_row.name.strip() or not property_row.address_line1.strip():
            raise AppError("STATE_CONFLICT", "Property details are incomplete.", 409)
        return publishable

    @staticmethod
    def _require_visible(
        property_row: Property,
        principal: Principal | None,
        room: Room | None = None,
    ) -> None:
        if PropertyService._is_owner_or_admin(property_row, principal):
            return
        if property_row.listing_status != ListingStatus.PUBLISHED:
            raise AppError("NOT_FOUND", "Property was not found.", 404)
        if room is not None and room.listing_status != ListingStatus.PUBLISHED:
            raise AppError("NOT_FOUND", "Room was not found.", 404)

    @staticmethod
    def _is_owner_or_admin(property_row: Property, principal: Principal | None) -> bool:
        return principal is not None and (
            principal.role == "ADMIN"
            or (principal.role == "OWNER" and principal.user_id == property_row.owner_id)
        )

    @staticmethod
    def _amenity_data(amenity: Amenity) -> dict:
        return {
            "id": amenity.id,
            "name": amenity.name,
            "category": amenity.category,
            "description": amenity.description,
        }

    @staticmethod
    def _page(items: list[dict], page: int, page_size: int, total: int) -> dict:
        return {
            "items": items,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
        }
