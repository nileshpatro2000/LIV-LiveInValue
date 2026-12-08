import { ExpandMoreRounded, HomeRounded, UploadFileRounded } from '@mui/icons-material'
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Button,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  MenuItem,
  TextField,
} from '@mui/material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link as RouterLink, Navigate } from 'react-router-dom'
import {
  createComplaint,
  getComplaint,
  getComplaints,
  retryComplaintClassification,
  transitionComplaint,
  uploadComplaintAttachment,
} from '../../api/complaints'
import { getApiErrorMessage } from '../../api/errorMapper'
import type {
  ComplaintDetail,
  ComplaintPriority,
  ComplaintStatus,
  ComplaintSummary,
} from '../../api/types'
import { getTenantBookings } from '../../api/bookings'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import './complaints.css'

type WorkspaceRole = 'TENANT' | 'OWNER'
type LifecycleAction = 'acknowledge' | 'start' | 'resolve' | 'confirm' | 'reopen'

const complaintListKey = (role: WorkspaceRole) => ['complaints', role] as const
const complaintDetailKey = (complaintId: string) => ['complaint', complaintId] as const

const statusLabels: Record<ComplaintStatus, string> = {
  OPEN: 'Open',
  ACKNOWLEDGED: 'Acknowledged',
  IN_PROGRESS: 'In progress',
  RESOLVED: 'Resolved',
  USER_CONFIRMED: 'Tenant confirmed',
}

const statusColors: Record<ComplaintStatus, 'default' | 'info' | 'warning' | 'success'> = {
  OPEN: 'warning',
  ACKNOWLEDGED: 'info',
  IN_PROGRESS: 'info',
  RESOLVED: 'success',
  USER_CONFIRMED: 'success',
}

const priorities: ComplaintPriority[] = ['LOW', 'MEDIUM', 'HIGH', 'URGENT']
const statuses = Object.keys(statusLabels) as ComplaintStatus[]

function formatLabel(value: string | null | undefined): string {
  if (!value) return 'Not classified'
  return value.toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}

interface ComplaintsPageProps {
  role: WorkspaceRole
}

