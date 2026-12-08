import { SaveRounded } from '@mui/icons-material'
import { Alert, Button, Checkbox, FormControlLabel, MenuItem, TextField } from '@mui/material'
import { useState, type FormEvent } from 'react'
import type {
  OwnerFurnishingStatus,
  OwnerRoom,
  OwnerRoomCreateRequest,
  OwnerRoomType,
} from '../../api/ownerRooms'

interface OwnerRoomFormProps {
  room?: OwnerRoom
  isSaving?: boolean
  error?: string | null
  onCancel?: () => void
  onSubmit: (payload: OwnerRoomCreateRequest) => void
}

interface FormValues {
  room_number: string
  title: string
  description: string
  room_type: OwnerRoomType
  floor_number: string
  furnishing_status: OwnerFurnishingStatus
  has_attached_bathroom: boolean
  has_balcony: boolean
  monthly_rent: string
  security_deposit: string
  booking_deposit: string
  total_beds: string
  available_from: string
}

const roomTypes: { value: OwnerRoomType; label: string }[] = [
  { value: 'SINGLE', label: 'Single' },
  { value: 'DOUBLE_SHARING', label: 'Double sharing' },
  { value: 'TRIPLE_SHARING', label: 'Triple sharing' },
  { value: 'FOUR_SHARING', label: 'Four sharing' },
  { value: 'PRIVATE', label: 'Private' },
  { value: 'STUDIO', label: 'Studio' },
]

const furnishingStatuses: { value: OwnerFurnishingStatus; label: string }[] = [
  { value: 'FURNISHED', label: 'Furnished' },
  { value: 'SEMI_FURNISHED', label: 'Semi-furnished' },
  { value: 'UNFURNISHED', label: 'Unfurnished' },
]

function initialValues(room?: OwnerRoom): FormValues {
  return {
    room_number: room?.room_number ?? '',
    title: room?.title ?? '',
    description: room?.description ?? '',
    room_type: room?.room_type ?? 'DOUBLE_SHARING',
    floor_number: room?.floor_number === null || room?.floor_number === undefined
      ? ''
      : String(room.floor_number),
    furnishing_status: room?.furnishing_status ?? 'FURNISHED',
    has_attached_bathroom: room?.has_attached_bathroom ?? false,
    has_balcony: room?.has_balcony ?? false,
    monthly_rent: room ? (room.monthly_rent_paise / 100).toFixed(2) : '',
    security_deposit: room ? (room.security_deposit_paise / 100).toFixed(2) : '0',
    booking_deposit: room ? (room.booking_deposit_paise / 100).toFixed(2) : '0',
    total_beds: room ? String(room.total_beds) : '1',
    available_from: room?.available_from ?? '',
  }
}

function parsePaise(value: string): number | null {
  if (!/^\d+(?:\.\d{1,2})?$/.test(value.trim())) {
    return null
  }
  const amount = Number(value)
  if (!Number.isFinite(amount) || amount > 100_000_000) {
    return null
  }
  return Math.round(amount * 100)
}

