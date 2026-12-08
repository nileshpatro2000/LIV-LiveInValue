import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getOwnerComplaintMetrics, getOwnerAnalyticsOverview, getOwnerPropertyHealth } from '../../api/analytics'
import { getOwnerProperties } from '../../api/endpoints'
import type {
  OwnerAnalyticsOverview,
  OwnerPropertyHealth,
  PropertyDetail,
  PublicUser,
} from '../../api/types'
import { OwnerInsightsPage } from './OwnerInsightsPage'

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: owner }),
}))

vi.mock('../../api/analytics', () => ({
  getOwnerAnalyticsOverview: vi.fn(),
  getOwnerPropertyHealth: vi.fn(),
  getOwnerComplaintMetrics: vi.fn(),
}))

vi.mock('../../api/endpoints', () => ({
  getOwnerProperties: vi.fn(),
}))

vi.mock('../reviews/PropertyReviews', () => ({
  PropertyReviews: ({ propertyId }: { propertyId: string }) => <div>Reviews for {propertyId}</div>,
}))

const owner: PublicUser = {
  id: 'owner-1',
  email: 'owner@example.test',
  full_name: 'Olivia Owner',
  phone: null,
  role: 'OWNER',
  account_status: 'ACTIVE',
}

const property: PropertyDetail = {
  id: 'property-1',
  owner_id: owner.id,
  name: 'Maple House',
  description: null,
  property_type: 'PG',
  gender_preference: 'ANY',
  address_line1: '12 Park Road',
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
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-02T00:00:00Z',
  images: [],
  amenities: [],
}

const overview: OwnerAnalyticsOverview = {
  period: { from_date: '2026-01-01', to_date: '2026-01-30' },
  property_count: 1,
  visit_count: 12,
  review_summary: { average_rating: 4.5, review_count: 2 },
  freshness: { fresh_rooms: 3, needs_update_rooms: 1, stale_rooms: 0, room_count: 4 },
  complaints: {
    total: 2,
    open: 1,
    in_progress: 1,
    resolved: 0,
    user_confirmed: 0,
    resolution_rate: 0,
    average_resolution_hours: null,
  },
  bookings: { requests: 4, approved: 2, confirmed: 2, conversion_rate: 0.5 },
}

const health: OwnerPropertyHealth = {
  property_id: property.id,
  period: overview.period,
  visit_count: 7,
  review_summary: overview.review_summary,
  complaints: overview.complaints,
  freshness: overview.freshness,
  booking_summary: overview.bookings,
}

const getOverviewMock = vi.mocked(getOwnerAnalyticsOverview)
const getHealthMock = vi.mocked(getOwnerPropertyHealth)
const getComplaintMetricsMock = vi.mocked(getOwnerComplaintMetrics)
const getPropertiesMock = vi.mocked(getOwnerProperties)

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <OwnerInsightsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('OwnerInsightsPage', () => {
  beforeEach(() => {
    getOverviewMock.mockReset().mockResolvedValue(overview)
    getHealthMock.mockReset().mockResolvedValue(health)
    getComplaintMetricsMock.mockReset().mockResolvedValue({
      items: [{ property_id: property.id, status: 'OPEN', category: 'WATER', priority: 'HIGH', complaint_count: 1 }],
      page: 1,
      page_size: 50,
      total: 1,
      total_pages: 1,
    })
    getPropertiesMock.mockReset().mockResolvedValue({
      items: [property],
      page: 1,
      page_size: 100,
      total: 1,
      total_pages: 1,
    })
  })

  it('shows portfolio metrics and selected-property health from the analytics APIs', async () => {
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Property insights' })).toBeInTheDocument()
    expect(await screen.findByText('4.50 / 5')).toBeInTheDocument()
    expect(await screen.findByText('All-time views across your properties')).toBeInTheDocument()
    expect(await screen.findByText('All-time views for this listing')).toBeInTheDocument()
    expect(screen.getByText('12')).toBeInTheDocument()
    expect(screen.getByText('7')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Maple House' })).toBeInTheDocument()
    expect(await screen.findByText('Reviews for property-1')).toBeInTheDocument()
    expect(screen.getByText('water')).toBeInTheDocument()
    expect(getOverviewMock).toHaveBeenCalledOnce()
    expect(getHealthMock).toHaveBeenCalledWith(property.id)
    expect(getComplaintMetricsMock).toHaveBeenCalledWith({
      propertyId: property.id,
      page: 1,
      pageSize: 50,
    })
  })

  it('shows an explicit empty state when the owner has no properties', async () => {
    getPropertiesMock.mockResolvedValue({
      items: [],
      page: 1,
      page_size: 100,
      total: 0,
      total_pages: 0,
    })
    renderPage()

    expect(await screen.findByRole('heading', { name: 'No properties to analyze yet' })).toBeInTheDocument()
    expect(getHealthMock).not.toHaveBeenCalled()
  })

  it('loads health for the selected property', async () => {
    const user = userEvent.setup()
    const secondProperty = { ...property, id: 'property-2', name: 'Cedar Flat' }
    getPropertiesMock.mockResolvedValue({
      items: [property, secondProperty],
      page: 1,
      page_size: 100,
      total: 2,
      total_pages: 1,
    })
    getHealthMock.mockResolvedValue({ ...health, property_id: secondProperty.id })

    renderPage()
    const propertySelect = await screen.findByRole('combobox', { name: 'Property' })
    await user.click(propertySelect)
    await user.click(await screen.findByRole('option', { name: 'Cedar Flat · Pune' }))

    expect(await screen.findByText('Reviews for property-2')).toBeInTheDocument()
    expect(getHealthMock).toHaveBeenCalledWith(secondProperty.id)
  })
})
