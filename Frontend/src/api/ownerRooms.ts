import { httpClient } from './httpClient'
import type { RoomFreshness } from './types'

export type OwnerRoomType =
  | 'SINGLE'
  | 'DOUBLE_SHARING'
  | 'TRIPLE_SHARING'
  | 'FOUR_SHARING'
  | 'PRIVATE'
  | 'STUDIO'

export type OwnerFurnishingStatus = 'FURNISHED' | 'SEMI_FURNISHED' | 'UNFURNISHED'
export type OwnerListingStatus = 'DRAFT' | 'PUBLISHED' | 'INACTIVE' | 'ARCHIVED'

export interface OwnerRoomImage {
  id: string
  storage_path: string
  image_url: string
  caption: string | null
  display_order: number
  created_at: string
}

export interface OwnerRoom {
  id: string
  property_id: string
  room_number: string
  title: string | null
  description: string | null
  room_type: OwnerRoomType
  floor_number: number | null
  furnishing_status: OwnerFurnishingStatus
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
  listing_status: OwnerListingStatus
  details_verified_at: string | null
  rent_verified_at: string | null
  availability_verified_at: string | null
  freshness: RoomFreshness
  created_at: string
  updated_at: string
  images: OwnerRoomImage[]
  amenities: Array<{ id: string; name: string; category: string; description: string | null }>
}

export interface OwnerProperty {
  id: string
  name: string
  listing_status: OwnerListingStatus
  details_verified_at: string | null
}

export interface OwnerRoomCreateRequest {
  room_number: string
  title: string | null
  description: string | null
  room_type: OwnerRoomType
  floor_number: number | null
  furnishing_status: OwnerFurnishingStatus
  has_attached_bathroom: boolean
  has_balcony: boolean
  monthly_rent_paise: number
  security_deposit_paise: number
  booking_deposit_paise: number
  total_beds: number
  available_from: string | null
  amenity_ids: string[]
}

export type OwnerRoomPatchRequest = Partial<OwnerRoomCreateRequest>

interface ApiEnvelope<T> {
  data: T
}

interface OwnerRoomPage {
  items: OwnerRoom[]
  page: number
  page_size: number
  total: number
  total_pages: number
}

interface RoomImageUploadUrl {
  storage_path: string
  upload_url: string
  max_file_size_bytes: number
}

interface RoomImageFinalizeRequest {
  storage_path: string
  caption: string | null
  display_order: number
}

export async function getOwnerProperty(propertyId: string): Promise<OwnerProperty> {
  const response = await httpClient.get<ApiEnvelope<OwnerProperty>>(
    `/properties/${encodeURIComponent(propertyId)}`,
  )
  return response.data.data
}

export async function getOwnerPropertyRooms(
  propertyId: string,
  page = 1,
  pageSize = 100,
): Promise<OwnerRoomPage> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
    available_only: 'false',
  })
  const response = await httpClient.get<OwnerRoomPage>(
    `/properties/${encodeURIComponent(propertyId)}/rooms?${params.toString()}`,
  )
  return response.data
}

export async function createOwnerRoom(
  propertyId: string,
  payload: OwnerRoomCreateRequest,
  idempotencyKey: string,
): Promise<OwnerRoom> {
  const response = await httpClient.post<ApiEnvelope<OwnerRoom>>(
    `/properties/${encodeURIComponent(propertyId)}/rooms`,
    payload,
    { headers: { 'Idempotency-Key': idempotencyKey } },
  )
  return response.data.data
}

export async function patchOwnerRoom(
  roomId: string,
  payload: OwnerRoomPatchRequest,
): Promise<OwnerRoom> {
  const response = await httpClient.patch<ApiEnvelope<OwnerRoom>>(
    `/rooms/${encodeURIComponent(roomId)}`,
    payload,
  )
  return response.data.data
}

export async function uploadOwnerRoomImage(
  roomId: string,
  file: File,
  displayOrder: number,
): Promise<OwnerRoomImage> {
  const uploadResponse = await httpClient.post<ApiEnvelope<RoomImageUploadUrl>>(
    `/rooms/${encodeURIComponent(roomId)}/images/upload-url`,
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

  const finalizePayload: RoomImageFinalizeRequest = {
    storage_path: upload.storage_path,
    caption: null,
    display_order: displayOrder,
  }
  const finalizeResponse = await httpClient.post<ApiEnvelope<OwnerRoomImage>>(
    `/rooms/${encodeURIComponent(roomId)}/images`,
    finalizePayload,
  )
  return finalizeResponse.data.data
}

export async function publishOwnerProperty(propertyId: string): Promise<OwnerProperty> {
  const response = await httpClient.post<ApiEnvelope<OwnerProperty>>(
    `/properties/${encodeURIComponent(propertyId)}/publish`,
  )
  return response.data.data
}
