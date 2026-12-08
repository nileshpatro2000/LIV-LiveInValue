export type UserRole = 'TENANT' | 'OWNER' | 'ADMIN'
export type AccountStatus = 'ACTIVE' | 'SUSPENDED' | 'DEACTIVATED'

export interface PublicUser {
  id: string
  email: string
  full_name: string
  phone: string | null
  role: UserRole
  account_status: AccountStatus
}

export interface ApiEnvelope<T> {
  data: T
  request_id?: string
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string
    message?: string
    request_id?: string
  }
}

export interface PaginatedResponse<T> {
  items: T[]
  page: number
  page_size: number
  total: number
  total_pages: number
  request_id?: string
}

export type RoomType = 'SINGLE' | 'DOUBLE_SHARING' | 'TRIPLE_SHARING' | 'FOUR_SHARING' | 'PRIVATE' | 'STUDIO'

export interface PropertyAmenity {
  id: string
  name: string
  category: string
  description: string | null
}

export type PropertyType = 'PG' | 'FLAT' | 'HOSTEL' | 'COLIVING'
export type GenderPreference = 'MALE' | 'FEMALE' | 'ANY'
export type FurnishingStatus = 'FURNISHED' | 'SEMI_FURNISHED' | 'UNFURNISHED'
export type ListingStatus = 'DRAFT' | 'PUBLISHED' | 'INACTIVE' | 'ARCHIVED'

export interface PropertyImage {
  id: string
  storage_path: string
  image_url: string
  caption: string | null
  display_order: number
  is_cover: boolean
  created_at: string
}

export interface RoomImage {
  id: string
  storage_path: string
  image_url: string
  caption: string | null
  display_order: number
  created_at: string
}

export interface PropertyDetail {
  id: string
  owner_id: string
  name: string
  description: string | null
  property_type: PropertyType
  gender_preference: GenderPreference
  address_line1: string
  address_line2: string | null
  locality: string
  city: string
  state: string
  pincode: string
  latitude: number | null
  longitude: number | null
  rules: Record<string, unknown>
  contact_phone: string | null
  listing_status: ListingStatus
  details_verified_at: string | null
  created_at: string
  updated_at: string
  images: PropertyImage[]
  amenities: PropertyAmenity[]
}

export interface PropertyCreateRequest {
  name: string
  description: string | null
  property_type: PropertyType
  gender_preference: GenderPreference
  address_line1: string
  address_line2: string | null
  locality: string
  city: string
  state: string
  pincode: string
  rules: Record<string, unknown>
  contact_phone: string | null
  amenity_ids: string[]
}

export interface PropertyImageUploadUrl {
  storage_path: string
  upload_url: string
  expires_in_seconds: number
  max_file_size_bytes: number
  content_type: string
}

export interface PropertyImageFinalizeRequest {
  storage_path: string
  caption: string | null
  display_order: number
  is_cover: boolean
}

export interface PropertyImage {
  id: string
  storage_path: string
  image_url: string
  caption: string | null
  display_order: number
  is_cover: boolean
  created_at: string
}

export interface PropertyRoom {
  id: string
  property_id: string
  room_number: string
  title: string | null
  description: string | null
  room_type: RoomType
  floor_number: number | null
  furnishing_status: FurnishingStatus
  has_attached_bathroom: boolean
  has_balcony: boolean
  monthly_rent_paise: number
  security_deposit_paise: number
  booking_deposit_paise: number
  total_beds: number
  occupied_beds: number
  reserved_beds: number
  available_beds: number
  available_from: string | null
  listing_status: ListingStatus
  details_verified_at: string | null
  rent_verified_at: string | null
  availability_verified_at: string | null
  created_at: string
  updated_at: string
  images: RoomImage[]
  amenities: PropertyAmenity[]
}

export interface BookingCreateRequest {
  room_id: string
  beds_requested: number
  move_in_date: string
  expected_move_out_date?: string
  tenant_message?: string
}

export type BookingStatus =
  | 'REQUESTED'
  | 'APPROVED_PENDING_PAYMENT'
  | 'CONFIRMED'
  | 'ACTIVE'
  | 'CANCELLATION_PENDING_REFUND'
  | 'REJECTED'
  | 'CANCELLED'
  | 'EXPIRED'
  | 'COMPLETED'

export type ComplaintStatus = 'OPEN' | 'ACKNOWLEDGED' | 'IN_PROGRESS' | 'RESOLVED' | 'USER_CONFIRMED'
export type ComplaintPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT'
export type ComplaintCategory =
  | 'WIFI'
  | 'WATER'
  | 'ELECTRICITY'
  | 'CLEANLINESS'
  | 'FOOD'
  | 'MAINTENANCE'
  | 'SECURITY'
  | 'NOISE'
  | 'OTHER'
