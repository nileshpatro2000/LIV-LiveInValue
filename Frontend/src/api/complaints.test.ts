import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  createComplaint,
  getComplaints,
  retryComplaintClassification,
  transitionComplaint,
  uploadComplaintAttachment,
} from './complaints'

const httpMocks = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))

vi.mock('./httpClient', () => ({
  httpClient: { get: httpMocks.get, post: httpMocks.post },
}))

describe('complaint API', () => {
  beforeEach(() => {
    httpMocks.get.mockReset()
    httpMocks.post.mockReset()
  })

  it('uses the paginated complaint filters and returns the list response', async () => {
    const result = { items: [], page: 2, page_size: 10, total: 0, total_pages: 0 }
    httpMocks.get.mockResolvedValue({ data: result })

    await expect(getComplaints({ page: 2, pageSize: 10, status: 'OPEN', priority: 'HIGH' })).resolves.toEqual(result)
    expect(httpMocks.get).toHaveBeenCalledWith('/complaints?page=2&page_size=10&status=OPEN&priority=HIGH')
  })

  it('creates a complaint through the Gateway and unwraps the response', async () => {
    const payload = { booking_id: 'booking-1', title: 'Water leak', description: 'Leak under the sink.' }
    const complaint = { id: 'complaint-1', ...payload }
    httpMocks.post.mockResolvedValue({ data: { data: complaint } })

    await expect(createComplaint(payload)).resolves.toEqual(complaint)
    expect(httpMocks.post).toHaveBeenCalledWith('/complaints', payload)
  })

  it('sends lifecycle-specific note fields and retries classification through the Gateway', async () => {
    const complaint = { id: 'complaint-1', status: 'RESOLVED' }
    httpMocks.post
      .mockResolvedValueOnce({ data: { data: complaint } })
      .mockResolvedValueOnce({ data: { data: complaint } })
      .mockResolvedValueOnce({ data: { data: complaint } })
      .mockResolvedValueOnce({ data: { data: complaint } })

    await transitionComplaint('complaint-1', 'resolve', 'Replaced the faulty tap.')
    await transitionComplaint('complaint-1', 'confirm')
    await transitionComplaint('complaint-1', 'reopen', 'The leak has returned.')
    await retryComplaintClassification('complaint-1')

    expect(httpMocks.post).toHaveBeenNthCalledWith(1, '/complaints/complaint-1/resolve', {
      resolution_note: 'Replaced the faulty tap.',
    })
    expect(httpMocks.post).toHaveBeenNthCalledWith(2, '/complaints/complaint-1/confirm', {})
    expect(httpMocks.post).toHaveBeenNthCalledWith(3, '/complaints/complaint-1/reopen', {
      reason: 'The leak has returned.',
    })
    expect(httpMocks.post).toHaveBeenNthCalledWith(4, '/complaints/complaint-1/classification/retry', {})
  })

  it('uploads bytes to the signed Storage URL and finalizes verified metadata', async () => {
    const file = new File(['evidence'], 'leak.jpg', { type: 'image/jpeg' })
    const attachment = { id: 'attachment-1', file_name: file.name }
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200 })
    vi.stubGlobal('fetch', fetchMock)
    httpMocks.post
      .mockResolvedValueOnce({
        data: {
          data: {
            storage_path: 'pending/complaints/complaint-1/tenant-1/photo.jpg',
            upload_url: 'https://storage.example.test/signed-upload',
            expires_in_seconds: 300,
            max_file_size_bytes: 10_000,
            content_type: 'image/jpeg',
          },
        },
      })
      .mockResolvedValueOnce({ data: { data: attachment } })

    await expect(uploadComplaintAttachment('complaint-1', file)).resolves.toEqual(attachment)
    expect(fetchMock).toHaveBeenCalledWith('https://storage.example.test/signed-upload', {
      method: 'PUT',
      headers: { 'Content-Type': 'image/jpeg' },
      body: file,
    })
    expect(httpMocks.post).toHaveBeenNthCalledWith(2, '/complaints/complaint-1/attachments', {
      storage_path: 'pending/complaints/complaint-1/tenant-1/photo.jpg',
      file_name: 'leak.jpg',
      content_type: 'image/jpeg',
      file_size_bytes: file.size,
    })
    vi.unstubAllGlobals()
  })

  it('does not finalize an attachment when Storage rejects the upload', async () => {
    const file = new File(['evidence'], 'leak.jpg', { type: 'image/jpeg' })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 403 }))
    httpMocks.post.mockResolvedValueOnce({
      data: {
        data: {
          storage_path: 'pending/complaints/complaint-1/tenant-1/photo.jpg',
          upload_url: 'https://storage.example.test/signed-upload',
          expires_in_seconds: 300,
          max_file_size_bytes: 10_000,
          content_type: 'image/jpeg',
        },
      },
    })

    await expect(uploadComplaintAttachment('complaint-1', file)).rejects.toThrow('Storage upload failed (HTTP 403)')
    expect(httpMocks.post).toHaveBeenCalledTimes(1)
    vi.unstubAllGlobals()
  })
})
