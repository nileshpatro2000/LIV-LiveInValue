import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { MatchingResultsResponse } from '../../api/matching'
import { getMatchingResults } from '../../api/matching'
import { PropertyComparisonPage } from './PropertyComparisonPage'

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { role: 'TENANT', full_name: 'Tenant' } }),
}))

vi.mock('../../api/matching', () => ({
  getMatchingResults: vi.fn(),
}))

const getMatchingResultsMock = vi.mocked(getMatchingResults)

const results: MatchingResultsResponse = {
  run_id: 'run-1',
  configuration_version: 'v1',
  status: 'COMPLETED',
  results: [
    {
      rank: 1,
      property_id: 'property-1',
      property_name: 'Maple House',
      property_type: 'PG',
      room_id: 'room-1',
      room_number: '101',
      room_type: 'DOUBLE_SHARING',
      monthly_rent_paise: 8_500_000,
      available_beds: 2,
      available_from: '2026-12-01',
      amenities: [{ id: 'wifi', name: 'Wi-Fi' }],
      locality: 'Koregaon Park',
      city: 'Pune',
      average_rating: 4.5,
      review_count: 12,
      freshness: {
        overall: 'FRESH',
        details: 'FRESH',
        rent: 'FRESH',
        availability: 'FRESH',
        last_verified_at: '2026-11-20T00:00:00Z',
      },
      total_score: 91,
      component_scores: { budget: 100 },
      explanations: ['Within budget'],
    },
    {
      rank: 2,
      property_id: 'property-2',
      property_name: 'Garden Homes',
      property_type: 'FLAT',
      room_id: 'room-2',
      room_number: '202',
      room_type: 'PRIVATE',
      monthly_rent_paise: 12_500_000,
      available_beds: 1,
      available_from: null,
      amenities: [],
      locality: 'Banjara Hills',
      city: 'Hyderabad',
      average_rating: 0,
      review_count: 0,
      freshness: {
        overall: 'NEEDS_UPDATE',
        details: 'NEEDS_UPDATE',
        rent: 'FRESH',
        availability: 'FRESH',
        last_verified_at: null,
      },
      total_score: 74,
      component_scores: { budget: 60 },
      explanations: ['Above preferred budget'],
    },
  ],
}

describe('PropertyComparisonPage', () => {
  beforeEach(() => {
    getMatchingResultsMock.mockReset()
    getMatchingResultsMock.mockResolvedValue(results)
  })

  it('loads the selected matching results and compares their listing data', async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[
          '/tenant/matches/compare?runId=run-1&roomId=room-1&roomId=room-2',
        ]}>
          <Routes>
            <Route path="/tenant/matches/compare" element={<PropertyComparisonPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    expect(await screen.findByRole('heading', { name: 'Compare your shortlisted properties.' })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Maple House' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Garden Homes' })).toBeInTheDocument()
    expect(screen.getByText('Double Sharing · 101')).toBeInTheDocument()
    expect(screen.getByText('Private · 202')).toBeInTheDocument()
    expect(screen.getByText('₹85,000')).toBeInTheDocument()
    expect(screen.getByText('₹1,25,000')).toBeInTheDocument()
    expect(screen.getByText('Wi-Fi')).toBeInTheDocument()
    const roomRow = screen.getByRole('row', { name: /Best matching room/ })
    const rentRow = screen.getByRole('row', { name: /Monthly rent per bed/ })
    expect(within(roomRow).getByText('Double Sharing · 101')).toBeInTheDocument()
    expect(within(rentRow).getByText('₹85,000')).toBeInTheDocument()
    expect(within(rentRow).getByText('₹1,25,000')).toBeInTheDocument()
    expect(getMatchingResultsMock).toHaveBeenCalledWith('run-1')
  })
})
