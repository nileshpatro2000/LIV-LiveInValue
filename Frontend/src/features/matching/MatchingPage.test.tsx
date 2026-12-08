import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { MatchingResult, MatchingRunResponse } from '../../api/matching'
import {
  createMatchingRun,
  getMatchingAmenities,
  getMatchingResults,
  getTenantPreferences,
  saveTenantPreferences,
} from '../../api/matching'
import { MatchingPage } from './MatchingPage'

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { role: 'TENANT', full_name: 'Tenant' } }),
}))

vi.mock('../../api/matching', () => ({
  createMatchingRun: vi.fn(),
  getMatchingAmenities: vi.fn(),
  getMatchingResults: vi.fn(),
  getTenantPreferences: vi.fn(),
  saveTenantPreferences: vi.fn(),
}))

const api = {
  createMatchingRun: vi.mocked(createMatchingRun),
  getMatchingAmenities: vi.mocked(getMatchingAmenities),
  getMatchingResults: vi.mocked(getMatchingResults),
  getTenantPreferences: vi.mocked(getTenantPreferences),
  saveTenantPreferences: vi.mocked(saveTenantPreferences),
}

function result(
  roomId: string,
  propertyId: string,
  propertyName: string,
  rank: number,
): MatchingResult {
  return {
    rank,
    property_id: propertyId,
    property_name: propertyName,
    property_type: 'PG',
    room_id: roomId,
    room_number: `10${rank}`,
    room_type: 'DOUBLE_SHARING',
    monthly_rent_paise: 8_500_000,
    available_beds: 1,
    available_from: '2026-12-01',
    amenities: [{ id: 'amenity-1', name: 'Wi-Fi' }],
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
    total_score: 89.5 - rank,
    component_scores: {
      budget: 100,
      location: 80,
      room_type: 100,
    },
    explanations: [
      'Per-bed rent is within the preferred budget range.',
      'Koregaon Park matches a preferred location.',
      'DOUBLE_SHARING matches a preferred room type.',
    ],
  }
}

