import { ArrowBackRounded, EventAvailableRounded, HomeRounded } from '@mui/icons-material'
import {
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
import { useState } from 'react'
import { Link as RouterLink, Navigate } from 'react-router-dom'
import {
  approveBooking,
  cancelBooking,
  completeBooking,
  createBookingPaymentOrder,
  getOwnerBookings,
  getTenantBookings,
  recordBookingMoveIn,
  rejectBooking,
  verifyBookingPayment,
} from '../../api/bookings'
import { getApiErrorMessage } from '../../api/errorMapper'
import type { BookingPaymentOrder, BookingRecord, BookingStatus, PaymentStatus } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import { TenantBookingReview } from '../reviews/TenantBookingReview'
import './bookings.css'

const pageSize = 20
const tenantBookingsKey = ['tenant-bookings'] as const
const ownerBookingsKey = ['owner-bookings'] as const

const statusLabels: Record<BookingStatus, string> = {
  REQUESTED: 'Awaiting owner response',
  APPROVED_PENDING_PAYMENT: 'Approved · payment pending',
  CONFIRMED: 'Confirmed',
  ACTIVE: 'Active',
  CANCELLATION_PENDING_REFUND: 'Cancellation pending refund',
  REJECTED: 'Rejected',
  CANCELLED: 'Cancelled',
  EXPIRED: 'Expired',
  COMPLETED: 'Completed',
}

const paymentStatusLabels: Record<PaymentStatus, string> = {
  CREATED: 'Deposit payment not completed',
  PENDING: 'Payment processing',
  AUTHORIZED: 'Payment authorized',
  CAPTURED: 'Deposit paid',
  REFUND_PENDING: 'Refund processing',
  REFUNDED: 'Deposit refunded',
  FAILED: 'Payment failed',
  EXPIRED: 'Payment expired',
}

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

type RazorpayCheckoutResult = {
  razorpay_order_id: string
  razorpay_payment_id: string
  razorpay_signature: string
}

type RazorpayFailure = {
  error?: {
    description?: string
  }
}

type PaymentVerificationRequest = Parameters<typeof verifyBookingPayment>[0] & {
  demo?: boolean
}

type RazorpayCheckoutOptions = {
  key: string
  amount: number
  currency: string
  name: string
  description: string
  order_id: string
  prefill: Record<string, string>
  handler: (result: RazorpayCheckoutResult) => void
  modal: { ondismiss: () => void }
  theme: { color: string }
  config: {
    display: {
      blocks: Record<string, {
        name: string
        instruments: Array<
          | { method: 'card' }
          | { method: 'upi'; flows: Array<'intent' | 'qr'> }
          | { method: 'netbanking' }
        >
      }>
      sequence: string[]
      preferences: { show_default_blocks: boolean }
    }
  }
}

type RazorpayCheckoutInstance = {
  open: () => void
  on: (event: 'payment.failed', handler: (response: RazorpayFailure) => void) => void
}

type RazorpayCheckoutConstructor = new (options: RazorpayCheckoutOptions) => RazorpayCheckoutInstance

declare global {
  interface Window {
    Razorpay?: RazorpayCheckoutConstructor
  }
}

let razorpayScriptPromise: Promise<void> | null = null

async function loadRazorpayCheckout(): Promise<void> {
  if (window.Razorpay) return
  if (!razorpayScriptPromise) {
    razorpayScriptPromise = new Promise<void>((resolve, reject) => {
      const script = document.createElement('script')
      script.src = 'https://checkout.razorpay.com/v1/checkout.js'
      script.async = true
      script.dataset.razorpayCheckout = 'true'
      script.onload = () => resolve()
      script.onerror = () => reject(new Error('Razorpay Checkout could not be loaded. Check your connection and try again.'))
      document.head.appendChild(script)
    }).catch((error: unknown) => {
      razorpayScriptPromise = null
      throw error
    })
  }
  await razorpayScriptPromise
  if (!window.Razorpay) {
    throw new Error('Razorpay Checkout loaded without its payment interface.')
  }
}

function formatDate(value: string | null): string {
  if (!value) return 'Not specified'
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(`${value.slice(0, 10)}T00:00:00`))
}

