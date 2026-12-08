import { httpClient } from './httpClient'
import type {
  ApiEnvelope,
  ComplaintAttachment,
  ComplaintAttachmentUploadUrl,
  ComplaintCategory,
  ComplaintCreateRequest,
  ComplaintDetail,
  ComplaintPriority,
  ComplaintStatus,
  ComplaintSummary,
  PaginatedResponse,
} from './types'

export interface ComplaintListOptions {
  page?: number
  pageSize?: number
  status?: ComplaintStatus
  priority?: ComplaintPriority
  category?: ComplaintCategory
}

function complaintParams({
  page = 1,
  pageSize = 20,
  status,
  priority,
  category,
}: ComplaintListOptions): URLSearchParams {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
  if (status) params.set('status', status)
  if (priority) params.set('priority', priority)
  if (category) params.set('category', category)
  return params
}

export async function getComplaints(options: ComplaintListOptions = {}): Promise<PaginatedResponse<ComplaintSummary>> {
  const params = complaintParams(options)
  const response = await httpClient.get<PaginatedResponse<ComplaintSummary>>(`/complaints?${params.toString()}`)
  return response.data
}

export async function getComplaint(complaintId: string): Promise<ComplaintDetail> {
  const response = await httpClient.get<ApiEnvelope<ComplaintDetail>>(
    `/complaints/${encodeURIComponent(complaintId)}`,
  )
  return response.data.data
}

export async function createComplaint(payload: ComplaintCreateRequest): Promise<ComplaintDetail> {
  const response = await httpClient.post<ApiEnvelope<ComplaintDetail>>('/complaints', payload)
  return response.data.data
}

export async function transitionComplaint(
  complaintId: string,
  action: 'acknowledge' | 'start' | 'resolve' | 'confirm' | 'reopen',
  note?: string,
): Promise<ComplaintDetail> {
  let payload: Record<string, string> = {}
  if (action === 'resolve') payload = { resolution_note: note ?? '' }
  else if (action === 'confirm') payload = note ? { feedback_note: note } : {}
  else if (action === 'reopen') payload = { reason: note ?? '' }
  else if (note) payload = { note }

  const response = await httpClient.post<ApiEnvelope<ComplaintDetail>>(
    `/complaints/${encodeURIComponent(complaintId)}/${action}`,
    payload,
  )
  return response.data.data
}

export async function retryComplaintClassification(complaintId: string): Promise<ComplaintDetail> {
  const response = await httpClient.post<ApiEnvelope<ComplaintDetail>>(
    `/complaints/${encodeURIComponent(complaintId)}/classification/retry`,
    {},
  )
  return response.data.data
}

export async function uploadComplaintAttachment(complaintId: string, file: File): Promise<ComplaintAttachment> {
  const allowedTypes = new Set(['image/jpeg', 'image/png', 'image/webp', 'application/pdf'])
  if (!allowedTypes.has(file.type)) {
    throw new Error('Choose a JPG, PNG, WEBP, or PDF attachment.')
  }
  if (!file.size) {
    throw new Error('The selected attachment is empty.')
  }

  const uploadResponse = await httpClient.post<ApiEnvelope<ComplaintAttachmentUploadUrl>>(
    `/complaints/${encodeURIComponent(complaintId)}/attachments/upload-url`,
    { file_name: file.name, content_type: file.type, file_size_bytes: file.size },
  )
  const upload = uploadResponse.data.data
  if (file.size > upload.max_file_size_bytes) {
    throw new Error(`The attachment exceeds the ${Math.floor(upload.max_file_size_bytes / 1024 / 1024)} MB limit.`)
  }

  const storageResponse = await fetch(upload.upload_url, {
    method: 'PUT',
    headers: { 'Content-Type': upload.content_type },
    body: file,
  })
  if (!storageResponse.ok) {
    throw new Error(`Storage upload failed (HTTP ${storageResponse.status}). Please try again.`)
  }

  const finalizeResponse = await httpClient.post<ApiEnvelope<ComplaintAttachment>>(
    `/complaints/${encodeURIComponent(complaintId)}/attachments`,
    {
      storage_path: upload.storage_path,
      file_name: file.name,
      content_type: file.type,
      file_size_bytes: file.size,
    },
  )
  return finalizeResponse.data.data
}
