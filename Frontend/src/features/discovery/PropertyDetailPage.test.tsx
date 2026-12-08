import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getProperty, getPropertyRooms } from '../../api/endpoints'
import type { PaginatedResponse, PropertyDetail, PropertyRoom } from '../../api/types'
import { PropertyDetailPage } from './PropertyDetailPage'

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
  getProperty: vi.fn(),
  getPropertyRooms: vi.fn(),
  recordPageView: vi.fn().mockResolvedValue(undefined),
}))

const getPropertyMock = vi.mocked(getProperty)
const getPropertyRoomsMock = vi.mocked(getPropertyRooms)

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
  rules: { visitors_allowed: false, curfew: '10 PM' },
  contact_phone: null,
  listing_status: 'PUBLISHED',
  details_verified_at: '2026-11-01T00:00:00Z',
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
  images: [],
  amenities: [],
}

function roomsResponse(items: PropertyRoom[] = [room]): PaginatedResponse<PropertyRoom> {
  return { items, page: 1, page_size: 100, total: 101, total_pages: 2 }
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/properties/property-1']}>
        <Routes>
          <Route path="/properties/:propertyId" element={<PropertyDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('PropertyDetailPage', () => {
  beforeEach(() => {
    authState.user = {
      id: 'tenant-1',
      email: 'tenant@example.com',
      full_name: 'Taylor Tenant',
      phone: null,
      role: 'TENANT',
      account_status: 'ACTIVE',
    }
    getPropertyMock.mockReset()
    getPropertyRoomsMock.mockReset()
    getPropertyMock.mockResolvedValue(property)
    getPropertyRoomsMock.mockResolvedValue(roomsResponse())
  })

  it('shows property information, room prices, and links to room details', async () => {
    const user = userEvent.setup()
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Maple House' })).toBeInTheDocument()
    expect(screen.getByText('Koregaon Park, Pune, Maharashtra')).toBeInTheDocument()
    expect(screen.getByText('A quiet, well-connected place to stay.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Rooms with vacant beds' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'What this place offers' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'House rules' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Bright double-sharing room' })).toBeInTheDocument()
    expect(screen.getByText('₹85,000')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View beds and details' })).toHaveAttribute(
      'href',
      '/properties/property-1/rooms/room-1',
    )
    expect(screen.queryByRole('button', { name: 'Request this room' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => {
      expect(getPropertyRoomsMock).toHaveBeenLastCalledWith('property-1', 2, 100, true)
    })
  })

  it('opens a property photo at full size and supports a single-photo gallery', async () => {
    const user = userEvent.setup()
    getPropertyMock.mockResolvedValue({
      ...property,
      images: [
        {
          id: 'property-image-1',
          storage_path: 'properties/front.jpg',
          image_url: 'https://images.example.test/property-front.jpg',
          caption: '"Bedroom" by Example Artist — CC BY 4.0; https://www.flickr.com/photos/example/1234',
          display_order: 0,
          is_cover: true,
          created_at: '2026-10-01T00:00:00Z',
        },
      ],
    })
    renderPage()

    expect(await screen.findByRole('region', { name: 'Maple House photos' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Openverse' })).toHaveAttribute(
      'href',
      'https://openverse.org/',
    )
    await user.click(screen.getByRole('button', { name: 'View full-size photo 1' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('img', { name: /Bedroom/ })).toHaveAttribute(
      'src',
      'https://images.example.test/property-front.jpg',
    )
    expect(within(dialog).getByRole('link', { name: 'View photo source and license' })).toHaveAttribute(
      'href',
      'https://www.flickr.com/photos/example/1234',
    )
    await user.click(screen.getByRole('button', { name: 'Close full-size photo' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('shows a dedicated empty state when no rooms have vacant beds', async () => {
    getPropertyRoomsMock.mockResolvedValue({
      items: [],
      page: 1,
      page_size: 100,
      total: 0,
      total_pages: 0,
    })
    renderPage()

    expect(await screen.findByRole('heading', { name: 'No vacant beds at the moment' })).toBeInTheDocument()
  })

  it('shows an explicit retry action when property details fail to load', async () => {
    getPropertyMock.mockRejectedValue(new Error('Gateway unavailable'))
    renderPage()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'We could not load this property. Please try again.',
    )
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  })
})