function BookingStatusChip({ status }: { status: BookingStatus }) {
  return (
    <Chip
      className={`booking-status-chip booking-status-chip--${status.toLowerCase()}`}
      label={statusLabels[status]}
      size="small"
    />
  )
}

function BookingDetails({ booking }: { booking: BookingRecord }) {
  return (
    <>
      <dl className="booking-facts">
        <div><dt>Move-in</dt><dd>{formatDate(booking.move_in_date)}</dd></div>
        <div><dt>Move-out</dt><dd>{formatDate(booking.expected_move_out_date)}</dd></div>
        <div><dt>Beds</dt><dd>{booking.beds_requested}</dd></div>
        <div><dt>Monthly rent</dt><dd>{currency.format(booking.total_monthly_rent_paise / 100)}</dd></div>
      </dl>
      {booking.tenant_message && (
        <p className="booking-message"><strong>Your message:</strong> {booking.tenant_message}</p>
      )}
      {booking.owner_response_note && (
        <p className="booking-message booking-message--owner">
          <strong>Owner response:</strong> {booking.owner_response_note}
        </p>
      )}
      {booking.cancellation_reason && (
        <p className="booking-message"><strong>Cancellation reason:</strong> {booking.cancellation_reason}</p>
      )}
      {booking.payment && (
        <p className="booking-message booking-payment-status" role="status">
          <strong>Booking deposit:</strong> {paymentStatusLabels[booking.payment.status]} ·{' '}
          {currency.format(booking.payment.amount_paise / 100)}
          {booking.payment.refunded_at && ` · refunded ${formatDate(booking.payment.refunded_at)}`}
        </p>
      )}
      <Button
        className="booking-room-link"
        component={RouterLink}
        to={`/properties/${encodeURIComponent(booking.property_id)}/rooms/${encodeURIComponent(booking.room_id)}`}
        variant="text"
      >
        View current room availability
      </Button>
    </>
  )
}

