import { Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, TextField } from '@mui/material'
import { useMutation } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { createBooking } from '../../api/endpoints'
import type { BookingCreateRequest, PropertyRoom } from '../../api/types'
import { getApiErrorMessage } from '../../api/errorMapper'
import './discovery.css'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

function formatLabel(value: string): string {
  return value.toLowerCase().split('_').map((part) => part[0].toUpperCase() + part.slice(1)).join(' ')
}

function localDateValue(): string {
  const date = new Date()
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset())
  return date.toISOString().slice(0, 10)
}

export function BookingRequestDialog({ room, onClose }: { room: PropertyRoom; onClose: () => void }) {
  const today = localDateValue()
  const minMoveInDate = room.available_from && room.available_from > today ? room.available_from : today
  const [bedsRequested, setBedsRequested] = useState(1)
  const [moveInDate, setMoveInDate] = useState(minMoveInDate)
  const [expectedMoveOutDate, setExpectedMoveOutDate] = useState('')
  const [tenantMessage, setTenantMessage] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const idempotencyKeys = useRef(new Map<string, string>())
  const bookingMutation = useMutation({
    mutationFn: ({ request, key }: { request: BookingCreateRequest; key: string }) => createBooking(request, key),
  })

  const closeDialog = () => {
    if (!bookingMutation.isPending) {
      onClose()
    }
  }

  const submitBookingRequest = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setFormError(null)
    if (!Number.isInteger(bedsRequested) || bedsRequested < 1 || bedsRequested > room.available_beds) {
      setFormError(`Choose between 1 and ${room.available_beds} available beds.`)
      return
    }
    if (!moveInDate || moveInDate < minMoveInDate) {
      setFormError('Choose a move-in date on or after this room is available.')
      return
    }
    if (expectedMoveOutDate && expectedMoveOutDate <= moveInDate) {
      setFormError('Expected move-out must be after the move-in date.')
      return
    }

    const request: BookingCreateRequest = {
      room_id: room.id,
      beds_requested: bedsRequested,
      move_in_date: moveInDate,
    }
    if (expectedMoveOutDate) {
      request.expected_move_out_date = expectedMoveOutDate
    }
    if (tenantMessage.trim()) {
      request.tenant_message = tenantMessage.trim()
    }

    const fingerprint = JSON.stringify(request)
    let key = idempotencyKeys.current.get(fingerprint)
    if (!key) {
      key = crypto.randomUUID()
      idempotencyKeys.current.set(fingerprint, key)
    }
    bookingMutation.mutate({ request, key })
  }

  const booking = bookingMutation.data

  return (
    <Dialog className="booking-request-dialog" fullWidth maxWidth="sm" onClose={closeDialog} open>
      {booking ? (
        <>
          <DialogTitle>Request sent</DialogTitle>
          <DialogContent>
            <Alert severity="success">
              Your request is with the owner for review. No payment is taken now; you can pay the booking deposit if the owner approves.
            </Alert>
            <p className="booking-request-reference">
              Request {booking.id} · {formatLabel(booking.status)}
            </p>
          </DialogContent>
          <DialogActions>
            <Button onClick={onClose} variant="contained">Done</Button>
          </DialogActions>
        </>
      ) : (
        <form onSubmit={submitBookingRequest}>
          <DialogTitle>Request this room</DialogTitle>
          <DialogContent className="booking-request-content">
            <p className="booking-request-intro">
              Share your move-in details. The owner must approve your request before a booking deposit can be paid.
            </p>
            <div className="booking-request-fields">
              <TextField
                fullWidth
                label="Beds requested"
                onChange={(event) => {
                  setBedsRequested(Number(event.target.value))
                  setFormError(null)
                }}
                type="number"
                value={bedsRequested}
                slotProps={{ htmlInput: { max: room.available_beds, min: 1 } }}
              />
              <TextField
                fullWidth
                label="Move-in date"
                onChange={(event) => {
                  setMoveInDate(event.target.value)
                  setFormError(null)
                }}
                required
                slotProps={{ htmlInput: { min: minMoveInDate }, inputLabel: { shrink: true } }}
                type="date"
                value={moveInDate}
              />
              <TextField
                fullWidth
                label="Expected move-out date (optional)"
                onChange={(event) => {
                  setExpectedMoveOutDate(event.target.value)
                  setFormError(null)
                }}
                slotProps={{ htmlInput: { min: moveInDate }, inputLabel: { shrink: true } }}
                type="date"
                value={expectedMoveOutDate}
              />
              <TextField
                fullWidth
                label="Message to the owner (optional)"
                multiline
                minRows={3}
                onChange={(event) => setTenantMessage(event.target.value)}
                slotProps={{ htmlInput: { maxLength: 4000 } }}
                value={tenantMessage}
              />
            </div>
            <div className="booking-request-estimate">
              <span>Monthly rent for {bedsRequested} {bedsRequested === 1 ? 'bed' : 'beds'}</span>
              <strong>{currency.format((room.monthly_rent_paise * bedsRequested) / 100)}</strong>
              <small>Estimated booking deposit after approval: {currency.format((room.booking_deposit_paise * bedsRequested) / 100)}</small>
            </div>
            {formError && <Alert severity="warning">{formError}</Alert>}
            {bookingMutation.isError && (
              <Alert role="alert" severity="error">
                {getApiErrorMessage(bookingMutation.error, 'We could not send your request. Please try again.')}
              </Alert>
            )}
          </DialogContent>
          <DialogActions>
            <Button disabled={bookingMutation.isPending} onClick={closeDialog}>Cancel</Button>
            <Button disabled={bookingMutation.isPending} type="submit" variant="contained">
              {bookingMutation.isPending ? 'Sending…' : 'Send request'}
            </Button>
          </DialogActions>
        </form>
      )}
    </Dialog>
  )
}
