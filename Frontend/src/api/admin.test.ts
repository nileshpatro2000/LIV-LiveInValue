import { beforeEach, describe, expect, it, vi } from 'vitest'
import { transitionAdminComplaint, updateAdminPropertyStatus, updateAdminUserStatus } from './admin'

const httpMocks = vi.hoisted(() => ({ patch: vi.fn(), post: vi.fn() }))

vi.mock('./httpClient', () => ({
  httpClient: { patch: httpMocks.patch, post: httpMocks.post },
}))

describe('admin API', () => {
  beforeEach(() => {
    httpMocks.patch.mockReset()
    httpMocks.post.mockReset()
  })

  it('updates account status with the required reason', async () => {
    const user = { id: 'user/1', account_status: 'SUSPENDED' }
    httpMocks.patch.mockResolvedValue({ data: { data: user } })

    await expect(updateAdminUserStatus('user/1', 'SUSPENDED', 'Policy review')).resolves.toEqual(user)
    expect(httpMocks.patch).toHaveBeenCalledWith(
      '/admin/users/user%2F1/status',
      { account_status: 'SUSPENDED', reason: 'Policy review' },
    )
  })

  it('updates property status with its moderation reason', async () => {
    const property = { id: 'property-1', listing_status: 'INACTIVE' }
    httpMocks.patch.mockResolvedValue({ data: { data: property } })

    await expect(updateAdminPropertyStatus('property-1', 'INACTIVE', 'Listing review')).resolves.toEqual(property)
    expect(httpMocks.patch).toHaveBeenCalledWith(
      '/admin/properties/property-1/listing-status',
      { listing_status: 'INACTIVE', reason: 'Listing review' },
    )
  })

  it('includes audit and resolution reasons for complaint resolution', async () => {
    const complaint = { id: 'complaint-1', status: 'RESOLVED' }
    httpMocks.post.mockResolvedValue({ data: { data: complaint } })

    await expect(
      transitionAdminComplaint('complaint-1', 'resolve', 'Policy intervention', 'Issue addressed'),
    ).resolves.toEqual(complaint)
    expect(httpMocks.post).toHaveBeenCalledWith('/complaints/complaint-1/resolve', {
      audit_reason: 'Policy intervention',
      resolution_note: 'Issue addressed',
    })
  })
})
