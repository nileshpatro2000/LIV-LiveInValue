import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  createOwnerRoom,
  getOwnerProperty,
  getOwnerPropertyRooms,
  patchOwnerRoom,
  publishOwnerProperty,
  uploadOwnerRoomImage,
  type OwnerProperty,
  type OwnerRoom,
} from '../../api/ownerRooms'
import { OwnerPropertyRoomsPage } from './OwnerPropertyRoomsPage'

const authMock = vi.hoisted(() => ({ role: 'OWNER' as 'OWNER' | 'TENANT' }))

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({
    user: { role: authMock.role, full_name: 'Olivia Owner', email: 'owner@example.test' },
  }),
}))

vi.mock('../../api/ownerRooms', () => ({
  createOwnerRoom: vi.fn(),
  getOwnerProperty: vi.fn(),
  getOwnerPropertyRooms: vi.fn(),
  patchOwnerRoom: vi.fn(),
  publishOwnerProperty: vi.fn(),
  uploadOwnerRoomImage: vi.fn(),
}))

const property: OwnerProperty = {
  id: 'property-1',
  name: 'Maple House',
  listing_status: 'DRAFT',
  details_verified_at: null,
}

const room: OwnerRoom = {
  id: 'room-1',
  property_id: property.id,
  room_number: '101',
  title: 'Garden room',
  description: null,
  room_type: 'DOUBLE_SHARING',
  floor_number: 1,
  furnishing_status: 'FURNISHED',
  has_attached_bathroom: true,
  has_balcony: false,
  monthly_rent_paise: 8_500_000,
  security_deposit_paise: 10_000_000,
  booking_deposit_paise: 5_000_000,
  total_beds: 2,
  occupied_beds: 1,
  reserved_beds: 0,
  available_beds: 1,
  available_from: '2026-12-01',
  listing_status: 'DRAFT',
  details_verified_at: '2026-11-20T10:00:00Z',
  rent_verified_at: '2026-11-20T10:00:00Z',
  availability_verified_at: null,
  freshness: {
    overall: 'STALE',
    details: 'FRESH',
    rent: 'FRESH',
    availability: 'STALE',
    last_verified_at: '2026-11-20T10:00:00Z',
  },
  created_at: '2026-11-20T10:00:00Z',
  updated_at: '2026-11-20T10:00:00Z',
  images: [],
  amenities: [],
}

