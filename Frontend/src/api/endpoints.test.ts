import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createBooking, createProperty, getOwnerProperties, getProperty, getPropertyRooms, getRoom, searchProperties, searchRooms, uploadPropertyImage } from './endpoints'

const httpMocks = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))

vi.mock('./httpClient', () => ({
  httpClient: { get: httpMocks.get, post: httpMocks.post },
}))

describe('searchRooms', () => {
  beforeEach(() => {
    httpMocks.get.mockReset()
    httpMocks.post.mockReset()
    httpMocks.get.mockResolvedValue({
      data: { items: [], page: 2, page_size: 12, total: 0, total_pages: 0 },
    })
  })

  describe('property details endpoints', () => {
    beforeEach(() => {
      httpMocks.get.mockReset()
    })

    it('unwraps the property detail response', async () => {
      const property = { id: 'property-1', name: 'Maple House' }
      httpMocks.get.mockResolvedValue({ data: { data: property } })

      await expect(getProperty('property-1')).resolves.toEqual(property)
      expect(httpMocks.get).toHaveBeenCalledWith('/properties/property-1')
    })

    it('requests a paginated owner-scoped property list', async () => {
      const properties = { items: [], page: 2, page_size: 20, total: 0, total_pages: 0 }
      httpMocks.get.mockResolvedValue({ data: properties })

      await expect(getOwnerProperties(2, 20)).resolves.toEqual(properties)
      expect(httpMocks.get).toHaveBeenCalledWith('/owner/properties?page=2&page_size=20')
    })

    it('creates a property with its idempotency key', async () => {
      const request = {
        name: 'Maple House',
        description: null,
        property_type: 'PG' as const,
        gender_preference: 'ANY' as const,
        address_line1: '12 Park Road',
        address_line2: null,
        locality: 'Koregaon Park',
        city: 'Pune',
        state: 'Maharashtra',
        pincode: '411001',
        rules: {},
        contact_phone: null,
        amenity_ids: [],
      }
      const property = { id: 'property-1', name: 'Maple House', listing_status: 'DRAFT' }
      httpMocks.post.mockResolvedValue({ data: { data: property } })

      await expect(createProperty(request, 'property-request-1')).resolves.toEqual(property)
      expect(httpMocks.post).toHaveBeenCalledWith('/properties', request, {
        headers: { 'Idempotency-Key': 'property-request-1' },
      })
    })

    it('uploads image bytes directly to the signed Storage URL and then finalizes metadata', async () => {
      const file = new File(['image'], 'front.jpg', { type: 'image/jpeg' })
      const image = {
        id: 'image-1',
        storage_path: 'properties/property-1/owner-1/front.jpg',
        image_url: 'https://storage.example.test/signed/read',
        caption: null,
        display_order: 0,
        is_cover: true,
        created_at: '2026-01-01T00:00:00Z',
      }
      const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200 })
      vi.stubGlobal('fetch', fetchMock)
      httpMocks.post
        .mockResolvedValueOnce({
          data: {
            data: {
              storage_path: image.storage_path,
              upload_url: 'https://storage.example.test/signed/upload',
              expires_in_seconds: 7200,
              max_file_size_bytes: 10_000,
              content_type: 'image/jpeg',
            },
          },
        })
        .mockResolvedValueOnce({ data: { data: image } })

      await expect(uploadPropertyImage('property-1', file, 0, true)).resolves.toEqual(image)
      expect(httpMocks.post).toHaveBeenNthCalledWith(
        1,
        '/properties/property-1/images/upload-url',
        { file_name: 'front.jpg', content_type: 'image/jpeg', file_size_bytes: file.size },
      )
      expect(fetchMock).toHaveBeenCalledWith('https://storage.example.test/signed/upload', {
        method: 'PUT',
        headers: { 'Content-Type': 'image/jpeg' },
        body: file,
      })
      expect(httpMocks.post).toHaveBeenNthCalledWith(2, '/properties/property-1/images', {
        storage_path: image.storage_path,
        caption: null,
        display_order: 0,
        is_cover: true,
      })
      vi.unstubAllGlobals()
    })

    it('requests a paginated list of property rooms', async () => {
      const rooms = { items: [], page: 2, page_size: 6, total: 8, total_pages: 2 }
      httpMocks.get.mockResolvedValue({ data: rooms })

      await expect(getPropertyRooms('property-1', 2, 100, true)).resolves.toEqual(rooms)
      expect(httpMocks.get).toHaveBeenCalledWith(
        '/properties/property-1/rooms?page=2&page_size=100&available_only=true',
      )
    })

    it('unwraps the full room detail response', async () => {
      const room = { id: 'room-1', available_beds: 2 }
      httpMocks.get.mockResolvedValue({ data: { data: room } })

      await expect(getRoom('room-1')).resolves.toEqual(room)
      expect(httpMocks.get).toHaveBeenCalledWith('/rooms/room-1')
    })
  })

  describe('createBooking', () => {
    beforeEach(() => {
      httpMocks.post.mockReset()
    })

    it('sends the booking request with its idempotency key', async () => {
      const request = {
        room_id: 'room-1',
        beds_requested: 1,
        move_in_date: '2026-12-01',
      }
      const booking = { id: 'booking-1', status: 'REQUESTED' }
      httpMocks.post.mockResolvedValue({ data: { data: booking } })

      await expect(createBooking(request, 'request-key-1')).resolves.toEqual(booking)
      expect(httpMocks.post).toHaveBeenCalledWith('/bookings', request, {
        headers: { 'Idempotency-Key': 'request-key-1' },
      })
    })
  })

  it('serializes room types as repeated API query keys', async () => {
    await searchRooms({
      city: 'Pune',
      localities: ['Gowlidoddy', 'Ameerpet'],
      max_rent_paise: 9_000_000,
      room_type: 'DOUBLE_SHARING',
      sort: 'rent_asc',
      page: 2,
      page_size: 12,
    })

    const requestUrl = httpMocks.get.mock.calls[0][0] as string
    const params = new URLSearchParams(requestUrl.split('?')[1])
    expect(params.get('city')).toBe('Pune')
    expect(params.getAll('localities')).toEqual(['Gowlidoddy', 'Ameerpet'])
    expect(params.get('max_rent_paise')).toBe('9000000')
    expect(params.getAll('room_types')).toEqual(['DOUBLE_SHARING'])
    expect(params.get('page')).toBe('2')
  })

  it('requests property-level discovery results with the shared filters', async () => {
    await searchProperties({
      city: 'Pune',
      localities: ['Gowlidoddy', 'Ameerpet'],
      max_rent_paise: 9_000_000,
      room_type: 'DOUBLE_SHARING',
      sort: 'rent_asc',
      page: 2,
      page_size: 12,
    })

    const requestUrl = httpMocks.get.mock.calls[0][0] as string
    expect(requestUrl).toContain('/properties/discovery?')
    const params = new URLSearchParams(requestUrl.split('?')[1])
    expect(params.getAll('localities')).toEqual(['Gowlidoddy', 'Ameerpet'])
    expect(params.get('max_rent_paise')).toBe('9000000')
    expect(params.getAll('room_types')).toEqual(['DOUBLE_SHARING'])
    expect(params.get('page')).toBe('2')
  })
})