function TenantBookingCard({ booking }: { booking: BookingRecord }) {
  const queryClient = useQueryClient()
  const [cancelDialogOpen, setCancelDialogOpen] = useState(false)
  const [cancellationReason, setCancellationReason] = useState('')
  const [checkoutError, setCheckoutError] = useState<string | null>(null)
  const [checkoutInfo, setCheckoutInfo] = useState<string | null>(null)
  const [checkoutInProgress, setCheckoutInProgress] = useState(false)
  const invalidateBookings = async () => {
    await queryClient.invalidateQueries({ queryKey: tenantBookingsKey })
  }
  const verificationMutation = useMutation({
    mutationFn: ({ demo: _demo, ...payload }: PaymentVerificationRequest) => verifyBookingPayment(payload),
    onSuccess: async (result, request) => {
      setCheckoutError(null)
      setCheckoutInfo(
        request.demo
          ? result.captured
            ? 'Demo payment completed; no real funds were moved. Your booking is confirmed.'
            : 'Demo payment was verified but not captured. Your booking is not confirmed.'
          : result.captured
            ? 'Payment verified. Your booking is confirmed.'
            : 'Payment was verified but has not been captured yet. Your booking is not confirmed.',
      )
      await invalidateBookings()
    },
  })
  const paymentOrderMutation = useMutation({
    mutationFn: () => createBookingPaymentOrder(booking.id),
    onSuccess: async (order) => {
      setCheckoutError(null)
      setCheckoutInfo(null)
      if (order.key_id === 'rzp_test_mock') {
        const paymentId = `pay_mock_${order.booking_id}`
        verificationMutation.mutate({
          booking_id: order.booking_id,
          razorpay_order_id: order.provider_order_id,
          razorpay_payment_id: paymentId,
          razorpay_signature: `mock:${order.provider_order_id}:${paymentId}`,
          demo: true,
        })
        return
      }

      try {
        setCheckoutInProgress(true)
        await openRazorpayCheckout(order, verificationMutation.mutate, (message) => {
          setCheckoutInProgress(false)
          setCheckoutError(message)
          setCheckoutInfo(null)
        }, (message) => {
          setCheckoutInProgress(false)
          setCheckoutInfo(message)
          setCheckoutError(null)
        }, () => {
          setCheckoutInProgress(false)
        })
      } catch (error) {
        setCheckoutInProgress(false)
        setCheckoutError(error instanceof Error ? error.message : 'Checkout could not be started. Please try again.')
      }
    },
  })
  const cancellationMutation = useMutation({
    mutationFn: () => cancelBooking(booking.id, cancellationReason.trim() || null),
    onSuccess: async (result) => {
      setCancelDialogOpen(false)
      setCheckoutInfo(
        result.status === 'CANCELLATION_PENDING_REFUND'
          ? 'Cancellation is being processed. We will update the status when the refund and room release are confirmed.'
          : `Booking ${statusLabels[result.status].toLowerCase()}.`,
      )
      setCheckoutError(null)
      await invalidateBookings()
    },
  })
  const canCancel = [
    'REQUESTED',
    'APPROVED_PENDING_PAYMENT',
    'CONFIRMED',
    'ACTIVE',
    'CANCELLATION_PENDING_REFUND',
  ].includes(booking.status)
  const paymentPending = paymentOrderMutation.isPending || verificationMutation.isPending || checkoutInProgress

  return (
    <article className="booking-card" aria-label={`Request ${booking.id}`}>
      <div className="booking-card-heading">
        <div>
          <span className="booking-reference">Request {booking.id}</span>
          <p>Sent {formatDate(booking.requested_at)}</p>
        </div>
        <BookingStatusChip status={booking.status} />
      </div>
      <BookingDetails booking={booking} />
      {checkoutInfo && <Alert role="status" severity="info">{checkoutInfo}</Alert>}
      {checkoutError && <Alert role="alert" severity="error">{checkoutError}</Alert>}
      {paymentOrderMutation.isError && (
        <Alert role="alert" severity="error">
          {getApiErrorMessage(paymentOrderMutation.error, 'We could not prepare your deposit payment. Please try again.')}
        </Alert>
      )}
      {verificationMutation.isError && (
        <Alert role="alert" severity="error">
          {getApiErrorMessage(verificationMutation.error, 'We could not verify the payment. Check your booking status before retrying.')}
        </Alert>
      )}
      {cancellationMutation.isError && (
        <Alert role="alert" severity="error">
          {getApiErrorMessage(cancellationMutation.error, 'We could not process cancellation. Please retry or refresh the status.')}
        </Alert>
      )}
      <div className="booking-actions">
        {booking.status === 'APPROVED_PENDING_PAYMENT' && (
          <Button
            disabled={paymentPending || cancellationMutation.isPending}
            onClick={() => paymentOrderMutation.mutate()}
            variant="contained"
          >
            {paymentOrderMutation.isPending
              ? 'Preparing payment…'
              : checkoutInProgress
                ? 'Checkout is open…'
              : verificationMutation.isPending
                ? 'Verifying payment…'
                : booking.payment && ['CREATED', 'FAILED', 'EXPIRED'].includes(booking.payment.status)
                  ? 'Retry deposit payment'
                  : 'Pay booking deposit'}
          </Button>
        )}
        {canCancel && (
          <Button
            disabled={cancellationMutation.isPending || paymentPending}
            onClick={() => setCancelDialogOpen(true)}
            variant="outlined"
          >
            {booking.status === 'CANCELLATION_PENDING_REFUND' ? 'Check cancellation status' : 'Cancel booking'}
          </Button>
        )}
      </div>
      {booking.status === 'COMPLETED' && <TenantBookingReview booking={booking} />}
      <Dialog
        onClose={() => {
          if (!cancellationMutation.isPending) setCancelDialogOpen(false)
        }}
        open={cancelDialogOpen}
      >
        <DialogTitle>
          {booking.status === 'CANCELLATION_PENDING_REFUND' ? 'Check cancellation status' : 'Cancel this booking?'}
        </DialogTitle>
        <DialogContent className="booking-cancel-dialog">
          <p>
            {booking.payment?.status === 'CAPTURED' || booking.status === 'CONFIRMED' || booking.status === 'ACTIVE'
              ? 'A captured booking deposit will be refunded. Cancellation remains pending until the refund and room release are confirmed.'
              : 'This will cancel your request or release the pending room hold. If a payment was captured, the refund will be reconciled before cancellation completes.'}
          </p>
          <TextField
            fullWidth
            label="Reason (optional)"
            maxRows={4}
            minRows={2}
            multiline
            onChange={(event) => setCancellationReason(event.target.value)}
            slotProps={{ htmlInput: { maxLength: 1000 } }}
            value={cancellationReason}
          />
        </DialogContent>
        <DialogActions>
          <Button disabled={cancellationMutation.isPending} onClick={() => setCancelDialogOpen(false)}>
            Keep booking
          </Button>
          <Button
            color="error"
            disabled={cancellationMutation.isPending}
            onClick={() => cancellationMutation.mutate()}
            variant="contained"
          >
            {cancellationMutation.isPending ? 'Processing…' : 'Confirm cancellation'}
          </Button>
        </DialogActions>
      </Dialog>
    </article>
  )
}

