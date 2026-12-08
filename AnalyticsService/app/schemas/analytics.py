from datetime import date
from enum import Enum
from typing import Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ComplaintStatus(str, Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    USER_CONFIRMED = "USER_CONFIRMED"


class ComplaintCategory(str, Enum):
    WIFI = "WIFI"
    WATER = "WATER"
    ELECTRICITY = "ELECTRICITY"
    CLEANLINESS = "CLEANLINESS"
    FOOD = "FOOD"
    MAINTENANCE = "MAINTENANCE"
    SECURITY = "SECURITY"
    NOISE = "NOISE"
    OTHER = "OTHER"


class DateRange(BaseModel):
    from_date: date
    to_date: date


class SingleResponse(BaseModel, Generic[T]):
    data: T
    request_id: UUID


class ListResponse(BaseModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int
    total_pages: int
    request_id: UUID


class DateFilteredListResponse(ListResponse[T], Generic[T]):
    period: DateRange


class ComplaintMetrics(BaseModel):
    total: int
    open: int
    in_progress: int
    resolved: int
    user_confirmed: int
    resolution_rate: float
    average_resolution_hours: float | None


class BookingMetrics(BaseModel):
    requests: int
    approved: int
    confirmed: int
    conversion_rate: float


class ReviewSummary(BaseModel):
    average_rating: float
    review_count: int


class FreshnessSummary(BaseModel):
    fresh_rooms: int
    needs_update_rooms: int
    stale_rooms: int
    room_count: int


class OwnerOverview(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    period: DateRange
    property_count: int
    visit_count: int
    review_summary: ReviewSummary
    freshness: FreshnessSummary
    complaints: ComplaintMetrics
    bookings: BookingMetrics


class PropertyHealth(BaseModel):
    property_id: UUID
    period: DateRange
    visit_count: int
    review_summary: ReviewSummary
    complaints: ComplaintMetrics
    freshness: FreshnessSummary
    booking_summary: BookingMetrics


class OwnerComplaintItem(BaseModel):
    property_id: UUID
    status: str
    category: str | None
    priority: str
    complaint_count: int


class PlatformSnapshot(BaseModel):
    user_count: int
    tenant_count: int
    owner_count: int
    admin_count: int
    published_property_count: int
    booking_count: int
    complaint_count: int
    portal_visit_count: int


class ComplaintStatusSnapshot(BaseModel):
    total: int
    open: int
    in_progress: int
    resolved: int
    user_confirmed: int
    resolution_rate: float


class AdminOverview(BaseModel):
    period: DateRange
    snapshot: PlatformSnapshot
    reviews: ReviewSummary
    all_time_complaints: ComplaintStatusSnapshot
    complaints: ComplaintMetrics
    bookings: BookingMetrics
    all_time_average_resolution_hours: float | None


class AdminPropertyItem(BaseModel):
    property_id: UUID
    owner_id: UUID
    name: str
    city: str
    listing_status: str
    review_summary: ReviewSummary
    complaint_count: int
    room_count: int
    visit_count: int
    freshness: FreshnessSummary


class AdminComplaintGroup(BaseModel):
    value: str | None
    complaint_count: int


class BookingCohort(BaseModel):
    cohort_date: date
    requests: int
    approved: int
    confirmed: int
    conversion_rate: float


class Pagination(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
