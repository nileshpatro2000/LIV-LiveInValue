import { httpClient } from './httpClient'
import type {
  AdminAnalyticsOverview,
  AdminAnalyticsProperty,
  AdminBookingCohort,
  AdminComplaintGroup,
  ApiEnvelope,
  OwnerAnalyticsOverview,
  OwnerComplaintMetric,
  OwnerPropertyHealth,
  PaginatedResponse,
} from './types'

export interface AnalyticsPeriodFilters {
  fromDate?: string
  toDate?: string
}

function periodParams({ fromDate, toDate }: AnalyticsPeriodFilters): URLSearchParams {
  const params = new URLSearchParams()
  if (fromDate && toDate) {
    params.set('from_date', fromDate)
    params.set('to_date', toDate)
  }
  return params
}

function withQuery(path: string, params: URLSearchParams): string {
  return params.size ? `${path}?${params.toString()}` : path
}

export async function getOwnerAnalyticsOverview(
  filters: AnalyticsPeriodFilters = {},
): Promise<OwnerAnalyticsOverview> {
  const response = await httpClient.get<ApiEnvelope<OwnerAnalyticsOverview>>(
    withQuery('/owner/analytics/overview', periodParams(filters)),
  )
  return response.data.data
}

export async function getOwnerPropertyHealth(
  propertyId: string,
  filters: AnalyticsPeriodFilters = {},
): Promise<OwnerPropertyHealth> {
  const response = await httpClient.get<ApiEnvelope<OwnerPropertyHealth>>(
    withQuery(`/owner/analytics/properties/${encodeURIComponent(propertyId)}/health`, periodParams(filters)),
  )
  return response.data.data
}

export async function getOwnerComplaintMetrics(
  options: AnalyticsPeriodFilters & {
    propertyId?: string
    status?: string
    category?: string
    page?: number
    pageSize?: number
  } = {},
): Promise<PaginatedResponse<OwnerComplaintMetric>> {
  const params = periodParams(options)
  params.set('page', String(options.page ?? 1))
  params.set('page_size', String(options.pageSize ?? 20))
  if (options.propertyId) params.set('property_id', options.propertyId)
  if (options.status) params.set('status', options.status)
  if (options.category) params.set('category', options.category)
  const response = await httpClient.get<PaginatedResponse<OwnerComplaintMetric>>(
    `/owner/analytics/complaints?${params.toString()}`,
  )
  return response.data
}

export async function getAdminAnalyticsOverview(
  filters: AnalyticsPeriodFilters = {},
): Promise<AdminAnalyticsOverview> {
  const response = await httpClient.get<ApiEnvelope<AdminAnalyticsOverview>>(
    withQuery('/admin/analytics/overview', periodParams(filters)),
  )
  return response.data.data
}

export async function getAdminAnalyticsProperties(options: {
  city?: string
  ownerId?: string
  page?: number
  pageSize?: number
} = {}): Promise<PaginatedResponse<AdminAnalyticsProperty>> {
  const params = new URLSearchParams({
    page: String(options.page ?? 1),
    page_size: String(options.pageSize ?? 20),
  })
  if (options.city?.trim()) params.set('city', options.city.trim())
  if (options.ownerId?.trim()) params.set('owner_id', options.ownerId.trim())
  const response = await httpClient.get<PaginatedResponse<AdminAnalyticsProperty>>(
    `/admin/analytics/properties?${params.toString()}`,
  )
  return response.data
}

export async function getAdminComplaintAnalytics(
  groupBy: 'category' | 'priority' | 'status',
  filters: AnalyticsPeriodFilters & { page?: number; pageSize?: number } = {},
): Promise<PaginatedResponse<AdminComplaintGroup>> {
  const params = periodParams(filters)
  params.set('group_by', groupBy)
  params.set('page', String(filters.page ?? 1))
  params.set('page_size', String(filters.pageSize ?? 20))
  const response = await httpClient.get<PaginatedResponse<AdminComplaintGroup>>(
    `/admin/analytics/complaints?${params.toString()}`,
  )
  return response.data
}

export async function getAdminBookingCohorts(
  filters: AnalyticsPeriodFilters & { page?: number; pageSize?: number } = {},
): Promise<PaginatedResponse<AdminBookingCohort>> {
  const params = periodParams(filters)
  params.set('page', String(filters.page ?? 1))
  params.set('page_size', String(filters.pageSize ?? 20))
  const response = await httpClient.get<PaginatedResponse<AdminBookingCohort>>(
    `/admin/analytics/bookings?${params.toString()}`,
  )
  return response.data
}