async function openRazorpayCheckout(
  order: BookingPaymentOrder,
  onVerified: (payload: {
    booking_id: string
    razorpay_order_id: string
    razorpay_payment_id: string
    razorpay_signature: string
  }) => void,
  onFailure: (message: string) => void,
  onInfo: (message: string) => void,
  onResult: () => void,
): Promise<void> {
  await loadRazorpayCheckout()
  const Checkout = window.Razorpay
  if (!Checkout) {
    throw new Error('Razorpay Checkout is unavailable. Please try again.')
  }
  const checkout = new Checkout({
    key: order.key_id,
    amount: order.amount_paise,
    currency: order.currency,
    name: 'LIV',
    description: 'Booking deposit',
    order_id: order.provider_order_id,
    prefill: order.checkout_prefill,
    handler: (result) => {
      onResult()
      onVerified({
        booking_id: order.booking_id,
        razorpay_order_id: result.razorpay_order_id,
        razorpay_payment_id: result.razorpay_payment_id,
        razorpay_signature: result.razorpay_signature,
      })
    },
    modal: { ondismiss: () => onInfo('Checkout closed. No booking confirmation is recorded until payment is verified.') },
    theme: { color: '#244c3c' },
    config: {
      display: {
        blocks: {
          card_only: {
            name: 'Pay by Card',
            instruments: [{ method: 'card' }],
          },
          netbanking_only: {
            name: 'Pay by Netbanking',
            instruments: [{ method: 'netbanking' }],
          },
          upi_only: {
            name: 'Pay by UPI',
            instruments: [{ method: 'upi', flows: ['intent', 'qr'] }],
          },
        },
        sequence: ['block.card_only', 'block.netbanking_only', 'block.upi_only'],
        preferences: { show_default_blocks: false },
      },
    },
  })
  checkout.on('payment.failed', (response) => {
    onFailure(response.error?.description || 'Payment was not completed. You can retry while the room hold remains active.')
  })
  checkout.open()
}