export function ComplaintsPage({ role }: ComplaintsPageProps) {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [status, setStatus] = useState<ComplaintStatus | 'ALL'>('ALL')
  const [priority, setPriority] = useState<ComplaintPriority | 'ALL'>('ALL')
  const [listPage, setListPage] = useState(1)
  const [bookingId, setBookingId] = useState('')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [successMessage, setSuccessMessage] = useState<string | null>(null)
  const [actionPrompt, setActionPrompt] = useState<{ complaintId: string; action: LifecycleAction } | null>(null)
  const [actionNote, setActionNote] = useState('')
  const [pageError, setPageError] = useState<string | null>(null)

  const listQuery = useQuery({
    queryKey: [...complaintListKey(role), status, priority, listPage],
    queryFn: () => getComplaints({
      page: listPage,
      pageSize: 20,
      status: status === 'ALL' ? undefined : status,
      priority: priority === 'ALL' ? undefined : priority,
    }),
    retry: false,
    refetchOnMount: 'always',
  })

  const activeBookingsQuery = useQuery({
    queryKey: ['tenant-bookings', 'ACTIVE', 'complaints'],
    queryFn: () => getTenantBookings({ page: 1, pageSize: 100, status: 'ACTIVE' }),
    enabled: role === 'TENANT',
    retry: false,
  })

  const createMutation = useMutation({
    mutationFn: () => createComplaint({ booking_id: bookingId, title: title.trim(), description: description.trim() }),
    onSuccess: async () => {
      setTitle('')
      setDescription('')
      setBookingId('')
      setPageError(null)
      setSuccessMessage('Your complaint was submitted. You can follow updates and attach evidence below.')
      await queryClient.invalidateQueries({ queryKey: complaintListKey(role) })
    },
    onError: (error: unknown) => setPageError(getApiErrorMessage(error, 'We could not submit your complaint. Please try again.')),
  })

  const transitionMutation = useMutation({
    mutationFn: ({ complaintId, action, note }: { complaintId: string; action: LifecycleAction; note?: string }) =>
      transitionComplaint(complaintId, action, note),
    onSuccess: async (complaint) => {
      setActionPrompt(null)
      setActionNote('')
      setPageError(null)
      setSuccessMessage(`Complaint status updated to ${statusLabels[complaint.status]}.`)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: complaintListKey(role) }),
        queryClient.invalidateQueries({ queryKey: complaintDetailKey(complaint.id) }),
      ])
    },
    onError: (error: unknown) => setPageError(getApiErrorMessage(error, 'The complaint status could not be updated. Please retry.')),
  })

  const retryMutation = useMutation({
    mutationFn: retryComplaintClassification,
    onSuccess: async (complaint) => {
      setPageError(null)
      setSuccessMessage('Classification retry completed.')
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: complaintListKey(role) }),
        queryClient.invalidateQueries({ queryKey: complaintDetailKey(complaint.id) }),
      ])
    },
    onError: (error: unknown) => setPageError(getApiErrorMessage(error, 'Classification could not be retried. Please try again.')),
  })

  if (!user) return <Navigate to="/login" replace />
  if (user.role !== role) return <Navigate to={getRoleHomePath(user.role)} replace />

  const submitComplaint = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setPageError(null)
    setSuccessMessage(null)
    createMutation.mutate()
  }

  const runAction = (complaintId: string, action: LifecycleAction, note?: string) => {
    setPageError(null)
    setSuccessMessage(null)
    transitionMutation.mutate({ complaintId, action, note })
  }

  const submitPromptedAction = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!actionPrompt || !actionNote.trim()) return
    runAction(actionPrompt.complaintId, actionPrompt.action, actionNote.trim())
  }

  const items = listQuery.data?.items ?? []
  const activeBookings = activeBookingsQuery.data?.items ?? []

  return (
    <main className="complaints-shell">
      <header className="complaints-header">
        <RouterLink className="complaints-brand" to={getRoleHomePath(role)}>
          <span className="complaints-brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button component={RouterLink} to={getRoleHomePath(role)} variant="text">Workspace</Button>
        <div className="complaints-intro">
          <span className="complaints-kicker">{role === 'TENANT' ? 'TENANT SUPPORT' : 'RESIDENT SUPPORT'}</span>
          <h1>{role === 'TENANT' ? 'Your support requests' : 'Resident concerns'}</h1>
          <p>
            {role === 'TENANT'
              ? 'Raise an issue during your active stay, follow its progress, and confirm whether the resolution worked.'
              : 'Review concerns for your properties, record each response, and keep residents informed.'}
          </p>
        </div>
      </header>

      {pageError && <Alert className="complaints-alert" onClose={() => setPageError(null)} severity="error">{pageError}</Alert>}
      {successMessage && <Alert className="complaints-alert" onClose={() => setSuccessMessage(null)} severity="success">{successMessage}</Alert>}

      {role === 'TENANT' && (
        <section className="complaint-create-panel" aria-labelledby="create-complaint-title">
          <div>
            <span className="complaints-kicker">NEED HELP WITH YOUR STAY?</span>
            <h2 id="create-complaint-title">Submit a complaint</h2>
            <p>Complaints can be opened for active stays. You can attach evidence after submission.</p>
          </div>
          {activeBookingsQuery.isError && (
            <Alert
              action={<Button color="inherit" onClick={() => void activeBookingsQuery.refetch()}>Retry</Button>}
              severity="error"
            >
              {getApiErrorMessage(activeBookingsQuery.error, 'We could not check your active stays. Please refresh and try again.')}
            </Alert>
          )}
          {activeBookingsQuery.isPending ? (
            <div className="complaints-loading" role="status"><CircularProgress size={22} /> Checking active stays…</div>
          ) : activeBookings.length === 0 ? (
            <Alert severity="info">You need an active stay to submit a complaint. Active stays will appear here.</Alert>
          ) : (
            <form className="complaint-create-form" onSubmit={submitComplaint}>
              <TextField
                label="Active stay"
                onChange={(event) => setBookingId(event.target.value)}
                required
                select
                value={bookingId}
              >
                {activeBookings.map((booking) => (
                  <MenuItem key={booking.id} value={booking.id}>
                    Move-in {booking.move_in_date} · booking {booking.id.slice(0, 8)}
                  </MenuItem>
                ))}
              </TextField>
              <TextField
                slotProps={{ htmlInput: { maxLength: 160 } }}
                label="Issue title"
                onChange={(event) => setTitle(event.target.value)}
                required
                value={title}
              />
              <TextField
                helperText={`${description.length}/10000`}
                slotProps={{ htmlInput: { maxLength: 10000 } }}
                label="Describe what happened"
                minRows={4}
                multiline
                onChange={(event) => setDescription(event.target.value)}
                required
                value={description}
              />
              <Button disabled={createMutation.isPending || !bookingId} type="submit" variant="contained">
                {createMutation.isPending ? <CircularProgress color="inherit" size={20} /> : 'Submit complaint'}
              </Button>
            </form>
          )}
        </section>
      )}

      <section className="complaint-list-section" aria-labelledby="complaint-list-title">
        <div className="complaint-list-heading">
          <div>
            <span className="complaints-kicker">{role === 'TENANT' ? 'YOUR HISTORY' : 'OWNER INBOX'}</span>
            <h2 id="complaint-list-title">{role === 'TENANT' ? 'Complaint history' : 'All resident complaints'}</h2>
          </div>
          <div className="complaint-filters">
            <TextField
              label="Status"
              onChange={(event) => {
                setStatus(event.target.value as ComplaintStatus | 'ALL')
                setListPage(1)
              }}
              select
              size="small"
              value={status}
            >
              <MenuItem value="ALL">All statuses</MenuItem>
              {statuses.map((value) => <MenuItem key={value} value={value}>{statusLabels[value]}</MenuItem>)}
            </TextField>
            <TextField
              label="Priority"
              onChange={(event) => {
                setPriority(event.target.value as ComplaintPriority | 'ALL')
                setListPage(1)
              }}
              select
              size="small"
              value={priority}
            >
              <MenuItem value="ALL">All priorities</MenuItem>
              {priorities.map((value) => <MenuItem key={value} value={value}>{formatLabel(value)}</MenuItem>)}
            </TextField>
          </div>
        </div>

        {listQuery.isError && (
          <Alert
            action={<Button color="inherit" onClick={() => void listQuery.refetch()}>Retry</Button>}
            role="alert"
            severity="error"
          >
            {getApiErrorMessage(listQuery.error, 'We could not load complaints. Please try again.')}
          </Alert>
        )}
        {listQuery.isPending && <div className="complaints-loading" role="status"><CircularProgress size={24} /> Loading complaints…</div>}
        {!listQuery.isPending && !listQuery.isError && items.length === 0 && (
          <section className="complaints-empty">
            <h3>No complaints to show</h3>
            <p>{role === 'TENANT' ? 'Submitted concerns and their progress will appear here.' : 'No resident concerns match these filters.'}</p>
          </section>
        )}
        {!listQuery.isPending && !listQuery.isError && items.length > 0 && (
          <>
            <div className="complaint-list" aria-label="Complaints">
              {items.map((complaint) => (
                <ComplaintCard
                  complaint={complaint}
                  key={complaint.id}
                  onAction={runAction}
                  onPrompt={(complaintId, action) => {
                    setActionNote('')
                    setActionPrompt({ complaintId, action })
                  }}
                  onRetryClassification={(complaintId) => retryMutation.mutate(complaintId)}
                  retryPending={retryMutation.isPending}
                  role={role}
                />
              ))}
            </div>
            {listQuery.data && listQuery.data.total_pages > 1 && (
              <nav aria-label="Complaint pages" className="complaint-pagination">
                <Button
                  disabled={listPage <= 1}
                  onClick={() => setListPage((page) => page - 1)}
                  variant="outlined"
                >
                  Previous
                </Button>
                <span>Page {listPage} of {listQuery.data.total_pages} · {listQuery.data.total} complaints</span>
                <Button
                  disabled={listPage >= listQuery.data.total_pages}
                  onClick={() => setListPage((page) => page + 1)}
                  variant="outlined"
                >
                  Next
                </Button>
              </nav>
            )}
          </>
        )}
      </section>

      {actionPrompt && (
        <Dialog
          aria-labelledby="complaint-action-title"
          onClose={() => setActionPrompt(null)}
          open
        >
          <form className="complaint-action-dialog" onSubmit={submitPromptedAction}>
            <DialogTitle id="complaint-action-title">
              {actionPrompt.action === 'resolve' ? 'Record resolution' : 'Reopen complaint'}
            </DialogTitle>
            <DialogContent>
            <p>
              {actionPrompt.action === 'resolve'
                ? 'Describe the action taken. This note will be included in the complaint history.'
                : 'Tell the owner why the issue is not resolved. The complaint will return to in progress.'}
            </p>
            <TextField
              autoFocus
              label={actionPrompt.action === 'resolve' ? 'Resolution note' : 'Reason for reopening'}
              minRows={3}
              multiline
              onChange={(event) => setActionNote(event.target.value)}
              required
              value={actionNote}
            />
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setActionPrompt(null)} type="button" variant="text">Cancel</Button>
              <Button disabled={transitionMutation.isPending || !actionNote.trim()} type="submit" variant="contained">
                {transitionMutation.isPending ? <CircularProgress color="inherit" size={18} /> : 'Submit'}
              </Button>
            </DialogActions>
          </form>
        </Dialog>
      )}
    </main>
  )
}

