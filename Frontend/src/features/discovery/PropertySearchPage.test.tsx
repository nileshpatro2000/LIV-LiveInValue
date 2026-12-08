import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { PaginatedResponse, PropertyDiscoveryResult } from '../../api/types'
import { searchProperties } from '../../api/endpoints'
import { PropertySearchPage } from './PropertySearchPage'

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: null }),
}))

vi.mock('../../api/endpoints', () => ({
  searchProperties: vi.fn(),
}))

const searchPropertiesMock = vi.mocked(searchProperties)

const result: PropertyDiscoveryResult = {
  property_id: 'property-1',
  property_name: 'Maple House',
  property_type: 'PG',
  gender_preference: 'ANY',
  locality: 'Koregaon Park',
  city: 'Pune',
  cover_image_url: null,
  min_rent_paise: 8_500_000,
  max_rent_paise: 12_000_000,
  available_room_count: 3,
  available_beds: 2,
  average_rating: 4.5,
  review_count: 12,
}

function response(items: PropertyDiscoveryResult[] = [result]): PaginatedResponse<PropertyDiscoveryResult> {
  return { items, page: 1, page_size: 12, total: items.length, total_pages: 1 }
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <PropertySearchPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('PropertySearchPage', () => {
  beforeEach(() => {
    searchPropertiesMock.mockReset()
    searchPropertiesMock.mockResolvedValue(response())
  })

  it('searches properties and shows rent ranges with links to their rooms', async () => {
    const user = userEvent.setup()
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Maple House' })).toBeInTheDocument()
    expect(screen.getByText(/₹85,000.*₹1,20,000/)).toBeInTheDocument()
    expect(screen.getByText('2 beds vacant')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View rooms' })).toHaveAttribute(
      'href',
      '/properties/property-1',
    )

    await user.type(screen.getByLabelText('City'), 'Pune')
    const localitySelect = screen.getByRole('combobox', { name: 'Areas / localities' })
    await user.type(localitySelect, 'Gowlidoddy')
    await user.keyboard('{Enter}')
    await user.type(localitySelect, 'Ameerpet')
    await user.keyboard('{Enter}')

    expect(screen.queryByLabelText('Maximum monthly rent')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Filters' }))
    await user.type(screen.getByLabelText('Maximum monthly rent'), '90000')
    await user.click(screen.getByLabelText('Room type'))
    await user.click(await screen.findByRole('option', { name: 'Double sharing' }))
    await user.click(screen.getByRole('button', { name: 'Apply filters' }))

    await waitFor(() => {
      expect(searchPropertiesMock).toHaveBeenLastCalledWith({
        city: 'Pune',
        localities: ['Gowlidoddy', 'Ameerpet'],
        max_rent_paise: 9_000_000,
        room_type: 'DOUBLE_SHARING',
        sort: 'freshness',
        page: 1,
        page_size: 12,
      })
    })
  })

  it('shows an explicit empty state when no properties match', async () => {
    searchPropertiesMock.mockResolvedValue(response([]))
    renderPage()

    expect(await screen.findByRole('heading', { name: 'No properties match those filters yet' })).toBeInTheDocument()
  })

  it('rejects overlong area names before sending a search', async () => {
    const user = userEvent.setup()
    renderPage()
    await screen.findByRole('heading', { name: 'Maple House' })
    const localitySelect = screen.getByRole('combobox', { name: 'Areas / localities' })
    await user.type(localitySelect, 'a'.repeat(121))
    await user.keyboard('{Enter}')
    await user.click(screen.getByRole('button', { name: 'Search' }))

    expect(await screen.findByText('Each area name must be 120 characters or fewer.')).toBeInTheDocument()
    expect(searchPropertiesMock).toHaveBeenCalledTimes(1)
  })

  it('shows an explicit retry action when the search request fails', async () => {
    const user = userEvent.setup()
    searchPropertiesMock.mockRejectedValue(new Error('Gateway unavailable'))
    renderPage()

    expect(await screen.findByRole('alert')).toHaveTextContent('We could not load properties. Please try again.')
    searchPropertiesMock.mockResolvedValue(response())
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('heading', { name: 'Maple House' })).toBeInTheDocument()
  })
})