function PageHeader({ title, description, backTo }: { title: string; description: string; backTo: string }) {
  return (
    <header className="bookings-header">
      <RouterLink className="bookings-brand" to={backTo}>
        <span className="bookings-brand-mark"><HomeRounded fontSize="small" /></span>
        <span>LIV</span>
      </RouterLink>
      <Button component={RouterLink} startIcon={<ArrowBackRounded />} to={backTo} variant="text">
        Workspace
      </Button>
      <div className="bookings-intro">
        <span className="bookings-kicker">BOOKINGS</span>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
    </header>
  )
}

export function TenantBookingStatusPage() {
  const { user } = useAuth()
  const [status, setStatus] = useState<BookingStatus | 'ALL'>('ALL')
  const [page, setPage] = useState(1)
  const statusFilter = status === 'ALL' ? undefined : status
  const query = useQuery({
    queryKey: [...tenantBookingsKey, status, page],
    queryFn: () => getTenantBookings({ page, pageSize, status: statusFilter }),
    retry: false,
    refetchOnMount: 'always',
  })

  if (!user) return <Navigate to="/login" replace />
  if (user.role !== 'TENANT') return <Navigate to={getRoleHomePath(user.role)} replace />

  const items = query.data?.items ?? []
  return (
    <main className="bookings-shell">
      <PageHeader
        backTo="/tenant/dashboard"
        description="Track owner decisions and the latest status of your room requests."
        title="Your booking requests"
      />
      <section className="bookings-toolbar" aria-label="Booking filters">
        <TextField
          label="Status"
          onChange={(event) => {
            setStatus(event.target.value as BookingStatus | 'ALL')
            setPage(1)
          }}
          select
          size="small"
          value={status}
        >
          <MenuItem value="ALL">All statuses</MenuItem>
          {(Object.keys(statusLabels) as BookingStatus[]).map((value) => (
            <MenuItem key={value} value={value}>{statusLabels[value]}</MenuItem>
          ))}
        </TextField>
        {query.data && <span>{query.data.total} {query.data.total === 1 ? 'request' : 'requests'}</span>}
      </section>

      {query.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void query.refetch()}>Retry</Button>}
          role="alert"
          severity="error"
        >
          {getApiErrorMessage(query.error, 'We could not load your booking requests. Please try again.')}
        </Alert>
      )}
      {query.isPending && (
        <div className="bookings-state" role="status"><CircularProgress size={26} />Loading your requests…</div>
      )}
      {!query.isPending && !query.isError && items.length === 0 && (
        <section className="bookings-empty">
          <EventAvailableRounded />
          <h2>No booking requests yet</h2>
          <p>Requests you send for available rooms will appear here with their latest status.</p>
        </section>
      )}
      {!query.isPending && !query.isError && items.length > 0 && (
        <>
          <section aria-label="Booking requests" className="booking-list">
            {items.map((booking) => (
              <TenantBookingCard booking={booking} key={booking.id} />
            ))}
          </section>
          {query.data && query.data.total_pages > 1 && (
            <nav aria-label="Booking request pages" className="bookings-pagination">
              <Button disabled={page <= 1 || query.isFetching} onClick={() => setPage((value) => value - 1)} variant="outlined">
                Previous
              </Button>
              <span>Page {query.data.page} of {query.data.total_pages}</span>
              <Button disabled={page >= query.data.total_pages || query.isFetching} onClick={() => setPage((value) => value + 1)} variant="outlined">
                Next
              </Button>
            </nav>
          )}
        </>
      )}
    </main>
  )
}