export type ComplaintClassificationStatus = 'PENDING' | 'COMPLETED' | 'FAILED'
export type ComplaintSentiment = 'POSITIVE' | 'NEUTRAL' | 'NEGATIVE'

export interface ComplaintSummary {
  id: string
  tenant_id: string
  owner_id: string
  property_id: string
  room_id: string | null
  booking_id: string
  title: string
  category: ComplaintCategory | null
  predicted_category: ComplaintCategory | null
  priority: ComplaintPriority
  predicted_priority: ComplaintPriority | null
  sentiment: ComplaintSentiment | null
  predicted_sentiment: ComplaintSentiment | null
  classification_status: ComplaintClassificationStatus
  status: ComplaintStatus
  created_at: string
  updated_at: string
  acknowledged_at: string | null
  resolved_at: string | null
  user_confirmed_at: string | null
}

export interface ComplaintHistoryItem {
  id: string
  from_status: ComplaintStatus | null
  to_status: ComplaintStatus
  actor_user_id: string | null
  actor_role: UserRole | null
  note: string | null
  created_at: string
}

export interface ComplaintAttachment {
  id: string
  file_name: string
  content_type: string
  file_size_bytes: number
  download_url: string
  created_at: string
}

export interface ComplaintDetail extends ComplaintSummary {
  description: string
  resolution_note: string | null
  classification: {
    status: ComplaintClassificationStatus
    attempts: number
    error_code: string | null
    predicted_category: ComplaintCategory | null
    category: ComplaintCategory | null
    category_confidence: number | null
    predicted_priority: ComplaintPriority | null
    priority: ComplaintPriority
    predicted_sentiment: ComplaintSentiment | null
    sentiment: ComplaintSentiment | null
    model_version: string | null
    updated_at: string | null
  }
  history: ComplaintHistoryItem[]
  attachments: ComplaintAttachment[]
}

export interface ComplaintCreateRequest {
  booking_id: string
  title: string
  description: string
}

export interface ComplaintAttachmentUploadUrl {
  storage_path: string
  upload_url: string
  expires_in_seconds: number
  max_file_size_bytes: number
  content_type: string
}

export interface BookingRecord {
  id: string
  tenant_id: string
  owner_id: string
  property_id: string
  room_id: string
  beds_requested: number
  status: BookingStatus
  move_in_date: string
  expected_move_out_date: string | null
  monthly_rent_per_bed_paise: number
  total_monthly_rent_paise: number
  booking_deposit_per_bed_paise: number
  total_booking_deposit_paise: number
  security_deposit_per_bed_paise: number
  total_security_deposit_paise: number
  tenant_message: string | null
  owner_response_note: string | null
  cancellation_reason: string | null
  requested_at: string
  owner_responded_at: string | null
  confirmed_at: string | null
  moved_in_at: string | null
  cancelled_at: string | null
  completed_at: string | null
  created_at: string
  updated_at: string
  payment: BookingPayment | null
}

export interface ReviewRecord {
  id: string
  booking_id: string
  tenant_id: string
  property_id: string
  overall_rating: number
  cleanliness_rating: number | null
  food_rating: number | null
  wifi_rating: number | null
  maintenance_rating: number | null
  location_rating: number | null
  comment: string | null
  moderation_status: 'VISIBLE' | 'HIDDEN' | 'PENDING_REVIEW'
  created_at: string
  updated_at: string
}

export interface ReviewCreateRequest {
  booking_id: string
  overall_rating: number
  cleanliness_rating?: number | null
  food_rating?: number | null
  wifi_rating?: number | null
  maintenance_rating?: number | null
  location_rating?: number | null
  comment?: string | null
}

export type ReviewUpdateRequest = Omit<ReviewCreateRequest, 'booking_id'>

export interface AdminUserFilters {
  page?: number
  pageSize?: number
  role?: UserRole
  accountStatus?: AccountStatus
  query?: string
}

export interface AdminPropertyFilters {
  page?: number
  pageSize?: number
  city?: string
  ownerId?: string
  listingStatus?: ListingStatus
}

export interface ComplaintMetrics {
  total: number
  open: number
  in_progress: number
  resolved: number
  user_confirmed: number
  resolution_rate: number
  average_resolution_hours: number | null
}

export interface BookingMetrics {
  requests: number
  approved: number
  confirmed: number
  conversion_rate: number
}

export interface ReviewSummary {
  average_rating: number
  review_count: number
}

export interface FreshnessSummary {
  fresh_rooms: number
  needs_update_rooms: number
  stale_rooms: number
  room_count: number
}

export interface AnalyticsPeriod {
  from_date: string
  to_date: string
}

