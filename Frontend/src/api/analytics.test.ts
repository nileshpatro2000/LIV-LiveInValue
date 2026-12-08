import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getAdminAnalyticsOverview, getOwnerAnalyticsOverview, getOwnerComplaintMetrics } from './analytics'

const httpMocks = vi.hoisted(() => ({ get: vi.fn() }))

vi.mock('./httpClient', () => ({
  httpClient: { get: httpMocks.get },
}))

describe('analytics API', () => {
  beforeEach(() => {
    httpMocks.get.mockReset()
  })

  it('sends date bounds to the owner overview endpoint and unwraps its envelope', async () => {
    const overview = { property_count: 2 }
    httpMocks.get.mockResolvedValue({ data: { data: overview } })

    await expect(getOwnerAnalyticsOverview({
      fromDate: '2026-01-01',
      toDate: '2026-01-30',
    })).resolves.toEqual(overview)
    expect(httpMocks.get).toHaveBeenCalledWith(
      '/owner/analytics/overview?from_date=2026-01-01&to_date=2026-01-30',
    )
  })

  it('requests owner complaint groups scoped to the selected property', async () => {
    const response = { items: [], page: 1, page_size: 50, total: 0, total_pages: 0 }
    httpMocks.get.mockResolvedValue({ data: response })

    await expect(getOwnerComplaintMetrics({ propertyId: 'property-1', page: 1, pageSize: 50 })).resolves.toEqual(response)
    expect(httpMocks.get).toHaveBeenCalledWith(
      '/owner/analytics/complaints?page=1&page_size=50&property_id=property-1',
    )
  })

  it('uses the administrator analytics route for platform overview', async () => {
    const overview = { snapshot: { user_count: 4 } }
    httpMocks.get.mockResolvedValue({ data: { data: overview } })

    await expect(getAdminAnalyticsOverview()).resolves.toEqual(overview)
    expect(httpMocks.get).toHaveBeenCalledWith('/admin/analytics/overview')
  })
})
