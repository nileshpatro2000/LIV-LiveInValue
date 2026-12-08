import { ApartmentRounded, ArrowBackRounded, PlaceRounded } from '@mui/icons-material'
import { Alert, Button, Chip, CircularProgress } from '@mui/material'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link as RouterLink, Navigate, useParams } from 'react-router-dom'
import { usePageViewTracking } from '../../api/usePageViewTracking'
import { getProperty, getRoom } from '../../api/endpoints'
import { getApiErrorMessage } from '../../api/errorMapper'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import { BookingRequestDialog } from './BookingRequestDialog'
import { PhotoGallery } from './PhotoGallery'
import './discovery.css'

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

function formatLabel(value: string): string {
  return value.toLowerCase().split('_').map((part) => part[0].toUpperCase() + part.slice(1)).join(' ')
}

export function RoomDetailPage() {
  const { propertyId, roomId } = useParams()
  const { user } = useAuth()
  const [isBookingDialogOpen, setIsBookingDialogOpen] = useState(false)

  const roomQuery = useQuery({
    queryKey: ['room', roomId],
    queryFn: () => getRoom(roomId ?? ''),
    enabled: Boolean(roomId),
    retry: false,
    staleTime: 30_000,
  })

  const propertyQuery = useQuery({
    queryKey: ['property', propertyId],
    queryFn: () => getProperty(propertyId ?? ''),
    enabled: Boolean(propertyId),
    retry: false,
    staleTime: 30_000,
  })

  const room = roomQuery.data
  const property = propertyQuery.data
  const routeMismatch = Boolean(room && room.property_id !== propertyId)
  usePageViewTracking(
    property?.id,
    property?.listing_status === 'PUBLISHED' && Boolean(room && !routeMismatch),
  )

  if (!propertyId || !roomId) {
    return <Navigate to="/properties" replace />
  }

  return (
    <main className="discovery-shell room-detail-page">
      <header className="discovery-header">
        <RouterLink className="brand" to="/properties">
          <span className="brand-mark"><ApartmentRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button
          component={RouterLink}
          startIcon={<ArrowBackRounded />}
          to={user ? getRoleHomePath(user.role) : '/login'}
          variant="text"
        >
          {user ? 'Your workspace' : 'Sign in'}
        </Button>
      </header>

      <Button
        className="property-back-link"
        component={RouterLink}
        startIcon={<ArrowBackRounded />}
        to={`/properties/${encodeURIComponent(propertyId)}`}
        variant="text"
      >
        Back to rooms
      </Button>

      {(roomQuery.isPending || propertyQuery.isPending) && (
        <div className="discovery-loading" role="status">
          <CircularProgress size={28} />
          <span>Loading room details…</span>
        </div>
      )}

      {roomQuery.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void roomQuery.refetch()}>Retry</Button>}
          className="discovery-alert"
          role="alert"
          severity="error"
        >
          {getApiErrorMessage(roomQuery.error, 'We could not load this room. Please try again.')}
        </Alert>
      )}

      {!roomQuery.isError && propertyQuery.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void propertyQuery.refetch()}>Retry</Button>}
          className="discovery-alert"
          role="alert"
          severity="error"
        >
          {getApiErrorMessage(propertyQuery.error, 'We could not load the property details. Please try again.')}
        </Alert>
      )}

      {routeMismatch && (
        <Alert className="discovery-alert" role="alert" severity="error">
          This room does not belong to the selected property.
        </Alert>
      )}

      {room && property && !routeMismatch && (
        <>
          <section className="room-detail-layout" aria-labelledby="room-title">
            <PhotoGallery images={room.images} title={room.title || `Room ${room.room_number}`} />

            <div className="room-detail-summary">
              <div className="property-detail-tags">
                <Chip label={formatLabel(room.room_type)} size="small" />
                <Chip label={formatLabel(room.furnishing_status)} size="small" variant="outlined" />
              </div>
              <h1 id="room-title">{room.title || `Room ${room.room_number}`}</h1>
              <p className="room-detail-property-link">
                <PlaceRounded fontSize="small" />
                <RouterLink to={`/properties/${encodeURIComponent(property.id)}`}>
                  {property.name} · {property.locality}, {property.city}
                </RouterLink>
              </p>
              <p className="room-detail-number">
                Room {room.room_number}{room.floor_number === null ? '' : ` · Floor ${room.floor_number}`}
              </p>
              {room.description && <p className="property-detail-description">{room.description}</p>}

              <div className="room-detail-vacancy" aria-label="Bed availability">
                <div>
                  <strong>{room.available_beds}</strong>
                  <span>vacant beds</span>
                </div>
                <div>
                  <strong>{room.total_beds}</strong>
                  <span>total beds</span>
                </div>
                <div>
                  <strong>{room.occupied_beds}</strong>
                  <span>occupied</span>
                </div>
                <div>
                  <strong>{room.reserved_beds}</strong>
                  <span>reserved</span>
                </div>
              </div>

              <div className="room-detail-pricing">
                <div>
                  <span>Monthly rent / bed</span>
                  <strong>{currency.format(room.monthly_rent_paise / 100)}</strong>
                </div>
                <div>
                  <span>Booking deposit / bed</span>
                  <strong>{currency.format(room.booking_deposit_paise / 100)}</strong>
                </div>
                <div>
                  <span>Security deposit / bed</span>
                  <strong>{currency.format(room.security_deposit_paise / 100)}</strong>
                </div>
              </div>
              {room.available_from && (
                <p className="room-available-date">
                  Available from {new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(`${room.available_from}T00:00:00`))}
                </p>
              )}

              {room.available_beds > 0 && user?.role === 'TENANT' && (
                <Button
                  className="room-booking-action"
                  onClick={() => setIsBookingDialogOpen(true)}
                  variant="contained"
                >
                  Request this room
                </Button>
              )}
              {room.available_beds > 0 && !user && (
                <Button
                  className="room-booking-action"
                  component={RouterLink}
                  to="/login"
                  variant="contained"
                >
                  Sign in to request
                </Button>
              )}
              {room.available_beds === 0 && (
                <Alert severity="info">This room is currently full.</Alert>
              )}
            </div>
          </section>

          <section className="property-detail-section" aria-labelledby="room-features-title">
            <h2 id="room-features-title">Room details</h2>
            <div className="room-detail-features">
              <Chip label={room.has_attached_bathroom ? 'Attached bathroom' : 'Shared bathroom'} variant="outlined" />
              <Chip label={room.has_balcony ? 'Balcony' : 'No balcony'} variant="outlined" />
              {room.available_from && (
                <Chip
                  label={`Available ${new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(`${room.available_from}T00:00:00`))}`}
                  variant="outlined"
                />
              )}
            </div>
            {room.amenities.length > 0 && (
              <div className="property-amenities">
                {room.amenities.map((amenity) => (
                  <Chip key={amenity.id} label={amenity.name} variant="outlined" />
                ))}
              </div>
            )}
          </section>

          <section className="property-detail-section" aria-labelledby="room-property-title">
            <h2 id="room-property-title">About the property</h2>
            <p className="room-detail-property-description">
              {property.description || `${formatLabel(property.property_type)} in ${property.locality}, ${property.city}.`}
            </p>
            <p className="property-detail-address">
              {[property.address_line1, property.address_line2, property.locality, property.city, property.state, property.pincode]
                .filter(Boolean)
                .join(', ')}
            </p>
            {property.amenities.length > 0 && (
              <div className="property-amenities">
                {property.amenities.map((amenity) => (
                  <Chip key={amenity.id} label={amenity.name} variant="outlined" />
                ))}
              </div>
            )}
            <Button component={RouterLink} to={`/properties/${encodeURIComponent(property.id)}`} variant="text">
              View all rooms at {property.name}
            </Button>
          </section>

          {isBookingDialogOpen && (
            <BookingRequestDialog
              key={room.id}
              onClose={() => setIsBookingDialogOpen(false)}
              room={room}
            />
          )}
        </>
      )}
    </main>
  )
}