function OwnerBookingCard({
  booking,
  onDecisionCompleted,
}: {
  booking: BookingRecord
  onDecisionCompleted: () => void
}) {
  const queryClient = useQueryClient()
  const [responseNote, setResponseNote] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const decisionMutation = useMutation({
    mutationFn: ({ decision, note }: { decision: 'approve' | 'reject'; note: string }) =>
      decision === 'approve'
        ? approveBooking(booking.id, note.trim() || null)
        : rejectBooking(booking.id, note.trim()),
    onSuccess: async () => {
      onDecisionCompleted()
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ownerBookingsKey }),
        queryClient.invalidateQueries({ queryKey: tenantBookingsKey }),
      ])
    },
  })
  const lifecycleMutation = useMutation({
    mutationFn: (action: 'move-in' | 'complete') =>
      action === 'move-in' ? recordBookingMoveIn(booking.id) : completeBooking(booking.id),
    onSuccess: async (result) => {
      onDecisionCompleted()
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ownerBookingsKey }),
        queryClient.invalidateQueries({ queryKey: tenantBookingsKey }),
      ])
      return result
    },
  })

  const decide = (decision: 'approve' | 'reject') => {
    const note = responseNote.trim()
    if (decision === 'reject' && !note) {
      setFormError('Add a reason before rejecting this request.')
      return
    }
    if (note.length > 4000) {
      setFormError('Keep your response within 4,000 characters.')
      return
    }
    if (decision === 'reject' && note.length > 1000) {
      setFormError('Keep the rejection reason within 1,000 characters.')
      return
    }
    setFormError(null)
    decisionMutation.mutate({ decision, note })
  }

  return (
    <article className="booking-card" aria-label={`Request ${booking.id}`}>
      <div className="booking-card-heading">
        <div>
          <span className="booking-reference">Request {booking.id}</span>
          <p>Received {formatDate(booking.requested_at)} · Tenant {booking.tenant_id}</p>
        </div>
        <BookingStatusChip status={booking.status} />
      </div>
      <BookingDetails booking={booking} />
      {booking.status === 'REQUESTED' && (
        <TextField
          fullWidth
          helperText="Optional when approving (up to 4,000 characters); rejection reasons are required (up to 1,000)."
          label="Response note"
          multiline
          minRows={2}
          onChange={(event) => {
            setResponseNote(event.target.value)
            setFormError(null)
          }}
          slotProps={{ htmlInput: { maxLength: 4000 } }}
          value={responseNote}
        />
      )}
      {formError && <Alert role="alert" severity="warning">{formError}</Alert>}
      {decisionMutation.isError && (
        <Alert role="alert" severity="error">
          {getApiErrorMessage(decisionMutation.error, 'We could not update this request. Please try again.')}
        </Alert>
      )}
      {decisionMutation.isSuccess && (
        <Alert role="status" severity="success">
          Request {decisionMutation.data.status === 'APPROVED_PENDING_PAYMENT' ? 'approved' : 'rejected'}. The bookings list is refreshing.
        </Alert>
      )}
      {lifecycleMutation.isError && (
        <Alert role="alert" severity="error">
          {getApiErrorMessage(lifecycleMutation.error, 'We could not update this stay. Please refresh and try again.')}
        </Alert>
      )}
      {lifecycleMutation.isSuccess && (
        <Alert role="status" severity="success">
          {lifecycleMutation.data.status === 'ACTIVE'
            ? 'Move-in recorded. The room inventory now reflects occupied beds.'
            : 'Checkout recorded. The room inventory has been released.'}
        </Alert>
      )}
      <div className="booking-actions">
        {booking.status === 'REQUESTED' && (
          <>
            <Button
              disabled={decisionMutation.isPending || decisionMutation.isSuccess}
              onClick={() => decide('reject')}
              variant="outlined"
            >
              {decisionMutation.isPending && decisionMutation.variables?.decision === 'reject' ? 'Rejecting…' : 'Reject'}
            </Button>
            <Button
              disabled={decisionMutation.isPending || decisionMutation.isSuccess}
              onClick={() => decide('approve')}
              variant="contained"
            >
              {decisionMutation.isPending && decisionMutation.variables?.decision === 'approve' ? 'Approving…' : 'Approve'}
            </Button>
          </>
        )}
        {booking.status === 'CONFIRMED' && (
          <Button
            disabled={lifecycleMutation.isPending || lifecycleMutation.isSuccess}
            onClick={() => lifecycleMutation.mutate('move-in')}
            variant="contained"
          >
            {lifecycleMutation.isPending && lifecycleMutation.variables === 'move-in' ? 'Recording move-in…' : 'Record move-in'}
          </Button>
        )}
        {booking.status === 'ACTIVE' && (
          <Button
            disabled={lifecycleMutation.isPending || lifecycleMutation.isSuccess}
            onClick={() => lifecycleMutation.mutate('complete')}
            variant="contained"
          >
            {lifecycleMutation.isPending && lifecycleMutation.variables === 'complete' ? 'Recording checkout…' : 'Record checkout'}
          </Button>
        )}
      </div>
    </article>
  )
}