export interface OwnerAnalyticsOverview {
  period: AnalyticsPeriod
  property_count: number
  visit_count: number
  review_summary: ReviewSummary
  freshness: FreshnessSummary
  complaints: ComplaintMetrics
  bookings: BookingMetrics
}

export interface OwnerPropertyHealth {
  property_id: string
  period: AnalyticsPeriod
  visit_count: number
  review_summary: ReviewSummary
  complaints: ComplaintMetrics
  freshness: FreshnessSummary
  booking_summary: BookingMetrics
}

export interface OwnerComplaintMetric {
  property_id: string
  status: string
  category: string | null
  priority: string
  complaint_count: number
}

export interface AdminPlatformSnapshot {
  user_count: number
  tenant_count: number
  owner_count: number
  admin_count: number
  published_property_count: number
  booking_count: number
  complaint_count: number
  portal_visit_count: number
}

export interface AdminComplaintSnapshot {
  total: number
  open: number
  in_progress: number
  resolved: number
  user_confirmed: number
  resolution_rate: number
}

export interface AdminAnalyticsOverview {
  period: AnalyticsPeriod
  snapshot: AdminPlatformSnapshot
  reviews: ReviewSummary
  all_time_complaints: AdminComplaintSnapshot
  complaints: ComplaintMetrics
  bookings: BookingMetrics
  all_time_average_resolution_hours: number | null
}

export interface AdminAnalyticsProperty {
  property_id: string
  owner_id: string
  name: string
  city: string
  listing_status: ListingStatus
  review_summary: ReviewSummary
  complaint_count: number
  room_count: number
  visit_count: number
  freshness: FreshnessSummary
}

export interface AdminComplaintGroup {
  value: string | null
  complaint_count: number
}

export interface AdminBookingCohort {
  cohort_date: string
  requests: number
  approved: number
  confirmed: number
  conversion_rate: number
}

export type PaymentStatus =
  | 'CREATED'
  | 'PENDING'
  | 'AUTHORIZED'
  | 'CAPTURED'
  | 'REFUND_PENDING'
  | 'REFUNDED'
  | 'FAILED'
  | 'EXPIRED'

export interface BookingPayment {
  id: string
  provider: string
  provider_order_id: string | null
  provider_payment_id: string | null
  amount_paise: number
  currency: string
  status: PaymentStatus
  paid_at: string | null
  refunded_at: string | null
}

export interface BookingPaymentOrder {
  booking_id: string
  payment_id: string
  provider_order_id: string
  amount_paise: number
  currency: string
  key_id: string
  checkout_prefill: Record<string, string>
}

export interface BookingPaymentVerification {
  booking_status: BookingStatus
  captured: boolean
  verified: boolean
}

export type FreshnessStatus = 'FRESH' | 'NEEDS_UPDATE' | 'STALE'

export interface RoomFreshness {
  overall: FreshnessStatus
  details: FreshnessStatus
  rent: FreshnessStatus
  availability: FreshnessStatus
  last_verified_at: string | null
}

export interface RoomSearchResult {
  property_id: string
  property_name: string
  room_id: string
  room_number: string
  room_type: RoomType
  monthly_rent_paise: number
  security_deposit_paise: number
  booking_deposit_paise: number
  total_beds: number
  occupied_beds: number
  reserved_beds: number
  available_beds: number
  available_from: string | null
  amenities: PropertyAmenity[]
  property_type: string
  gender_preference: string
  locality: string
  city: string
  latitude: number | null
  longitude: number | null
  cover_image_url: string | null
  average_rating: number
  review_count: number
  freshness: RoomFreshness
}

export interface PropertyDiscoveryResult {
  property_id: string
  property_name: string
  property_type: PropertyType
  gender_preference: GenderPreference
  locality: string
  city: string
  cover_image_url: string | null
  min_rent_paise: number
  max_rent_paise: number
  available_room_count: number
  available_beds: number
  average_rating: number
  review_count: number
}

export type PropertySortOrder = 'rent_asc' | 'rent_desc' | 'rating_desc' | 'freshness'

export interface RoomSearchFilters {
  city?: string
  localities?: string[]
  max_rent_paise?: number
  room_type?: RoomType
  sort: PropertySortOrder
  page: number
  page_size: number
}

export interface RegisterRequest {
  email: string
  password: string
  full_name: string
  phone?: string
  requested_role: 'TENANT' | 'OWNER'
}

export interface RegisterResponse {
  user: PublicUser
  email_confirmation_required: boolean
  access_token?: string
}

export interface LoginRequest {
  email: string
  password: string
}

export interface LoginResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: PublicUser
}

export interface CsrfResponse {
  csrf_token: string
}