interface ComplaintCardProps {
  complaint: ComplaintSummary
  role: WorkspaceRole
  retryPending: boolean
  onAction: (complaintId: string, action: LifecycleAction, note?: string) => void
  onPrompt: (complaintId: string, action: LifecycleAction) => void
  onRetryClassification: (complaintId: string) => void
}

function ComplaintCard({
  complaint,
  role,
  retryPending,
  onAction,
  onPrompt,
  onRetryClassification,
}: ComplaintCardProps) {
  const [expanded, setExpanded] = useState(false)
  const detailQuery = useQuery({
    queryKey: complaintDetailKey(complaint.id),
    queryFn: () => getComplaint(complaint.id),
    enabled: expanded,
    retry: false,
  })

  return (
    <Accordion
      className="complaint-card"
      expanded={expanded}
      onChange={(_, open) => setExpanded(open)}
      slotProps={{ transition: { unmountOnExit: true } }}
    >
      <AccordionSummary expandIcon={<ExpandMoreRounded />} aria-controls={`complaint-${complaint.id}-content`}>
        <div className="complaint-summary">
          <div className="complaint-summary-main">
            <h3>{complaint.title}</h3>
            <span>Submitted {formatDate(complaint.created_at)} · booking {complaint.booking_id.slice(0, 8)}</span>
          </div>
          <div className="complaint-summary-tags">
            <Chip color={statusColors[complaint.status]} label={statusLabels[complaint.status]} size="small" />
            <Chip label={`${formatLabel(complaint.priority)} priority`} size="small" variant="outlined" />
          </div>
        </div>
      </AccordionSummary>
      <AccordionDetails id={`complaint-${complaint.id}-content`}>
        {detailQuery.isPending && <div className="complaints-loading" role="status"><CircularProgress size={20} /> Loading details…</div>}
        {detailQuery.isError && (
          <Alert
            action={<Button color="inherit" onClick={() => void detailQuery.refetch()}>Retry</Button>}
            severity="error"
          >
            {getApiErrorMessage(detailQuery.error, 'Complaint details could not be loaded.')}
          </Alert>
        )}
        {detailQuery.data && (
          <ComplaintDetails
            complaint={detailQuery.data}
            onAction={onAction}
            onPrompt={onPrompt}
            onRetryClassification={onRetryClassification}
            retryPending={retryPending}
            role={role}
          />
        )}
      </AccordionDetails>
    </Accordion>
  )
}

