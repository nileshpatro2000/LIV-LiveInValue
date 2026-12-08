import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from math import ceil
from pathlib import PurePath

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.integrations.booking_client import BookingClient
from app.integrations.intelligence_client import IntelligenceClient
from app.integrations.storage_client import ComplaintStorage, object_metadata
from app.models.complaint import (
    ClassificationStatus,
    Complaint,
    ComplaintCategory,
    ComplaintAttachment,
    ComplaintPriority,
    ComplaintStatus,
    ComplaintStatusHistory,
    Review,
)
from app.repositories.complaint_repository import ComplaintRepository
from app.schemas.complaint import (
    AttachmentFinalizeRequest,
    AttachmentUploadRequest,
    ClassificationResult,
    ComplaintCreate,
    ReviewCreate,
    ReviewUpdate,
)
from app.security.auth import Principal

logger = logging.getLogger(__name__)
UPLOAD_PATH_PATTERN = re.compile(
    r"^pending/complaints/(?P<complaint>[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})/"
    r"(?P<uploader>[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})/"
    r"(?P<file>[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\.(?:jpg|png|webp|pdf))$",
    re.IGNORECASE,
)


class ComplaintService:
    def __init__(
        self,
        settings: Settings,
        booking: BookingClient,
        intelligence: IntelligenceClient,
        storage: ComplaintStorage,
    ) -> None:
        self.settings = settings
        self.booking = booking
        self.intelligence = intelligence
        self.storage = storage

    async def create_complaint(
        self,
        session: AsyncSession,
        principal: Principal,
        payload: ComplaintCreate,
        request_id: str,
    ) -> dict:
        eligibility = await self.booking.get_eligibility(payload.booking_id, principal.user_id, request_id)
        if (
            uuid.UUID(str(eligibility["booking_id"])) != payload.booking_id
            or uuid.UUID(str(eligibility["tenant_id"])) != principal.user_id
        ):
            raise AppError("DEPENDENCY_UNAVAILABLE", "Booking verification returned an invalid response.", 503)
        if eligibility.get("status") != "ACTIVE" or not eligibility.get("eligible"):
            raise AppError("STATE_CONFLICT", "A complaint can be created only for an active stay.", 409)

        complaint = Complaint(
            tenant_id=principal.user_id,
            owner_id=uuid.UUID(str(eligibility["owner_id"])),
            property_id=uuid.UUID(str(eligibility["property_id"])),
            room_id=uuid.UUID(str(eligibility["room_id"])) if eligibility.get("room_id") else None,
            booking_id=payload.booking_id,
            title=payload.title,
            description=payload.description,
            status=ComplaintStatus.OPEN,
            classification_status=ClassificationStatus.PENDING,
        )
        repository = ComplaintRepository(session)
        await repository.add_complaint(complaint)
        session.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                from_status=None,
                to_status=ComplaintStatus.OPEN,
                actor_user_id=principal.user_id,
                actor_role=principal.role,
                note="Complaint created",
            )
        )
        await session.commit()
        await self._classify(session, complaint, request_id)
        return await self.get_complaint(session, principal, complaint.id)

    async def list_complaints(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        status: ComplaintStatus | None,
        priority: ComplaintPriority | None,
        category: ComplaintCategory | None,
        page: int,
        page_size: int,
    ) -> dict:
        complaints, total = await ComplaintRepository(session).list_complaints(
            role=principal.role,
            user_id=principal.user_id,
            status=status,
            priority=priority,
            category=category,
            page=page,
            page_size=page_size,
        )
        return {
            "items": [complaint_summary(item) for item in complaints],
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": ceil(total / page_size) if total else 0,
        }

    async def get_complaint(
        self,
        session: AsyncSession,
        principal: Principal,
        complaint_id: uuid.UUID,
    ) -> dict:
        complaint = await self._get_accessible_complaint(session, principal, complaint_id)
        attachment_items = []
        for item in complaint.attachments:
            attachment_items.append(
                {
                    "id": item.id,
                    "file_name": item.file_name,
                    "content_type": item.content_type,
                    "file_size_bytes": item.file_size_bytes,
                    "download_url": await self.storage.create_signed_read_url(item.storage_path),
                    "created_at": item.created_at,
                }
            )
        result = complaint_summary(complaint)
        result.update(
            {
                "description": complaint.description,
                "resolution_note": complaint.resolution_note,
                "classification": {
                    "status": complaint.classification_status,
                    "attempts": complaint.classification_attempts,
                    "error_code": complaint.classification_error_code,
                    "predicted_category": complaint.predicted_category,
                    "category": complaint.category,
                    "category_confidence": complaint.classification_confidence,
                    "predicted_priority": complaint.predicted_priority,
                    "priority": complaint.priority,
                    "predicted_sentiment": complaint.predicted_sentiment,
                    "sentiment": complaint.sentiment,
                    "model_version": complaint.classification_model_version,
                    "updated_at": complaint.classification_updated_at,
                },
                "history": [
                    {
                        "id": row.id,
                        "from_status": row.from_status,
                        "to_status": row.to_status,
                        "actor_user_id": row.actor_user_id,
                        "actor_role": row.actor_role,
                        "note": row.note,
                        "created_at": row.created_at,
                    }
                    for row in complaint.history
                ],
                "attachments": attachment_items,
            }
        )
        return result

    async def transition(
        self,
        session: AsyncSession,
        principal: Principal,
        complaint_id: uuid.UUID,
        action: str,
        note: str | None,
        audit_reason: str | None = None,
    ) -> dict:
        complaint = await ComplaintRepository(session).get_complaint(complaint_id, lock=True)
        self._ensure_access(complaint, principal)
        if principal.role == "ADMIN" and not audit_reason:
            raise AppError("VALIDATION_ERROR", "An audit_reason is required for admin lifecycle actions.", 422)

        transitions = {
            "acknowledge": (ComplaintStatus.OPEN, ComplaintStatus.ACKNOWLEDGED, "OWNER"),
            "start": (ComplaintStatus.ACKNOWLEDGED, ComplaintStatus.IN_PROGRESS, "OWNER"),
            "resolve": (ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOLVED, "OWNER"),
            "confirm": (ComplaintStatus.RESOLVED, ComplaintStatus.USER_CONFIRMED, "TENANT"),
            "reopen": (ComplaintStatus.RESOLVED, ComplaintStatus.IN_PROGRESS, "TENANT"),
        }
        if action not in transitions:
            raise AppError("VALIDATION_ERROR", "Unsupported complaint transition.", 422)
        expected, target, required_role = transitions[action]
        self._ensure_actor_for_transition(complaint, principal, required_role)
        if complaint.status != expected:
            raise AppError("STATE_CONFLICT", f"Cannot {action} a complaint in its current state.", 409)

        now = datetime.now(timezone.utc)
        old_status = complaint.status
        complaint.status = target
        complaint.updated_at = now
        if action == "acknowledge":
            complaint.acknowledged_at = now
        elif action == "resolve":
            complaint.resolved_at = now
            complaint.resolution_note = note
        elif action == "confirm":
            complaint.user_confirmed_at = now
        history_note = audit_reason if principal.role == "ADMIN" else note
        session.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                from_status=old_status,
                to_status=target,
                actor_user_id=principal.user_id,
                actor_role=principal.role,
                note=history_note,
            )
        )
        await session.commit()
        return await self.get_complaint(session, principal, complaint.id)

    async def retry_classification(
        self,
        session: AsyncSession,
        principal: Principal,
        complaint_id: uuid.UUID,
        request_id: str,
    ) -> dict:
        complaint = await ComplaintRepository(session).get_complaint(complaint_id, lock=True)
        self._ensure_access(complaint, principal)
        if principal.role not in {"OWNER", "ADMIN"}:
            raise AppError("FORBIDDEN", "Only the property owner or an administrator can retry classification.", 403)
        if complaint.classification_status not in {ClassificationStatus.PENDING, ClassificationStatus.FAILED}:
            raise AppError("STATE_CONFLICT", "Classification can be retried only while pending or failed.", 409)
        complaint.classification_status = ClassificationStatus.PENDING
        complaint.classification_error_code = None
        await session.commit()
        await self._classify(session, complaint, request_id)
        return await self.get_complaint(session, principal, complaint.id)

    async def create_upload_url(
        self,
        session: AsyncSession,
        principal: Principal,
        complaint_id: uuid.UUID,
        payload: AttachmentUploadRequest,
    ) -> dict:
        complaint = await self._get_accessible_complaint(session, principal, complaint_id)
        self._validate_upload(payload.file_name, payload.content_type, payload.file_size_bytes)
        extension = {
            "image/jpeg": "jpg",
            "image/png": "png",
            "image/webp": "webp",
            "application/pdf": "pdf",
        }[payload.content_type.lower()]
        path = (
            f"pending/complaints/{complaint.id}/{principal.user_id}/"
            f"{uuid.uuid4()}.{extension}"
        )
        upload_url = await self.storage.create_signed_upload_url(path)
        return {
            "storage_path": path,
            "upload_url": upload_url,
            "expires_in_seconds": self.settings.signed_url_expires_seconds,
            "max_file_size_bytes": self.settings.upload_max_bytes,
            "content_type": payload.content_type.lower(),
        }

    async def finalize_attachment(
        self,
        session: AsyncSession,
        principal: Principal,
        complaint_id: uuid.UUID,
        payload: AttachmentFinalizeRequest,
    ) -> dict:
        complaint = await self._get_accessible_complaint(session, principal, complaint_id, lock=True)
        self._validate_upload(payload.file_name, payload.content_type, payload.file_size_bytes)
        match = UPLOAD_PATH_PATTERN.fullmatch(payload.storage_path)
        if (
            match is None
            or uuid.UUID(match.group("complaint")) != complaint.id
            or uuid.UUID(match.group("uploader")) != principal.user_id
        ):
            raise AppError("FORBIDDEN", "The uploaded object does not belong to this complaint and user.", 403)
        final_path = f"complaints/{complaint.id}/{principal.user_id}/{match.group('file')}"
        repository = ComplaintRepository(session)
        item = await self.storage.get_object(payload.storage_path)
        if item is None:
            finalized_object = await self.storage.get_object(final_path)
            if finalized_object is None:
                raise AppError("STATE_CONFLICT", "The uploaded attachment was not found.", 409)
            finalized_size, finalized_content_type = object_metadata(finalized_object)
            if (
                finalized_size != payload.file_size_bytes
                or finalized_content_type != payload.content_type.lower()
            ):
                raise AppError("STATE_CONFLICT", "The finalized attachment metadata does not match the request.", 409)
            existing_attachment = await repository.get_attachment_by_path(final_path)
            if existing_attachment is not None:
                if (
                    existing_attachment.uploaded_by != principal.user_id
                    or existing_attachment.file_size_bytes != payload.file_size_bytes
                    or existing_attachment.content_type != payload.content_type.lower()
                    or existing_attachment.file_name != PurePath(payload.file_name).name
                ):
                    raise AppError("STATE_CONFLICT", "The attachment was already finalized with different metadata.", 409)
                return attachment_dict(existing_attachment)
            item = finalized_object
            source_is_finalized = True
        else:
            source_is_finalized = False
        object_size, object_content_type = object_metadata(item)
        if object_size is None or object_content_type is None:
            raise AppError("STATE_CONFLICT", "Storage did not provide verifiable attachment metadata.", 409)
        if object_size != payload.file_size_bytes or object_content_type != payload.content_type.lower():
            raise AppError("VALIDATION_ERROR", "Uploaded attachment metadata does not match the request.", 422)

        if not source_is_finalized:
            await self.storage.move_object(payload.storage_path, final_path)
            try:
                finalized_object = await self.storage.get_object(final_path)
            except AppError:
                await self.storage.remove_objects([final_path])
                raise
            finalized_size, finalized_content_type = object_metadata(finalized_object or {})
            if finalized_size != object_size or finalized_content_type != object_content_type:
                await self.storage.remove_objects([final_path])
                raise AppError("STATE_CONFLICT", "The finalized attachment could not be verified.", 409)

        attachment = ComplaintAttachment(
            complaint_id=complaint.id,
            uploaded_by=principal.user_id,
            storage_path=final_path,
            file_name=PurePath(payload.file_name).name,
            content_type=object_content_type,
            file_size_bytes=object_size,
        )
        try:
            await repository.add_attachment(attachment)
            await session.commit()
        except SQLAlchemyError:
            await session.rollback()
            if final_path not in await repository.known_attachment_paths([final_path]):
                await self.storage.remove_objects([final_path])
            raise
        return attachment_dict(attachment, complaint.id)

    async def create_review(
        self,
        session: AsyncSession,
        principal: Principal,
        payload: ReviewCreate,
        request_id: str,
    ) -> Review:
        eligibility = await self.booking.get_eligibility(payload.booking_id, principal.user_id, request_id)
        if (
            uuid.UUID(str(eligibility["booking_id"])) != payload.booking_id
            or uuid.UUID(str(eligibility["tenant_id"])) != principal.user_id
        ):
            raise AppError("DEPENDENCY_UNAVAILABLE", "Booking verification returned an invalid response.", 503)
        if eligibility.get("status") != "COMPLETED":
            raise AppError("STATE_CONFLICT", "A review can be created only after checkout is completed.", 409)
        if uuid.UUID(str(eligibility["tenant_id"])) != principal.user_id:
            raise AppError("FORBIDDEN", "Booking does not belong to this tenant.", 403)
        if uuid.UUID(str(eligibility["owner_id"])) == principal.user_id:
            raise AppError("FORBIDDEN", "An owner cannot review their own property.", 403)
        review = Review(
            booking_id=payload.booking_id,
            tenant_id=principal.user_id,
            property_id=uuid.UUID(str(eligibility["property_id"])),
            **payload.model_dump(exclude={"booking_id"}),
        )
        session.add(review)
        await session.commit()
        await session.refresh(review)
        return review

    async def get_review_for_booking(
        self,
        session: AsyncSession,
        principal: Principal,
        booking_id: uuid.UUID,
    ) -> Review | None:
        review = await ComplaintRepository(session).get_review_by_booking(booking_id)
        if review is None:
            return None
        if review.tenant_id != principal.user_id:
            raise AppError("NOT_FOUND", "Review was not found.", 404)
        return review

    async def update_review(
        self,
        session: AsyncSession,
        principal: Principal,
        review_id: uuid.UUID,
        payload: ReviewUpdate,
    ) -> Review:
        review = await ComplaintRepository(session).get_review(review_id, lock=True)
        if review is None:
            raise AppError("NOT_FOUND", "Review was not found.", 404)
        if review.tenant_id != principal.user_id:
            raise AppError("FORBIDDEN", "This review does not belong to the current tenant.", 403)
        if datetime.now(timezone.utc) > _as_utc(review.created_at) + timedelta(days=7):
            raise AppError("STATE_CONFLICT", "A review can be edited only within seven days of creation.", 409)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(review, field, value)
        review.updated_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(review)
        return review

    async def list_property_reviews(
        self,
        session: AsyncSession,
        property_id: uuid.UUID,
        page: int,
        page_size: int,
    ) -> dict:
        reviews, total = await ComplaintRepository(session).list_property_reviews(property_id, page, page_size)
        return {
            "items": [review_dict(item) for item in reviews],
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": ceil(total / page_size) if total else 0,
        }

    async def cleanup_unfinalized_attachments(self, session: AsyncSession, batch_size: int) -> int:
        objects = await self.storage.list_pending_objects(batch_size)
        cutoff = datetime.now(timezone.utc) - timedelta(
            hours=self.settings.unfinalized_upload_retention_hours
        )
        expired_paths = [
            path
            for path, created_at in objects
            if path.startswith("pending/complaints/") and created_at < cutoff
        ]
        known_paths = await ComplaintRepository(session).known_attachment_paths(expired_paths)
        unfinalized_paths = [path for path in expired_paths if path not in known_paths]
        await self.storage.remove_objects(unfinalized_paths)
        return len(unfinalized_paths)

    async def _classify(self, session: AsyncSession, complaint: Complaint, request_id: str) -> None:
        for _ in range(self.settings.classification_max_attempts):
            try:
                result: ClassificationResult = await self.intelligence.classify(
                    complaint.id,
                    complaint.title,
                    complaint.description,
                    request_id,
                )
            except AppError as exc:
                complaint.classification_attempts += 1
                complaint.classification_error_code = exc.code
                complaint.classification_status = (
                    ClassificationStatus.FAILED
                    if complaint.classification_attempts >= self.settings.classification_max_attempts
                    else ClassificationStatus.PENDING
                )
                complaint.classification_updated_at = datetime.now(timezone.utc)
                await session.commit()
                logger.warning(
                    "Complaint classification attempt failed",
                    extra={"request_id": request_id, "error_code": exc.code},
                )
                if complaint.classification_status == ClassificationStatus.FAILED:
                    return
                continue
            if result.complaint_id != complaint.id:
                complaint.classification_attempts += 1
                complaint.classification_error_code = "INVALID_CLASSIFIER_RESPONSE"
                complaint.classification_status = ClassificationStatus.FAILED
                complaint.classification_updated_at = datetime.now(timezone.utc)
                await session.commit()
                logger.error("Classifier response complaint ID did not match request", extra={"request_id": request_id})
                return
            complaint.classification_attempts += 1
            complaint.predicted_category = result.predicted_category
            complaint.classification_confidence = result.category_confidence
            complaint.predicted_sentiment = result.predicted_sentiment
            complaint.predicted_priority = result.predicted_priority
            complaint.classification_model_version = result.model_version
            complaint.classification_status = ClassificationStatus.COMPLETED
            complaint.classification_error_code = None
            complaint.classification_updated_at = datetime.now(timezone.utc)
            await session.commit()
            return

    async def _get_accessible_complaint(
        self,
        session: AsyncSession,
        principal: Principal,
        complaint_id: uuid.UUID,
        *,
        lock: bool = False,
    ) -> Complaint:
        complaint = await ComplaintRepository(session).get_complaint(complaint_id, lock=lock)
        self._ensure_access(complaint, principal)
        return complaint

    @staticmethod
    def _ensure_access(complaint: Complaint | None, principal: Principal) -> None:
        if complaint is None:
            raise AppError("NOT_FOUND", "Complaint was not found.", 404)
        if principal.role == "ADMIN":
            return
        if principal.role == "TENANT" and complaint.tenant_id == principal.user_id:
            return
        if principal.role == "OWNER" and complaint.owner_id == principal.user_id:
            return
        raise AppError("FORBIDDEN", "You are not permitted to access this complaint.", 403)

    @staticmethod
    def _ensure_actor_for_transition(complaint: Complaint, principal: Principal, required_role: str) -> None:
        if principal.role == "ADMIN":
            return
        if principal.role != required_role:
            raise AppError("FORBIDDEN", "This action is not permitted for your role.", 403)
        if required_role == "OWNER" and complaint.owner_id != principal.user_id:
            raise AppError("FORBIDDEN", "You do not own this property's listing.", 403)
        if required_role == "TENANT" and complaint.tenant_id != principal.user_id:
            raise AppError("FORBIDDEN", "This complaint does not belong to you.", 403)

    def _validate_upload(self, file_name: str, content_type: str, file_size_bytes: int) -> None:
        normalized_type = content_type.strip().lower()
        if normalized_type not in self.settings.upload_allowed_mime_types_set:
            raise AppError("VALIDATION_ERROR", "Attachment content type is not allowed.", 422)
        if file_size_bytes > self.settings.upload_max_bytes:
            raise AppError("VALIDATION_ERROR", "Attachment exceeds the maximum file size.", 422)
        if PurePath(file_name).name != file_name or "/" in file_name or "\\" in file_name:
            raise AppError("VALIDATION_ERROR", "Attachment file name must not contain a path.", 422)
        if not file_name.strip() or file_name in {".", ".."}:
            raise AppError("VALIDATION_ERROR", "Attachment file name is invalid.", 422)