export function OwnerRoomForm({
  room,
  isSaving = false,
  error,
  onCancel,
  onSubmit,
}: OwnerRoomFormProps) {
  const [values, setValues] = useState(() => initialValues(room))
  const [validationError, setValidationError] = useState<string | null>(null)

  const setField = <K extends keyof FormValues>(key: K, value: FormValues[K]) => {
    setValues((current) => ({ ...current, [key]: value }))
  }

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const monthlyRent = parsePaise(values.monthly_rent)
    const securityDeposit = parsePaise(values.security_deposit)
    const bookingDeposit = parsePaise(values.booking_deposit)
    const totalBeds = Number(values.total_beds)
    const floorNumber = values.floor_number === '' ? null : Number(values.floor_number)

    if (
      monthlyRent === null ||
      securityDeposit === null ||
      bookingDeposit === null ||
      !Number.isInteger(totalBeds) ||
      totalBeds < 1 ||
      totalBeds > 32767 ||
      (floorNumber !== null && (!Number.isInteger(floorNumber) || floorNumber < -10 || floorNumber > 200))
    ) {
      setValidationError('Enter valid prices, bed count, and floor number.')
      return
    }

    setValidationError(null)
    onSubmit({
      room_number: values.room_number.trim(),
      title: values.title.trim() || null,
      description: values.description.trim() || null,
      room_type: values.room_type,
      floor_number: floorNumber,
      furnishing_status: values.furnishing_status,
      has_attached_bathroom: values.has_attached_bathroom,
      has_balcony: values.has_balcony,
      monthly_rent_paise: monthlyRent,
      security_deposit_paise: securityDeposit,
      booking_deposit_paise: bookingDeposit,
      total_beds: totalBeds,
      available_from: values.available_from || null,
      amenity_ids: room?.amenities.map((amenity) => amenity.id) ?? [],
    })
  }

  return (
    <form
      aria-label={room ? 'Edit room form' : 'Create room form'}
      className="owner-room-form"
      noValidate
      onSubmit={submit}
    >
      <div className="owner-room-form-heading">
        <div>
          <span className="owner-room-kicker">{room ? 'EDIT ROOM' : 'NEW ROOM'}</span>
          <h2>{room ? `Room ${room.room_number}` : 'Room details'}</h2>
        </div>
      </div>

      {error && <Alert role="alert" severity="error">{error}</Alert>}
      {validationError && <Alert role="alert" severity="error">{validationError}</Alert>}

      <div className="owner-room-form-grid">
        <TextField
          autoFocus
          label="Room number"
          onChange={(event) => setField('room_number', event.target.value)}
          required
          value={values.room_number}
        />
        <TextField
          label="Room title (optional)"
          onChange={(event) => setField('title', event.target.value)}
          value={values.title}
        />
        <TextField
          label="Room type"
          onChange={(event) => setField('room_type', event.target.value as OwnerRoomType)}
          select
          value={values.room_type}
        >
          {roomTypes.map((option) => (
            <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>
          ))}
        </TextField>
        <TextField
          label="Furnishing"
          onChange={(event) => setField('furnishing_status', event.target.value as OwnerFurnishingStatus)}
          select
          value={values.furnishing_status}
        >
          {furnishingStatuses.map((option) => (
            <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>
          ))}
        </TextField>
        <TextField
          label="Floor (optional)"
          onChange={(event) => setField('floor_number', event.target.value)}
          slotProps={{ htmlInput: { max: 200, min: -10, step: 1 } }}
          type="number"
          value={values.floor_number}
        />
        <TextField
          label="Total beds"
          onChange={(event) => setField('total_beds', event.target.value)}
          required
          slotProps={{ htmlInput: { max: 32767, min: 1, step: 1 } }}
          type="number"
          value={values.total_beds}
        />
        <TextField
          label="Monthly rent per bed (₹)"
          onChange={(event) => setField('monthly_rent', event.target.value)}
          required
          slotProps={{ htmlInput: { min: 0, step: '0.01' } }}
          type="number"
          value={values.monthly_rent}
        />
        <TextField
          label="Security deposit per bed (₹)"
          onChange={(event) => setField('security_deposit', event.target.value)}
          required
          slotProps={{ htmlInput: { min: 0, step: '0.01' } }}
          type="number"
          value={values.security_deposit}
        />
        <TextField
          label="Booking deposit per bed (₹)"
          onChange={(event) => setField('booking_deposit', event.target.value)}
          required
          slotProps={{ htmlInput: { min: 0, step: '0.01' } }}
          type="number"
          value={values.booking_deposit}
        />
        <TextField
          label="Available from"
          onChange={(event) => setField('available_from', event.target.value)}
          slotProps={{ inputLabel: { shrink: true } }}
          type="date"
          value={values.available_from}
        />
        <TextField
          className="owner-room-description"
          label="Description (optional)"
          minRows={3}
          multiline
          onChange={(event) => setField('description', event.target.value)}
          value={values.description}
        />
      </div>

      <div className="owner-room-options">
        <FormControlLabel
          control={
            <Checkbox
              checked={values.has_attached_bathroom}
              onChange={(event) => setField('has_attached_bathroom', event.target.checked)}
            />
          }
          label="Attached bathroom"
        />
        <FormControlLabel
          control={
            <Checkbox
              checked={values.has_balcony}
              onChange={(event) => setField('has_balcony', event.target.checked)}
            />
          }
          label="Balcony"
        />
      </div>

      <div className="owner-room-form-actions">
        {room && onCancel && (
          <Button disabled={isSaving} onClick={onCancel} variant="text">Cancel</Button>
        )}
        <Button
          disabled={isSaving || !values.room_number.trim()}
          startIcon={<SaveRounded />}
          type="submit"
          variant="contained"
        >
          {isSaving ? 'Saving…' : room ? 'Save room changes' : 'Create room'}
        </Button>
      </div>
    </form>
  )
}