function LocationProbe() {
  const location = useLocation()
  return <output data-testid="location">{location.pathname}{location.search}</output>
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/tenant/matches']}>
        <MatchingPage />
        <LocationProbe />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('MatchingPage', () => {
  beforeEach(() => {
    Object.values(api).forEach((mock) => mock.mockReset())
    api.getTenantPreferences.mockResolvedValue({
      id: 'preference-1',
      city: 'Pune',
      minimum_budget_paise: 7_000_000,
      maximum_budget_paise: 10_000_000,
      strict_budget: false,
      preferred_locations: ['Koregaon Park'],
      room_types: ['DOUBLE_SHARING'],
      required_amenity_ids: [],
      optional_amenity_ids: [],
      available_from: null,
      created_at: '2026-11-01T00:00:00Z',
      updated_at: '2026-11-01T00:00:00Z',
    })
    api.getMatchingAmenities.mockResolvedValue([])
    api.getMatchingResults.mockResolvedValue({
      run_id: 'run-1',
      configuration_version: 'v1',
      status: 'COMPLETED',
      results: [result('room-1', 'property-1', 'Maple House', 1), result('room-2', 'property-2', 'Garden Homes', 2)],
    })
    api.saveTenantPreferences.mockImplementation(async (payload) => ({
      ...payload,
      id: 'preference-1',
      created_at: '2026-11-01T00:00:00Z',
      updated_at: '2026-11-01T00:00:00Z',
    }))
    const matches: MatchingRunResponse = {
      run_id: 'run-1',
      configuration_version: 'v1',
      status: 'COMPLETED',
      created_at: '2026-11-23T00:00:00Z',
      completed_at: '2026-11-23T00:00:01Z',
      results: [
        result('room-1', 'property-1', 'Maple House', 1),
        result('room-2', 'property-2', 'Garden Homes', 2),
      ],
    }
    api.createMatchingRun.mockResolvedValue(matches)
  })

  it('saves entered preferences, runs matching, and displays backend score explanations', async () => {
    const user = userEvent.setup()
    renderPage()

    await screen.findByDisplayValue('Pune')
    expect(screen.getByRole('textbox', { name: 'Areas to include' })).toHaveValue('Koregaon Park')
    expect(screen.getByText('Room types to include')).toBeInTheDocument()
    await user.clear(screen.getByRole('textbox', { name: /City/ }))
    await user.type(screen.getByRole('textbox', { name: /City/ }), 'Hyderabad')
    await user.click(screen.getByRole('button', { name: 'Save preferences & find matches' }))

    expect(await screen.findByRole('heading', { name: 'Rooms ranked for you' })).toBeInTheDocument()
    expect(api.saveTenantPreferences.mock.calls[0][0]).toEqual(expect.objectContaining({ city: 'Hyderabad' }))
    expect(api.createMatchingRun.mock.calls[0][0]).toEqual({ filters_override: null, limit: 20 })
    expect(screen.getByText('88.50%')).toBeInTheDocument()
    expect(screen.getAllByText('Per-bed rent is within the preferred budget range.')).toHaveLength(2)
    expect(screen.getAllByText('Koregaon Park matches a preferred location.')).toHaveLength(2)
  })

  it('treats previously preferred amenities as selected result filters', async () => {
    const wifiId = 'amenity-wifi'
    api.getTenantPreferences.mockResolvedValue({
      id: 'preference-1',
      city: 'Pune',
      minimum_budget_paise: null,
      maximum_budget_paise: null,
      strict_budget: false,
      preferred_locations: [],
      room_types: [],
      required_amenity_ids: [],
      optional_amenity_ids: [wifiId],
      available_from: null,
      created_at: '2026-11-01T00:00:00Z',
      updated_at: '2026-11-01T00:00:00Z',
    })
    api.getMatchingAmenities.mockResolvedValue([
      { id: wifiId, name: 'Wi-Fi', category: 'Connectivity', description: null },
    ])

    const user = userEvent.setup()
    renderPage()

    await screen.findByDisplayValue('Pune')
    expect(screen.getByRole('checkbox', { name: 'Include Wi-Fi' })).toBeChecked()
    await user.click(screen.getByRole('button', { name: 'Save preferences & find matches' }))

    await waitFor(() => {
      expect(api.saveTenantPreferences.mock.calls[0][0]).toEqual(
        expect.objectContaining({
          required_amenity_ids: [wifiId],
          optional_amenity_ids: [],
        }),
      )
    })
  })

  it('routes selected distinct properties to the comparison page', async () => {
    const user = userEvent.setup()
    renderPage()
    await screen.findByDisplayValue('Pune')
    await user.click(screen.getByRole('button', { name: 'Save preferences & find matches' }))
    await screen.findByRole('heading', { name: 'Maple House' })
    const checkboxes = screen.getAllByRole('checkbox', { name: 'Compare this property' })
    await user.click(checkboxes[0])
    await user.click(checkboxes[1])
    await user.click(screen.getByRole('button', { name: 'Compare selected (2/3)' }))

    await waitFor(() => {
      expect(screen.getByTestId('location')).toHaveTextContent(
        '/tenant/matches/compare?runId=run-1&roomId=room-1&roomId=room-2',
      )
    })
  })

  it('rejects invalid budgets before saving or running matching', async () => {
    const user = userEvent.setup()
    renderPage()
    await screen.findByDisplayValue('Pune')
    await user.clear(screen.getByRole('spinbutton', { name: 'Minimum monthly rent' }))
    await user.type(screen.getByRole('spinbutton', { name: 'Minimum monthly rent' }), '100000')
    await user.clear(screen.getByRole('spinbutton', { name: 'Maximum monthly rent' }))
    await user.type(screen.getByRole('spinbutton', { name: 'Maximum monthly rent' }), '50000')
    await user.click(screen.getByRole('button', { name: 'Save preferences & find matches' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Maximum monthly rent must be at least the minimum.',
    )
    expect(api.saveTenantPreferences).not.toHaveBeenCalled()
    expect(api.createMatchingRun).not.toHaveBeenCalled()
  })
})
