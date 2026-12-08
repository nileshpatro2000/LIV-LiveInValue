import { httpClient } from './httpClient'
import type {
  AccountStatus,
  AdminPropertyFilters,
  AdminUserFilters,
  ApiEnvelope,
  ComplaintDetail,
  ComplaintPriority,
  ComplaintStatus,
  ComplaintSummary,
  ListingStatus,
  PaginatedResponse,
  PropertyDetail,
  PublicUser,
} from './types'

function paginationParams(page = 1, pageSize = 20): URLSearchParams {
  return new URLSearchParams({ page: String(page), page_size: String(pageSize) })
}

export async function getAdminUsers({
  page = 1,
  pageSize = 20,
  role,
  accountStatus,
  query,
}: AdminUserFilters = {}): Promise<PaginatedResponse<PublicUser>> {
  const params = paginationParams(page, pageSize)
  if (role) params.set('role', role)
  if (accountStatus) params.set('account_status', accountStatus)
  if (query?.trim()) params.set('q', query.trim())
  const response = await httpClient.get<PaginatedResponse<PublicUser>>(`/admin/users?${params.toString()}`)
  return response.data
}

export async function updateAdminUserStatus(
  userId: string,
  accountStatus: AccountStatus,
  reason: string,
): Promise<PublicUser> {
  const response = await httpClient.patch<ApiEnvelope<PublicUser>>(
    `/admin/users/${encodeURIComponent(userId)}/status`,
    { account_status: accountStatus, reason },
  )
  return response.data.data
}

export async function getAdminProperties({
  page = 1,
  pageSize = 20,
  city,
  ownerId,
  listingStatus,
}: AdminPropertyFilters = {}): Promise<PaginatedResponse<PropertyDetail>> {
  const params = paginationParams(page, pageSize)
  if (city?.trim()) params.set('city', city.trim())
  if (ownerId?.trim()) params.set('owner_id', ownerId.trim())
  if (listingStatus) params.set('listing_status', listingStatus)
  const response = await httpClient.get<PaginatedResponse<PropertyDetail>>(`/admin/properties?${params.toString()}`)
  return response.data
}

export async function updateAdminPropertyStatus(
  propertyId: string,
  listingStatus: ListingStatus,
  reason: string,
): Promise<PropertyDetail> {
  const response = await httpClient.patch<ApiEnvelope<PropertyDetail>>(
    `/admin/properties/${encodeURIComponent(propertyId)}/listing-status`,
    { listing_status: listingStatus, reason },
  )
  return response.data.data
}

export interface AdminComplaintFilters {
  page?: number
  pageSize?: number
  status?: ComplaintStatus
  priority?: ComplaintPriority
}

export async function getAdminComplaints({
  page = 1,
  pageSize = 20,
  status,
  priority,
}: AdminComplaintFilters = {}): Promise<PaginatedResponse<ComplaintSummary>> {
  const params = paginationParams(page, pageSize)
  if (status) params.set('status', status)
  if (priority) params.set('priority', priority)
  const response = await httpClient.get<PaginatedResponse<ComplaintSummary>>(`/admin/complaints?${params.toString()}`)
  return response.data
}

export async function getAdminComplaint(complaintId: string): Promise<ComplaintDetail> {
  const response = await httpClient.get<ApiEnvelope<ComplaintDetail>>(
    `/admin/complaints/${encodeURIComponent(complaintId)}`,
  )
  return response.data.data
}

export type AdminComplaintAction = 'acknowledge' | 'start' | 'resolve' | 'confirm' | 'reopen'

export async function transitionAdminComplaint(
  complaintId: string,
  action: AdminComplaintAction,
  auditReason: string,
  note?: string,
): Promise<ComplaintDetail> {
  let payload: Record<string, string> = { audit_reason: auditReason }
  if (action === 'resolve') payload = { resolution_note: note ?? '', audit_reason: auditReason }
  else if (action === 'confirm') {
    if (note) payload.feedback_note = note
  } else if (action === 'reopen') payload.reason = note ?? ''

  const response = await httpClient.post<ApiEnvelope<ComplaintDetail>>(
    `/complaints/${encodeURIComponent(complaintId)}/${action}`,
    payload,
  )
  return response.data.data
}

export async function retryAdminComplaintClassification(complaintId: string): Promise<ComplaintDetail> {
  const response = await httpClient.post<ApiEnvelope<ComplaintDetail>>(
    `/complaints/${encodeURIComponent(complaintId)}/classification/retry`,
    {},
  )
  return response.data.data
}