const getOwnerPropertyMock = vi.mocked(getOwnerProperty)
const getOwnerPropertyRoomsMock = vi.mocked(getOwnerPropertyRooms)
const createOwnerRoomMock = vi.mocked(createOwnerRoom)
const patchOwnerRoomMock = vi.mocked(patchOwnerRoom)
const publishOwnerPropertyMock = vi.mocked(publishOwnerProperty)
const uploadOwnerRoomImageMock = vi.mocked(uploadOwnerRoomImage)

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/owner/properties/property-1/rooms']}>
        <Routes>
          <Route element={<OwnerPropertyRoomsPage />} path="/owner/properties/:propertyId/rooms" />
          <Route element={<div>Owner home</div>} path="/owner/dashboard" />
          <Route element={<div>Owner properties</div>} path="/owner/properties" />
          <Route element={<div>Tenant home</div>} path="/tenant/dashboard" />
          <Route element={<div>Login</div>} path="/login" />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('OwnerPropertyRoomsPage', () => {
  beforeEach(() => {
    authMock.role = 'OWNER'
    getOwnerPropertyMock.mockReset().mockResolvedValue(property)
    getOwnerPropertyRoomsMock.mockReset().mockResolvedValue({
      items: [room],
      page: 1,
      page_size: 100,
      total: 1,
      total_pages: 1,
    })
    createOwnerRoomMock.mockReset().mockResolvedValue(room)
    patchOwnerRoomMock.mockReset().mockResolvedValue(room)
    publishOwnerPropertyMock.mockReset().mockResolvedValue({ ...property, listing_status: 'PUBLISHED' })
    uploadOwnerRoomImageMock.mockReset().mockResolvedValue({
      id: 'room-image-1',
      storage_path: 'rooms/room-1/photo.jpg',
      image_url: 'https://storage.example/room-photo',
      caption: null,
      display_order: 0,
      created_at: '2026-12-05T10:00:00Z',
    })
  })

  it('lists draft rooms and shows verification directly from API timestamps', async () => {
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Garden room' })).toBeInTheDocument()
    expect(screen.getAllByText('Draft')).toHaveLength(2)
    expect(screen.getByText('Overall: Stale')).toBeInTheDocument()
    expect(screen.getByText('Details: Fresh')).toBeInTheDocument()
    expect(screen.getByText('Availability: Stale')).toBeInTheDocument()
    expect(screen.getByText(/Room details verified/)).toBeInTheDocument()
    expect(screen.getByText('Availability: Not yet verified')).toBeInTheDocument()
    expect(getOwnerPropertyRoomsMock).toHaveBeenCalledWith('property-1', 1, 100)
  })

  it('patches room beds, availability, and rent through the edit form', async () => {
    const user = userEvent.setup()
    renderPage()
    await user.click(await screen.findByRole('button', { name: 'Edit room' }))

    const form = screen.getByRole('form', { name: 'Edit room form' })
    await user.clear(within(form).getByRole('spinbutton', { name: 'Total beds' }))
    await user.type(within(form).getByRole('spinbutton', { name: 'Total beds' }), '3')
    await user.clear(within(form).getByRole('spinbutton', { name: 'Monthly rent per bed (₹)' }))
    await user.type(within(form).getByRole('spinbutton', { name: 'Monthly rent per bed (₹)' }), '90000')
    fireEvent.change(within(form).getByLabelText('Available from'), { target: { value: '2027-01-15' } })
    await user.click(within(form).getByRole('button', { name: 'Save room changes' }))

    await waitFor(() => {
      expect(patchOwnerRoomMock).toHaveBeenCalledWith('room-1', {
        room_number: '101',
        title: 'Garden room',
        description: null,
        room_type: 'DOUBLE_SHARING',
        floor_number: 1,
        furnishing_status: 'FURNISHED',
        has_attached_bathroom: true,
        has_balcony: false,
        monthly_rent_paise: 9_000_000,
        security_deposit_paise: 10_000_000,
        booking_deposit_paise: 5_000_000,
        total_beds: 3,
        available_from: '2027-01-15',
        amenity_ids: [],
      })
    })
  })

  it('creates a room with an idempotency key and publishes only through the publish API', async () => {
    const user = userEvent.setup()
    renderPage()
    await user.click(await screen.findByRole('button', { name: 'Add a room' }))
    const form = screen.getByRole('form', { name: 'Create room form' })
    await user.type(within(form).getByRole('textbox', { name: 'Room number' }), '102')
    await user.type(within(form).getByRole('spinbutton', { name: 'Monthly rent per bed (₹)' }), '12000.50')
    await user.type(within(form).getByRole('spinbutton', { name: 'Booking deposit per bed (₹)' }), '1000')
    await user.click(within(form).getByRole('button', { name: 'Create room' }))

    await waitFor(() => {
      expect(createOwnerRoomMock).toHaveBeenCalledWith(
        'property-1',
        expect.objectContaining({
          room_number: '102',
          monthly_rent_paise: 1_200_050,
          booking_deposit_paise: 100_000,
          total_beds: 1,
          available_from: null,
        }),
        expect.any(String),
      )
    })

    await user.click(await screen.findByRole('button', { name: 'Publish property' }))
    await waitFor(() => {
      expect(publishOwnerPropertyMock).toHaveBeenCalledWith('property-1')
    })
  })

  it('uploads multiple room photos in display order from the owner room card', async () => {
    const user = userEvent.setup()
    renderPage()
    await screen.findByRole('heading', { name: 'Garden room' })

    const firstPhoto = new File(['front'], 'front.jpg', { type: 'image/jpeg' })
    const secondPhoto = new File(['window'], 'window.png', { type: 'image/png' })
    await user.upload(screen.getByLabelText('Choose photos for room 101'), [firstPhoto, secondPhoto])
    expect(screen.getByText('front.jpg')).toBeInTheDocument()
    expect(screen.getByText('window.png')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Upload selected photos' }))

    await waitFor(() => {
      expect(uploadOwnerRoomImageMock).toHaveBeenNthCalledWith(1, 'room-1', firstPhoto, 0)
      expect(uploadOwnerRoomImageMock).toHaveBeenNthCalledWith(2, 'room-1', secondPhoto, 1)
    })
    expect(await screen.findByText('2 room photos uploaded.')).toBeInTheDocument()
  })

  it('keeps successful uploads and retries only the remaining room photos after a partial failure', async () => {
    const user = userEvent.setup()
    uploadOwnerRoomImageMock
      .mockResolvedValueOnce({
        id: 'room-image-1',
        storage_path: 'rooms/room-1/first.jpg',
        image_url: 'https://storage.example/first',
        caption: null,
        display_order: 0,
        created_at: '2026-12-05T10:00:00Z',
      })
      .mockRejectedValueOnce(new Error('Temporary Storage failure'))
      .mockResolvedValueOnce({
        id: 'room-image-2',
        storage_path: 'rooms/room-1/second.jpg',
        image_url: 'https://storage.example/second',
        caption: null,
        display_order: 1,
        created_at: '2026-12-05T10:01:00Z',
      })
    renderPage()
    await screen.findByRole('heading', { name: 'Garden room' })

    const firstPhoto = new File(['front'], 'front.jpg', { type: 'image/jpeg' })
    const secondPhoto = new File(['window'], 'window.jpg', { type: 'image/jpeg' })
    await user.upload(screen.getByLabelText('Choose photos for room 101'), [firstPhoto, secondPhoto])
    await user.click(screen.getByRole('button', { name: 'Upload selected photos' }))

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(await screen.findByRole('status')).toHaveTextContent(
      '1 of 2 photos saved. Retry to continue with the remaining photos.',
    )
    await user.click(screen.getByRole('button', { name: 'Retry remaining uploads' }))

    await waitFor(() => {
      expect(uploadOwnerRoomImageMock).toHaveBeenCalledTimes(3)
      expect(uploadOwnerRoomImageMock).toHaveBeenNthCalledWith(3, 'room-1', secondPhoto, 1)
    })
    expect(await screen.findByText('2 room photos uploaded.')).toBeInTheDocument()
  })

  it('redirects non-owners out of the owner room workspace', async () => {
    authMock.role = 'TENANT'
    renderPage()

    expect(await screen.findByText('Tenant home')).toBeInTheDocument()
    expect(getOwnerPropertyMock).not.toHaveBeenCalled()
    expect(getOwnerPropertyRoomsMock).not.toHaveBeenCalled()
  })
})