interface ComplaintDetailsProps {
  complaint: ComplaintDetail
  role: WorkspaceRole
  retryPending: boolean
  onAction: ComplaintCardProps['onAction']
  onPrompt: ComplaintCardProps['onPrompt']
  onRetryClassification: ComplaintCardProps['onRetryClassification']
}

function ComplaintDetails({
  complaint,
  role,
  retryPending,
  onAction,
  onPrompt,
  onRetryClassification,
}: ComplaintDetailsProps) {
  const queryClient = useQueryClient()
  const [attachmentError, setAttachmentError] = useState<string | null>(null)
  const [attachmentMessage, setAttachmentMessage] = useState<string | null>(null)
  const uploadMutation = useMutation({
    mutationFn: (file: File) => uploadComplaintAttachment(complaint.id, file),
    onSuccess: async () => {
      setAttachmentError(null)
      setAttachmentMessage('Attachment uploaded and verified in private Storage.')
      await queryClient.invalidateQueries({ queryKey: complaintDetailKey(complaint.id) })
    },
    onError: (error: unknown) => {
      setAttachmentMessage(null)
      setAttachmentError(getApiErrorMessage(error, 'The attachment could not be uploaded. Please try again.'))
    },
  })

  const handleAttachment = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (file) {
      setAttachmentError(null)
      setAttachmentMessage(null)
      uploadMutation.mutate(file)
    }
  }

  return (
    <div className="complaint-details">
      <p className="complaint-description">{complaint.description}</p>

      <section className="complaint-classification" aria-label="Classification suggestions">
        <div>
          <span className="complaints-kicker">AI CLASSIFICATION · SUGGESTION</span>
          <p>
            Category: <strong>{formatLabel(complaint.classification.predicted_category)}</strong>
            {complaint.classification.category_confidence !== null
              ? ` (${Math.round(complaint.classification.category_confidence * 100)}% confidence)`
              : ''}
          </p>
          <p>
            Priority: <strong>{formatLabel(complaint.classification.predicted_priority)}</strong>
            <span> · Sentiment: {formatLabel(complaint.classification.predicted_sentiment)}</span>
          </p>
          <small>Classification: {formatLabel(complaint.classification.status)} · {complaint.classification.attempts} attempt(s)</small>
          {complaint.classification.error_code && <small className="complaint-classification-error">Last error: {complaint.classification.error_code}</small>}
        </div>
        {role === 'OWNER' && ['PENDING', 'FAILED'].includes(complaint.classification.status) && (
          <Button
            disabled={retryPending}
            onClick={() => onRetryClassification(complaint.id)}
            size="small"
            variant="outlined"
          >
            Retry classification
          </Button>
        )}
      </section>

      {complaint.resolution_note && (
        <section className="complaint-resolution">
          <strong>Owner resolution</strong>
          <p>{complaint.resolution_note}</p>
        </section>
      )}

      <section className="complaint-attachments" aria-label="Complaint attachments">
        <div className="complaint-section-heading">
          <h4>Attachments</h4>
          <Button
            component="label"
            disabled={uploadMutation.isPending}
            startIcon={uploadMutation.isPending ? <CircularProgress size={16} /> : <UploadFileRounded />}
            size="small"
            variant="outlined"
          >
            {uploadMutation.isPending ? 'Uploading…' : 'Add attachment'}
            <input
              accept=".jpg,.jpeg,.png,.webp,.pdf,image/jpeg,image/png,image/webp,application/pdf"
              hidden
              onChange={handleAttachment}
              type="file"
            />
          </Button>
        </div>
        <p className="complaint-attachment-help">JPG, PNG, WEBP, or PDF · maximum size is checked by the service.</p>
        {attachmentError && <Alert className="complaints-alert" severity="error">{attachmentError}</Alert>}
        {attachmentMessage && <Alert className="complaints-alert" severity="success">{attachmentMessage}</Alert>}
        {complaint.attachments.length === 0 ? (
          <p className="complaint-muted">No attachments have been added.</p>
        ) : (
          <ul className="complaint-attachment-list">
            {complaint.attachments.map((attachment) => (
              <li key={attachment.id}>
                <a href={attachment.download_url} rel="noreferrer" target="_blank">{attachment.file_name}</a>
                <span>{Math.max(1, Math.ceil(attachment.file_size_bytes / 1024))} KB · private signed link</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="complaint-history" aria-label="Complaint status history">
        <h4>Status history</h4>
        <ol>
          {complaint.history.map((item) => (
            <li key={item.id}>
              <strong>{statusLabels[item.to_status]}</strong>
              <span>{formatDate(item.created_at)}{item.actor_role ? ` · ${formatLabel(item.actor_role)}` : ''}</span>
              {item.note && <p>{item.note}</p>}
            </li>
          ))}
        </ol>
      </section>

      <div className="complaint-actions">
        {role === 'OWNER' && complaint.status === 'OPEN' && (
          <Button onClick={() => onAction(complaint.id, 'acknowledge')} variant="contained">Acknowledge</Button>
        )}
        {role === 'OWNER' && complaint.status === 'ACKNOWLEDGED' && (
          <Button onClick={() => onAction(complaint.id, 'start')} variant="contained">Start work</Button>
        )}
        {role === 'OWNER' && complaint.status === 'IN_PROGRESS' && (
          <Button onClick={() => onPrompt(complaint.id, 'resolve')} variant="contained">Record resolution</Button>
        )}
        {role === 'TENANT' && complaint.status === 'RESOLVED' && (
          <>
            <Button onClick={() => onAction(complaint.id, 'confirm')} variant="contained">Confirm resolved</Button>
            <Button onClick={() => onPrompt(complaint.id, 'reopen')} variant="outlined">Reopen issue</Button>
          </>
        )}
      </div>
    </div>
  )
}