def complaint_summary(complaint: Complaint) -> dict:
    return {
        "id": complaint.id,
        "tenant_id": complaint.tenant_id,
        "owner_id": complaint.owner_id,
        "property_id": complaint.property_id,
        "room_id": complaint.room_id,
        "booking_id": complaint.booking_id,
        "title": complaint.title,
        "category": complaint.category,
        "predicted_category": complaint.predicted_category,
        "priority": complaint.priority,
        "predicted_priority": complaint.predicted_priority,
        "sentiment": complaint.sentiment,
        "predicted_sentiment": complaint.predicted_sentiment,
        "classification_status": complaint.classification_status,
        "status": complaint.status,
        "created_at": complaint.created_at,
        "updated_at": complaint.updated_at,
        "acknowledged_at": complaint.acknowledged_at,
        "resolved_at": complaint.resolved_at,
        "user_confirmed_at": complaint.user_confirmed_at,
    }


def review_dict(review: Review) -> dict:
    return {
        "id": review.id,
        "booking_id": review.booking_id,
        "tenant_id": review.tenant_id,
        "property_id": review.property_id,
        "overall_rating": review.overall_rating,
        "cleanliness_rating": review.cleanliness_rating,
        "food_rating": review.food_rating,
        "wifi_rating": review.wifi_rating,
        "maintenance_rating": review.maintenance_rating,
        "location_rating": review.location_rating,
        "comment": review.comment,
        "moderation_status": review.moderation_status,
        "created_at": review.created_at,
        "updated_at": review.updated_at,
    }


def attachment_dict(attachment: ComplaintAttachment, complaint_id: uuid.UUID | None = None) -> dict:
    return {
        "id": attachment.id,
        "complaint_id": complaint_id or attachment.complaint_id,
        "file_name": attachment.file_name,
        "content_type": attachment.content_type,
        "file_size_bytes": attachment.file_size_bytes,
        "created_at": attachment.created_at,
    }


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
