import { httpClient } from './httpClient'
import type {
  ApiEnvelope,
  BookingCreateRequest,
  BookingRecord,
  LoginRequest,
  LoginResponse,
  PaginatedResponse,
  PropertyCreateRequest,
  PropertyDetail,
  PropertyDiscoveryResult,
  PropertyImage,
  PropertyImageFinalizeRequest,
  PropertyImageUploadUrl,
  PropertyRoom,
  PublicUser,
  RegisterRequest,
  RegisterResponse,
  RoomSearchFilters,
  RoomSearchResult,
} from './types'

function roomSearchParams(filters: RoomSearchFilters): URLSearchParams {
  const params = new URLSearchParams({
    page: String(filters.page),
    page_size: String(filters.page_size),
    sort: filters.sort,
  })
  if (filters.city) {
    params.set('city', filters.city)
  }
  for (const locality of filters.localities ?? []) {
    params.append('localities', locality)
  }
  if (filters.max_rent_paise !== undefined) {
    params.set('max_rent_paise', String(filters.max_rent_paise))
  }
  if (filters.room_type) {
    params.append('room_types', filters.room_type)
  }
  return params
}

export async function searchRooms(filters: RoomSearchFilters): Promise<PaginatedResponse<RoomSearchResult>> {
  const params = roomSearchParams(filters)
  const response = await httpClient.get<PaginatedResponse<RoomSearchResult>>(`/properties?${params.toString()}`)
  return response.data
}

export async function searchProperties(
  filters: RoomSearchFilters,
): Promise<PaginatedResponse<PropertyDiscoveryResult>> {
  const params = roomSearchParams(filters)
  const response = await httpClient.get<PaginatedResponse<PropertyDiscoveryResult>>(
    `/properties/discovery?${params.toString()}`,
  )
  return response.data
}

export async function getProperty(propertyId: string): Promise<PropertyDetail> {
  const response = await httpClient.get<ApiEnvelope<PropertyDetail>>(
    `/properties/${encodeURIComponent(propertyId)}`,
  )
  return response.data.data
}

export async function recordPageView(propertyId?: string): Promise<void> {
  await httpClient.post('/visits', {
    event_id: crypto.randomUUID(),
    property_id: propertyId ?? null,
  })
}

export async function createProperty(
  payload: PropertyCreateRequest,
  idempotencyKey: string,
): Promise<PropertyDetail> {
  const response = await httpClient.post<ApiEnvelope<PropertyDetail>>('/properties', payload, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  return response.data.data
}

export async function uploadPropertyImage(
  propertyId: string,
  file: File,
  displayOrder: number,
  isCover: boolean,
): Promise<PropertyImage> {
  const uploadResponse = await httpClient.post<ApiEnvelope<PropertyImageUploadUrl>>(
    `/properties/${encodeURIComponent(propertyId)}/images/upload-url`,
    {
      file_name: file.name,
      content_type: file.type,
      file_size_bytes: file.size,
    },
  )
  const upload = uploadResponse.data.data
  if (file.size > upload.max_file_size_bytes) {
    throw new Error('This image exceeds the maximum permitted file size.')
  }

  const storageResponse = await fetch(upload.upload_url, {
    method: 'PUT',
    headers: { 'Content-Type': file.type },
    body: file,
  })
  if (!storageResponse.ok) {
    throw new Error(`Storage rejected the image upload (HTTP ${storageResponse.status}).`)
  }

  const finalizePayload: PropertyImageFinalizeRequest = {
    storage_path: upload.storage_path,
    caption: null,
    display_order: displayOrder,
    is_cover: isCover,
  }
  const finalizeResponse = await httpClient.post<ApiEnvelope<PropertyImage>>(
    `/properties/${encodeURIComponent(propertyId)}/images`,
    finalizePayload,
  )
  return finalizeResponse.data.data
}

export async function getOwnerProperties(
  page: number,
  pageSize: number,
): Promise<PaginatedResponse<PropertyDetail>> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  })
  const response = await httpClient.get<PaginatedResponse<PropertyDetail>>(
    `/owner/properties?${params.toString()}`,
  )
  return response.data
}

export async function getRoom(roomId: string): Promise<PropertyRoom> {
  const response = await httpClient.get<ApiEnvelope<PropertyRoom>>(
    `/rooms/${encodeURIComponent(roomId)}`,
  )
  return response.data.data
}

export async function getPropertyRooms(
  propertyId: string,
  page: number,
  pageSize: number,
  availableOnly = false,
): Promise<PaginatedResponse<PropertyRoom>> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
    available_only: String(availableOnly),
  })
  const response = await httpClient.get<PaginatedResponse<PropertyRoom>>(
    `/properties/${encodeURIComponent(propertyId)}/rooms?${params.toString()}`,
  )
  return response.data
}

export async function createBooking(
  payload: BookingCreateRequest,
  idempotencyKey: string,
): Promise<BookingRecord> {
  const response = await httpClient.post<ApiEnvelope<BookingRecord>>('/bookings', payload, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  return response.data.data
}

export async function registerUser(payload: RegisterRequest): Promise<RegisterResponse> {
  const response = await httpClient.post<ApiEnvelope<RegisterResponse>>('/auth/register', payload, {
    withCredentials: true,
    skipAuth: true,
    skipAuthRefresh: true,
  })
  return response.data.data
}

export async function loginUser(payload: LoginRequest): Promise<LoginResponse> {
  const response = await httpClient.post<ApiEnvelope<LoginResponse>>('/auth/login', payload, {
    withCredentials: true,
    skipAuth: true,
    skipAuthRefresh: true,
  })
  return response.data.data
}

export async function getCurrentProfile(): Promise<PublicUser> {
  const response = await httpClient.get<ApiEnvelope<PublicUser>>('/auth/me')
  return response.data.data
}
