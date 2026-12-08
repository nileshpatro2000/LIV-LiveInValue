import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createBooking, getProperty, getRoom } from '../../api/endpoints'
import type { BookingRecord, PropertyDetail, PropertyRoom } from '../../api/types'
import { RoomDetailPage } from './RoomDetailPage'

const authState = vi.hoisted(() => ({
  user: null as null | {
    id: string
    email: string
    full_name: string
    phone: string | null
    role: 'TENANT' | 'OWNER' | 'ADMIN'
    account_status: 'ACTIVE' | 'SUSPENDED' | 'DEACTIVATED'
  },
}))

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: authState.user }),
}))

vi.mock('../../api/endpoints', () => ({
  createBooking: vi.fn(),
  getProperty: vi.fn(),
  getRoom: vi.fn(),
  recordPageView: vi.fn().mockResolvedValue(undefined),
}))

const createBookingMock = vi.mocked(createBooking)
const getPropertyMock = vi.mocked(getProperty)
const getRoomMock = vi.mocked(getRoom)

const property: PropertyDetail = {
  id: 'property-1',
  owner_id: 'owner-1',
  name: 'Maple House',
  description: 'A quiet, well-connected place to stay.',
  property_type: 'PG',
  gender_preference: 'ANY',
  address_line1: '12 Green Street',
  address_line2: null,
  locality: 'Koregaon Park',
  city: 'Pune',
  state: 'Maharashtra',
  pincode: '411001',
  latitude: null,
  longitude: null,
  rules: {},
  contact_phone: null,
  listing_status: 'PUBLISHED',
  details_verified_at: null,
  created_at: '2026-10-01T00:00:00Z',
  updated_at: '2026-11-01T00:00:00Z',
  images: [],
  amenities: [{ id: 'amenity-1', name: 'Wi-Fi', category: 'CONNECTIVITY', description: null }],
}

const room: PropertyRoom = {
  id: 'room-1',
  property_id: 'property-1',
  room_number: '204',
  title: 'Bright double-sharing room',
  description: 'A furnished room with a balcony.',
  room_type: 'DOUBLE_SHARING',
  floor_number: 2,
  furnishing_status: 'FURNISHED',
  has_attached_bathroom: true,
  has_balcony: true,
  monthly_rent_paise: 8_500_000,
  security_deposit_paise: 10_000_000,
  booking_deposit_paise: 5_000_000,
  total_beds: 4,
  occupied_beds: 1,
  reserved_beds: 1,
  available_beds: 2,
  available_from: null,
  listing_status: 'PUBLISHED',
  details_verified_at: null,
  rent_verified_at: null,
  availability_verified_at: null,
  created_at: '2026-10-01T00:00:00Z',
  updated_at: '2026-11-01T00:00:00Z',
  images: [
    {
      id: 'image-1',
      storage_path: 'room/front.jpg',
      image_url: 'https://images.example.test/front.jpg',
      caption: 'Bright room',
      display_order: 0,
      created_at: '2026-10-01T00:00:00Z',
    },
    {
      id: 'image-2',
      storage_path: 'room/window.jpg',
      image_url: 'https://images.example.test/window.jpg',
      caption: 'Window view',
      display_order: 1,
      created_at: '2026-10-01T00:00:00Z',
    },
  ],
  amenities: [],
}

