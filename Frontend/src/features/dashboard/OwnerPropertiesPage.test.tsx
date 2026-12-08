import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { PaginatedResponse, PropertyDetail } from '../../api/types'
import { getOwnerProperties } from '../../api/endpoints'
import { OwnerPropertiesPage } from './OwnerPropertiesPage'

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { role: 'OWNER', full_name: 'Olivia Owner', email: 'owner@example.test' } }),
}))

vi.mock('../../api/endpoints', () => ({
  getOwnerProperties: vi.fn(),
}))

const getOwnerPropertiesMock = vi.mocked(getOwnerProperties)

const property: PropertyDetail = {
  id: 'property-1',
  owner_id: 'owner-1',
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

function response(
  items: PropertyDetail[] = [property],
  page = 1,
  totalPages = 1,
): PaginatedResponse<PropertyDetail> {
  return {
    items,
    page,
    page_size: 12,
    total: totalPages > 1 ? 13 : items.length,
    total_pages: totalPages,
  }
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <OwnerPropertiesPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('OwnerPropertiesPage', () => {
  beforeEach(() => {
    getOwnerPropertiesMock.mockReset()
    getOwnerPropertiesMock.mockResolvedValue(response())
  })

  it('shows owner properties and links to the selected property', async () => {
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Maple House' })).toBeInTheDocument()
    expect(screen.getByText('Koregaon Park, Pune, Maharashtra')).toBeInTheDocument()
    expect(screen.getByText('Published')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View property' })).toHaveAttribute(
      'href',
      '/properties/property-1',
    )
  })

  it('shows an explicit empty state', async () => {
    getOwnerPropertiesMock.mockResolvedValue(response([]))
    renderPage()

    expect(await screen.findByRole('heading', { name: 'No properties yet' })).toBeInTheDocument()
  })

  it('shows an error and retries the failed request', async () => {
    const user = userEvent.setup()
    getOwnerPropertiesMock.mockRejectedValueOnce(new Error('Gateway unavailable'))
    getOwnerPropertiesMock.mockResolvedValue(response())
    renderPage()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'We could not load your properties. Please try again.',
    )
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('heading', { name: 'Maple House' })).toBeInTheDocument()
  })

  it('loads the next page when more properties exist', async () => {
    const user = userEvent.setup()
    getOwnerPropertiesMock.mockResolvedValue(response([property], 1, 2))
    renderPage()

    await user.click(await screen.findByRole('button', { name: 'Next' }))
    await waitFor(() => {
      expect(getOwnerPropertiesMock).toHaveBeenLastCalledWith(2, 12)
    })
  })
})