export function OwnerBookingRequestsPage() {
  const { user } = useAuth()
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState<BookingStatus | 'ALL'>('ALL')
  const statusFilter = status === 'ALL' ? undefined : status
  const query = useQuery({
    queryKey: [...ownerBookingsKey, status, page],
    queryFn: () => getOwnerBookings({ page, pageSize, status: statusFilter }),
    retry: false,
    refetchOnMount: 'always',
  })
  if (!user) return <Navigate to="/login" replace />
  if (user.role !== 'OWNER') return <Navigate to={getRoleHomePath(user.role)} replace />

  const items = query.data?.items ?? []
  return (
    <main className="bookings-shell">
      <PageHeader
        backTo="/owner/dashboard"
        description="Review requests and manage stays through move-in and checkout."
        title="Your property bookings"
      />
      <section className="bookings-toolbar" aria-label="Owner booking filters">
        <TextField
          label="Status"
          onChange={(event) => {
            setStatus(event.target.value as BookingStatus | 'ALL')
            setPage(1)
          }}
          select
          size="small"
          value={status}
        >
          <MenuItem value="ALL">All bookings</MenuItem>
          {(Object.keys(statusLabels) as BookingStatus[]).map((value) => (
            <MenuItem key={value} value={value}>{statusLabels[value]}</MenuItem>
          ))}
        </TextField>
        {query.data && <span>{query.data.total} {query.data.total === 1 ? 'booking' : 'bookings'}</span>}
      </section>
      {query.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void query.refetch()}>Retry</Button>}
          role="alert"
          severity="error"
        >
          {getApiErrorMessage(query.error, 'We could not load your property bookings. Please try again.')}
        </Alert>
      )}
      {query.isPending && (
        <div className="bookings-state" role="status"><CircularProgress size={26} />Loading property bookings…</div>
      )}
      {!query.isPending && !query.isError && items.length === 0 && (
        <section className="bookings-empty">
          <EventAvailableRounded />
          <h2>No bookings found</h2>
          <p>Tenant requests and active stays for your properties will appear here.</p>
        </section>
      )}
      {!query.isPending && !query.isError && items.length > 0 && (
        <>
          <section aria-label="Property bookings" className="booking-list">
            {items.map((booking) => (
              <OwnerBookingCard
                booking={booking}
                key={booking.id}
                onDecisionCompleted={() => {
                  if (page > 1 && items.length === 1) {
                    setPage((value) => value - 1)
                  }
                }}
              />
            ))}
          </section>
          {query.data && query.data.total_pages > 1 && (
            <nav aria-label="Pending booking request pages" className="bookings-pagination">
              <Button disabled={page <= 1 || query.isFetching} onClick={() => setPage((value) => value - 1)} variant="outlined">
                Previous
              </Button>
              <span>Page {query.data.page} of {query.data.total_pages}</span>
              <Button disabled={page >= query.data.total_pages || query.isFetching} onClick={() => setPage((value) => value + 1)} variant="outlined">
                Next
              </Button>
            </nav>
          )}
        </>
      )}
    </main>
  )
}
