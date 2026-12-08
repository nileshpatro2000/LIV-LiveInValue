import logging
import posixpath
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.integrations.supabase_storage import SupabaseStorage, storage_metadata
from app.models.property import Property, PropertyImage, Room, RoomImage
from app.schemas.property import (
    PropertyImageFinalizeRequest,
    PropertyImageUploadRequest,
    RoomImageFinalizeRequest,
    safe_extension,
)

logger = logging.getLogger(__name__)

EXTENSION_MIME_TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}


class MediaService:
    def __init__(self, settings: Settings, storage: SupabaseStorage) -> None:
        self.settings = settings
        self.storage = storage

    async def create_property_upload_url(
        self,
        session: AsyncSession,
        owner_id: uuid.UUID,
        property_id: uuid.UUID,
        payload: PropertyImageUploadRequest,
    ) -> dict:
        await self._validate_upload_request(payload)
        property_row = await self._owned_property(session, property_id, owner_id)
        path = self._pending_path("properties", property_row.id, owner_id, payload.file_name)
        upload_url = await self.storage.create_signed_upload_url(path)
        return {
            "storage_path": path,
            "upload_url": upload_url,
            "expires_in_seconds": 7200,
            "max_file_size_bytes": self.settings.upload_max_bytes,
            "content_type": payload.content_type,
        }

    async def create_room_upload_url(
        self,
        session: AsyncSession,
        owner_id: uuid.UUID,
        room_id: uuid.UUID,
        payload: PropertyImageUploadRequest,
    ) -> dict:
        await self._validate_upload_request(payload)
        room = await self._owned_room(session, room_id, owner_id)
        path = self._pending_path("rooms", room.id, owner_id, payload.file_name)
        upload_url = await self.storage.create_signed_upload_url(path)
        return {
            "storage_path": path,
            "upload_url": upload_url,
            "expires_in_seconds": 7200,
            "max_file_size_bytes": self.settings.upload_max_bytes,
            "content_type": payload.content_type,
        }

    async def finalize_property_image(
        self,
        session: AsyncSession,
        owner_id: uuid.UUID,
        property_id: uuid.UUID,
        payload: PropertyImageFinalizeRequest,
    ) -> dict:
        path = self._validate_pending_path("properties", property_id, owner_id, payload.storage_path)
        await self._verify_uploaded_object(path)
        async with session.begin():
            property_row = await self._owned_property(session, property_id, owner_id, lock=True)
            existing = await session.scalar(
                select(PropertyImage).where(PropertyImage.storage_path == path)
            )
            if existing is not None:
                if (
                    existing.property_id != property_id
                    or existing.caption != payload.caption
                    or existing.display_order != payload.display_order
                    or existing.is_cover != payload.is_cover
                ):
                    raise AppError(
                        "IDEMPOTENCY_KEY_REUSED",
                        "This image path was finalized with different metadata.",
                        409,
                    )
                image = existing
            else:
                other = await session.scalar(
                    select(RoomImage.id).where(RoomImage.storage_path == path)
                )
                if other is not None:
                    raise AppError("VALIDATION_ERROR", "This storage object is already in use.", 422)
                if payload.is_cover:
                    covers = (
                        await session.scalars(
                            select(PropertyImage).where(
                                PropertyImage.property_id == property_id,
                                PropertyImage.is_cover.is_(True),
                            )
                        )
                    ).all()
                    for cover in covers:
                        cover.is_cover = False
                image = PropertyImage(
                    property_id=property_id,
                    storage_path=path,
                    caption=payload.caption,
                    display_order=payload.display_order,
                    is_cover=payload.is_cover,
                )
                session.add(image)
                property_row.details_verified_at = datetime.now(timezone.utc)
                property_row.updated_at = property_row.details_verified_at
                await session.flush()
        return await self._property_image_read(image)

    async def finalize_room_image(
        self,
        session: AsyncSession,
        owner_id: uuid.UUID,
        room_id: uuid.UUID,
        payload: RoomImageFinalizeRequest,
    ) -> dict:
        path = self._validate_pending_path("rooms", room_id, owner_id, payload.storage_path)
        await self._verify_uploaded_object(path)
        async with session.begin():
            room = await self._owned_room(session, room_id, owner_id, lock=True)
            existing = await session.scalar(select(RoomImage).where(RoomImage.storage_path == path))
            if existing is not None:
                if (
                    existing.room_id != room_id
                    or existing.caption != payload.caption
                    or existing.display_order != payload.display_order
                ):
                    raise AppError(
                        "IDEMPOTENCY_KEY_REUSED",
                        "This image path was finalized with different metadata.",
                        409,
                    )
                image = existing
            else:
                other = await session.scalar(
                    select(PropertyImage.id).where(PropertyImage.storage_path == path)
                )
                if other is not None:
                    raise AppError("VALIDATION_ERROR", "This storage object is already in use.", 422)
                image = RoomImage(
                    room_id=room_id,
                    storage_path=path,
                    caption=payload.caption,
                    display_order=payload.display_order,
                )
                session.add(image)
                room.details_verified_at = datetime.now(timezone.utc)
                room.updated_at = room.details_verified_at
                await session.flush()
        return await self._room_image_read(image)

    async def cleanup_unfinalized_objects(
        self,
        session: AsyncSession,
        batch_size: int,
    ) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(
            hours=self.settings.unfinalized_upload_retention_hours
        )
        candidates: list[str] = []
        pending_prefixes = ["pending"]
        scanned = 0
        max_scanned = batch_size * 20

        while pending_prefixes and scanned < max_scanned and len(candidates) < batch_size:
            prefix = pending_prefixes.pop(0)
            offset = 0
            while scanned < max_scanned and len(candidates) < batch_size:
                items = await self.storage.list_objects(prefix, limit=100, offset=offset)
                if not items:
                    break
                for item in items:
                    name = item.get("name")
                    if not isinstance(name, str) or name in {"", ".", ".."} or "/" in name or "\\" in name:
                        continue
                    object_path = posixpath.join(prefix, name)
                    scanned += 1
                    if item.get("id") is None and not item.get("metadata"):
                        pending_prefixes.append(object_path)
                        continue
                    _, _, created_at = storage_metadata(item)
                    if created_at is not None and created_at < cutoff:
                        candidates.append(object_path)
                    if scanned >= max_scanned or len(candidates) >= batch_size:
                        break
                if len(items) < 100:
                    break
                offset += len(items)

        if not candidates:
            return 0
        referenced = union(
            select(PropertyImage.storage_path).where(PropertyImage.storage_path.in_(candidates)),
            select(RoomImage.storage_path).where(RoomImage.storage_path.in_(candidates)),
        ).subquery()
        referenced_paths = set((await session.scalars(select(referenced.c.storage_path))).all())
        orphan_paths = [path for path in candidates if path not in referenced_paths]
        await self.storage.remove_objects(orphan_paths)
        if orphan_paths:
            logger.info(
                "Removed expired unfinalized property media",
                extra={"action": "media_cleanup", "outcome": "success"},
            )
        return len(orphan_paths)

    async def _validate_upload_request(self, payload: PropertyImageUploadRequest) -> None:
        if payload.file_size_bytes > self.settings.upload_max_bytes:
            raise AppError(
                "VALIDATION_ERROR",
                "Image exceeds the maximum permitted size.",
                413,
                {"max_file_size_bytes": self.settings.upload_max_bytes},
            )
        if payload.content_type not in self.settings.upload_allowed_mime_types_list:
            raise AppError("VALIDATION_ERROR", "Image content type is not permitted.", 422)
        extension = safe_extension(payload.file_name)
        if EXTENSION_MIME_TYPES.get(extension) != payload.content_type:
            raise AppError("VALIDATION_ERROR", "File extension does not match the image content type.", 422)

    async def _verify_uploaded_object(self, path: str) -> None:
        item = await self.storage.get_object(path)
        if item is None:
            raise AppError("VALIDATION_ERROR", "Uploaded image was not found in Storage.", 422)
        actual_size, actual_type, _ = storage_metadata(item)
        extension = safe_extension(posixpath.basename(path))
        expected_type = EXTENSION_MIME_TYPES.get(extension)
        if actual_size is None or actual_type is None:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Storage did not provide verifiable image metadata.", 503)
        if actual_size <= 0 or actual_size > self.settings.upload_max_bytes:
            raise AppError(
                "VALIDATION_ERROR",
                "Uploaded image exceeds the maximum permitted size.",
                413,
                {"max_file_size_bytes": self.settings.upload_max_bytes},
            )
        if actual_type not in self.settings.upload_allowed_mime_types_list or actual_type != expected_type:
            raise AppError("VALIDATION_ERROR", "Uploaded image content type is not permitted.", 422)

    async def _property_image_read(self, image: PropertyImage) -> dict:
        return {
            "id": image.id,
            "storage_path": image.storage_path,
            "image_url": await self.storage.create_signed_read_url(image.storage_path),
            "caption": image.caption,
            "display_order": image.display_order,
            "is_cover": image.is_cover,
            "created_at": image.created_at,
        }

    async def _room_image_read(self, image: RoomImage) -> dict:
        return {
            "id": image.id,
            "storage_path": image.storage_path,
            "image_url": await self.storage.create_signed_read_url(image.storage_path),
            "caption": image.caption,
            "display_order": image.display_order,
            "created_at": image.created_at,
        }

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
                Property.owner_id == owner_id,
                Property.deleted_at.is_(None),
                Room.deleted_at.is_(None),
            )
        )
        if lock:
            query = query.with_for_update(of=Room)
        room = await session.scalar(query)
        if room is None:
            raise AppError("NOT_FOUND", "Room was not found.", 404)
        return room

    @staticmethod
    def _pending_path(
        kind: str,
        target_id: uuid.UUID,
        owner_id: uuid.UUID,
        file_name: str,
    ) -> str:
        extension = safe_extension(file_name)
        return f"pending/{kind}/{target_id}/{owner_id}/{uuid.uuid4()}.{extension}"

    @staticmethod
    def _validate_pending_path(
        kind: str,
        target_id: uuid.UUID,
        owner_id: uuid.UUID,
        path: str,
    ) -> str:
        parts = path.split("/")
        if (
            len(parts) != 5
            or parts[:4] != ["pending", kind, str(target_id), str(owner_id)]
            or safe_extension(parts[4]) not in EXTENSION_MIME_TYPES
        ):
            raise AppError("VALIDATION_ERROR", "Storage path does not match this upload target.", 422)
        file_stem = parts[4].rsplit(".", 1)[0]
        try:
            uuid.UUID(file_stem)
        except ValueError as exc:
            raise AppError("VALIDATION_ERROR", "Storage path is invalid.", 422) from exc
        return path
