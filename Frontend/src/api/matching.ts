import { httpClient } from './httpClient'
import type { ApiEnvelope, PropertyAmenity, RoomType } from './types'

const matchingRequestTimeout = 35_000

export interface TenantPreferencePayload {
  city: string
  minimum_budget_paise: number | null
  maximum_budget_paise: number | null
  strict_budget: boolean
  preferred_locations: string[]
  room_types: RoomType[]
  required_amenity_ids: string[]
  optional_amenity_ids: string[]
  available_from: string | null
}

export interface TenantPreferences extends TenantPreferencePayload {
  id: string
  created_at: string
  updated_at: string
}

export interface MatchingRunRequest {
  filters_override: null
  limit: number
}

export interface CandidateFreshness {
  overall: string
  details: string | null
  rent: string | null
  availability: string | null
  last_verified_at: string | null
}

export interface MatchingAmenity {
  id: string
  name: string | null
}

export interface MatchingResult {
  rank: number
  property_id: string
  property_name: string
  property_type: string
  room_id: string
  room_number: string
  room_type: RoomType
  monthly_rent_paise: number
  available_beds: number
  available_from: string | null
  amenities: MatchingAmenity[]
  locality: string
  city: string
  average_rating: number
  review_count: number
  freshness: CandidateFreshness
  total_score: number
  component_scores: Record<string, number>
  explanations: string[]
}

export interface MatchingRunResponse {
  run_id: string
  configuration_version: string
  status: string
  created_at: string
  completed_at: string | null
  results: MatchingResult[]
}

export interface MatchingResultsResponse {
  run_id: string
  configuration_version: string
  status: string
  results: MatchingResult[]
}

interface AmenityListResponse {
  items: PropertyAmenity[]
  total: number
  request_id?: string
}

export async function getTenantPreferences(): Promise<TenantPreferences> {
  const response = await httpClient.get<ApiEnvelope<TenantPreferences>>('/preferences/me')
  return response.data.data
}

export async function saveTenantPreferences(
  payload: TenantPreferencePayload,
): Promise<TenantPreferences> {
  const response = await httpClient.put<ApiEnvelope<TenantPreferences>>('/preferences/me', payload)
  return response.data.data
}

export async function getMatchingAmenities(): Promise<PropertyAmenity[]> {
  const response = await httpClient.get<AmenityListResponse>('/amenities')
  return response.data.items
}

export async function createMatchingRun(payload: MatchingRunRequest): Promise<MatchingRunResponse> {
  const response = await httpClient.post<ApiEnvelope<MatchingRunResponse>>(
    '/matching/runs',
    payload,
    { timeout: matchingRequestTimeout },
  )
  return response.data.data
}

export async function getMatchingResults(runId: string): Promise<MatchingResultsResponse> {
  const response = await httpClient.get<ApiEnvelope<MatchingResultsResponse>>(
    `/matching/runs/${encodeURIComponent(runId)}/results`,
  )
  return response.data.data
}
