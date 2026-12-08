import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { httpClient } from './httpClient'
import {
  createOwnerRoom,
  getOwnerPropertyRooms,
  patchOwnerRoom,
  publishOwnerProperty,
  uploadOwnerRoomImage,
  type OwnerRoomCreateRequest,
} from './ownerRooms'

vi.mock('./httpClient', () => ({
  httpClient: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
  },
}))

const httpGetMock = vi.mocked(httpClient.get)
const httpPostMock = vi.mocked(httpClient.post)
const httpPatchMock = vi.mocked(httpClient.patch)

describe('owner room API contracts', () => {
  beforeEach(() => {
    httpGetMock.mockReset()
    httpPostMock.mockReset()
    httpPatchMock.mockReset()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('requests every owner room, including drafts, with the backend pagination contract', async () => {
    const page = { items: [], page: 1, page_size: 100, total: 0, total_pages: 0 }
    httpGetMock.mockResolvedValue({ data: page })

    await expect(getOwnerPropertyRooms('property/1')).resolves.toEqual(page)
    expect(httpGetMock).toHaveBeenCalledWith(
      '/properties/property%2F1/rooms?page=1&page_size=100&available_only=false',
    )
  })

  it('uses the owner create, patch, and publish routes with their required methods', async () => {
    const room = { id: 'room-1' }
    const property = { id: 'property-1', listing_status: 'PUBLISHED' }
    const createPayload: OwnerRoomCreateRequest = {
      room_number: '101',
      title: null,
      description: null,
      room_type: 'DOUBLE_SHARING',
      floor_number: null,
      furnishing_status: 'FURNISHED',
      has_attached_bathroom: false,
      has_balcony: false,
      monthly_rent_paise: 1_000_000,
      security_deposit_paise: 0,
      booking_deposit_paise: 0,
      total_beds: 2,
      available_from: null,
      amenity_ids: [],
    }
    httpPostMock.mockResolvedValue({ data: { data: room } })
    httpPatchMock.mockResolvedValue({ data: { data: room } })

    await createOwnerRoom('property-1', createPayload, 'key-1')
    await patchOwnerRoom('room-1', { total_beds: 3 })
    httpPostMock.mockResolvedValue({ data: { data: property } })
    await publishOwnerProperty('property-1')

    expect(httpPostMock).toHaveBeenNthCalledWith(
      1,
      '/properties/property-1/rooms',
      createPayload,
      { headers: { 'Idempotency-Key': 'key-1' } },
    )
    expect(httpPatchMock).toHaveBeenCalledWith('/rooms/room-1', { total_beds: 3 })
    expect(httpPostMock).toHaveBeenNthCalledWith(2, '/properties/property-1/publish')
  })

  it('uploads room image bytes to signed Storage and finalizes each image with its order', async () => {
    const file = new File(['image bytes'], 'room window.png', { type: 'image/png' })
    const image = {
      id: 'image-1',
      storage_path: 'rooms/room-1/image.png',
      image_url: 'https://storage.example/room-image',
      caption: null,
      display_order: 2,
      created_at: '2026-12-05T10:00:00Z',
    }
    const storageFetch = vi.fn().mockResolvedValue({ ok: true, status: 200 })
    vi.stubGlobal('fetch', storageFetch)
    httpPostMock
      .mockResolvedValueOnce({
        data: {
          data: {
            storage_path: 'rooms/room-1/image.png',
            upload_url: 'https://storage.example/signed-upload',
            max_file_size_bytes: 1024,
          },
        },
      })
      .mockResolvedValueOnce({ data: { data: image } })

    await expect(uploadOwnerRoomImage('room/1', file, 2)).resolves.toEqual(image)

    expect(httpPostMock).toHaveBeenNthCalledWith(
      1,
      '/rooms/room%2F1/images/upload-url',
      {
        file_name: file.name,
        content_type: file.type,
        file_size_bytes: file.size,
      },
    )
    expect(storageFetch).toHaveBeenCalledWith('https://storage.example/signed-upload', {
      method: 'PUT',
      headers: { 'Content-Type': 'image/png' },
      body: file,
    })
    expect(httpPostMock).toHaveBeenNthCalledWith(
      2,
      '/rooms/room%2F1/images',
      {
        storage_path: 'rooms/room-1/image.png',
        caption: null,
        display_order: 2,
      },
    )
  })

  it('does not finalize a room image when Storage rejects the upload', async () => {
    const file = new File(['image bytes'], 'room.jpg', { type: 'image/jpeg' })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 413 }))
    httpPostMock.mockResolvedValueOnce({
      data: {
        data: {
          storage_path: 'rooms/room-1/image.jpg',
          upload_url: 'https://storage.example/signed-upload',
          max_file_size_bytes: 1024,
        },
      },
    })

    await expect(uploadOwnerRoomImage('room-1', file, 0)).rejects.toThrow(
      'Storage rejected the image upload (HTTP 413).',
    )
    expect(httpPostMock).toHaveBeenCalledTimes(1)
  })
})