const booking: BookingRecord = {
  id: 'booking-1',
  tenant_id: 'tenant-1',
  owner_id: 'owner-1',
  property_id: 'property-1',
  room_id: 'room-1',
  beds_requested: 1,
  status: 'REQUESTED',
  move_in_date: '2026-11-15',
  expected_move_out_date: null,
  monthly_rent_per_bed_paise: 8_500_000,
  total_monthly_rent_paise: 8_500_000,
  booking_deposit_per_bed_paise: 5_000_000,
  total_booking_deposit_paise: 5_000_000,
  security_deposit_per_bed_paise: 10_000_000,
  total_security_deposit_paise: 10_000_000,
  tenant_message: null,
  owner_response_note: null,
  cancellation_reason: null,
  requested_at: '2026-11-15T00:00:00Z',
  owner_responded_at: null,
  confirmed_at: null,
  moved_in_at: null,
  cancelled_at: null,
  completed_at: null,
  created_at: '2026-11-15T00:00:00Z',
  updated_at: '2026-11-15T00:00:00Z',
  payment: null,
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/properties/property-1/rooms/room-1']}>
        <Routes>
          <Route path="/properties/:propertyId/rooms/:roomId" element={<RoomDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('RoomDetailPage', () => {
  beforeEach(() => {
    authState.user = {
      id: 'tenant-1',
      email: 'tenant@example.com',
      full_name: 'Taylor Tenant',
      phone: null,
      role: 'TENANT',
      account_status: 'ACTIVE',
    }
    createBookingMock.mockReset()
    getPropertyMock.mockReset()
    getRoomMock.mockReset()
    createBookingMock.mockResolvedValue(booking)
    getPropertyMock.mockResolvedValue(property)
    getRoomMock.mockResolvedValue(room)
  })

  it('shows vacancy, pricing, room photos, and property information', async () => {
    const user = userEvent.setup()
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Bright double-sharing room' })).toBeInTheDocument()
    expect(screen.getByText('vacant beds')).toBeInTheDocument()
    expect(screen.getByText('total beds')).toBeInTheDocument()
    expect(screen.getByText('occupied')).toBeInTheDocument()
    expect(screen.getByText('reserved')).toBeInTheDocument()
    expect(screen.getByText('Monthly rent / bed')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Maple House · Koregaon Park, Pune' })).toHaveAttribute(
      'href',
      '/properties/property-1',
    )
    expect(screen.getByRole('img', { name: 'Bright room' })).toHaveAttribute(
      'src',
      'https://images.example.test/front.jpg',
    )

    await user.click(screen.getByRole('button', { name: 'View full-size photo 2' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('img', { name: 'Window view' })).toHaveAttribute(
      'src',
      'https://images.example.test/window.jpg',
    )
    await user.click(within(dialog).getByRole('button', { name: 'Close full-size photo' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('lets tenants send a dated room request from room details', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.click(await screen.findByRole('button', { name: 'Request this room' }))
    const moveInDate = (await screen.findByLabelText(/Move-in date/)) as HTMLInputElement
    await user.type(await screen.findByLabelText('Message to the owner (optional)'), 'I can move in soon.')
    await user.click(screen.getByRole('button', { name: 'Send request' }))

    await waitFor(() => {
      expect(createBookingMock).toHaveBeenCalledWith(
        {
          room_id: 'room-1',
          beds_requested: 1,
          move_in_date: moveInDate.value,
          tenant_message: 'I can move in soon.',
        },
        expect.any(String),
      )
    })
    expect(await screen.findByText(/owner for review/i)).toBeInTheDocument()
    expect(screen.getByText(/No payment is taken now/)).toBeInTheDocument()
  })

  it('rejects move-out dates that are not after move-in', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.click(await screen.findByRole('button', { name: 'Request this room' }))
    const moveInDate = (await screen.findByLabelText(/Move-in date/)) as HTMLInputElement
    const moveOutDate = screen.getByLabelText('Expected move-out date (optional)')
    fireEvent.change(moveOutDate, { target: { value: moveInDate.value } })
    await user.click(screen.getByRole('button', { name: 'Send request' }))

    expect(await screen.findByText('Expected move-out must be after the move-in date.')).toBeInTheDocument()
    expect(createBookingMock).not.toHaveBeenCalled()
  })

  it('asks visitors to sign in before requesting an available room', async () => {
    authState.user = null
    renderPage()

    expect(await screen.findByRole('link', { name: 'Sign in to request' })).toHaveAttribute('href', '/login')
    expect(screen.queryByRole('button', { name: 'Request this room' })).not.toBeInTheDocument()
  })

  it('does not render a room under a mismatched property route', async () => {
    getRoomMock.mockResolvedValue({ ...room, property_id: 'another-property' })
    renderPage()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This room does not belong to the selected property.',
    )
    expect(screen.queryByRole('button', { name: 'Request this room' })).not.toBeInTheDocument()
  })
})
