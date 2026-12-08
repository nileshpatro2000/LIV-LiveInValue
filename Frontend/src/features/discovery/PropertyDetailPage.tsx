import { ApartmentRounded, ArrowBackRounded, ChevronLeftRounded, ChevronRightRounded, PlaceRounded } from '@mui/icons-material'
import { Alert, Button, Chip, CircularProgress } from '@mui/material'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link as RouterLink, Navigate, useParams } from 'react-router-dom'
import { getProperty, getPropertyRooms } from '../../api/endpoints'
import { usePageViewTracking } from '../../api/usePageViewTracking'
import type { PropertyRoom } from '../../api/types'
import { getApiErrorMessage } from '../../api/errorMapper'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import { PropertyReviews } from '../reviews/PropertyReviews'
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

function PropertyRoomCard({ room, propertyId }: { room: PropertyRoom; propertyId: string }) {
  return (
    <article className="room-card property-room-card">
      <div className="room-card-image">
        {room.images[0] ? (
          <img alt={room.images[0].caption || `Room ${room.room_number}`} loading="lazy" src={room.images[0].image_url} />
        ) : (
          <ApartmentRounded aria-hidden="true" />
        )}
      </div>
      <div className="room-card-content">
        <div className="room-card-title">
          <div>
            <h3>{room.title || `Room ${room.room_number}`}</h3>
            <p>Room {room.room_number}{room.floor_number === null ? '' : ` · Floor ${room.floor_number}`}</p>
          </div>
          <Chip label={formatLabel(room.room_type)} size="small" variant="outlined" />
        </div>
        <div className="room-meta">
          <Chip
            label={`${room.available_beds} ${room.available_beds === 1 ? 'bed' : 'beds'} vacant`}
            size="small"
            variant="outlined"
          />
          <Chip label={formatLabel(room.furnishing_status)} size="small" variant="outlined" />
        </div>
        <div className="room-card-footer">
          <div className="room-price">
            <strong>{currency.format(room.monthly_rent_paise / 100)}</strong>
            <span>per bed / month</span>
          </div>
          <span className="room-number">
            {room.available_beds > 0 ? `${room.available_beds} available` : 'Currently full'}
          </span>
        </div>
        <Button
          className="room-details-link"
          component={RouterLink}
          endIcon={<ChevronRightRounded />}
          to={`/properties/${encodeURIComponent(propertyId)}/rooms/${encodeURIComponent(room.id)}`}
          variant="contained"
        >
          View beds and details
        </Button>
      </div>
    </article>
  )
}

export function PropertyDetailPage() {
  const { propertyId } = useParams()
  const { user } = useAuth()
  const [roomPage, setRoomPage] = useState(1)

  const propertyQuery = useQuery({
    queryKey: ['property', propertyId],
    queryFn: () => getProperty(propertyId ?? ''),
    enabled: Boolean(propertyId),
    retry: false,
    staleTime: 30_000,
  })

  const roomsQuery = useQuery({
    queryKey: ['property-available-rooms', propertyId, roomPage],
    queryFn: () => getPropertyRooms(propertyId ?? '', roomPage, 100, true),
    enabled: Boolean(propertyId),
    retry: false,
    staleTime: 30_000,
  })

  const property = propertyQuery.data
  const rooms = roomsQuery.data
  usePageViewTracking(property?.id, property?.listing_status === 'PUBLISHED')

  if (!propertyId) {
    return <Navigate to="/properties" replace />
  }

  return (
    <main className="discovery-shell property-detail-page">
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
        to="/properties"
        variant="text"
      >
        Back to properties
      </Button>

      {propertyQuery.isPending && (
        <div className="discovery-loading" role="status">
          <CircularProgress size={28} />
          <span>Loading property details…</span>
        </div>
      )}

      {propertyQuery.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void propertyQuery.refetch()}>Retry</Button>}
          className="discovery-alert"
          role="alert"
          severity="error"
        >
          {getApiErrorMessage(propertyQuery.error, 'We could not load this property. Please try again.')}
        </Alert>
      )}

      {property && (
        <>
          <section className="property-room-listing-header" aria-labelledby="property-title">
            <div className="property-detail-tags">
              <Chip label={formatLabel(property.property_type)} size="small" />
              <Chip label={`For ${formatLabel(property.gender_preference)}`} size="small" variant="outlined" />
            </div>
            <h1 id="property-title">{property.name}</h1>
            <p className="property-detail-location">
              <PlaceRounded fontSize="small" />
              {property.locality}, {property.city}, {property.state}
            </p>
            {property.description && <p className="property-detail-description">{property.description}</p>}
          </section>

          <PhotoGallery images={property.images} title={property.name} />

          <section className="property-detail-section" aria-labelledby="property-rooms-title" aria-busy={roomsQuery.isFetching}>
            <div className="results-heading">
              <div>
                <h2 id="property-rooms-title">Rooms with vacant beds</h2>
                {rooms && (
                  <p>{rooms.total} {rooms.total === 1 ? 'room' : 'rooms'} with beds available at this property</p>
                )}
              </div>
              {roomsQuery.isFetching && <CircularProgress size={20} aria-label="Updating rooms" />}
            </div>

            {roomsQuery.isPending && (
              <div className="discovery-loading" role="status">
                <CircularProgress size={24} />
                <span>Loading rooms and prices…</span>
              </div>
            )}

            {roomsQuery.isError && (
              <Alert
                action={<Button color="inherit" onClick={() => void roomsQuery.refetch()}>Retry</Button>}
                className="discovery-alert"
                role="alert"
                severity="error"
              >
                {getApiErrorMessage(roomsQuery.error, 'We could not load rooms for this property. Please try again.')}
              </Alert>
            )}

            {rooms?.items.length === 0 && (
              <div className="discovery-empty">
                <ApartmentRounded />
                <h3>No vacant beds at the moment</h3>
                <p>There are no rooms with available beds right now. Check back later.</p>
              </div>
            )}

            {rooms && rooms.items.length > 0 && (
              <>
                <div className="room-grid property-room-grid">
                  {rooms.items.map((room) => (
                    <PropertyRoomCard key={room.id} propertyId={propertyId} room={room} />
                  ))}
                </div>
                {rooms.total_pages > 1 && (
                  <nav className="results-pagination" aria-label="Property room pages">
                    <Button
                      disabled={rooms.page <= 1 || roomsQuery.isFetching}
                      onClick={() => setRoomPage(rooms.page - 1)}
                      startIcon={<ChevronLeftRounded />}
                    >
                      Previous
                    </Button>
                    <span>Page {rooms.page} of {rooms.total_pages}</span>
                    <Button
                      disabled={rooms.page >= rooms.total_pages || roomsQuery.isFetching}
                      endIcon={<ChevronRightRounded />}
                      onClick={() => setRoomPage(rooms.page + 1)}
                    >
                      Next
                    </Button>
                  </nav>
                )}
              </>
            )}
          </section>
          <PropertyReviews propertyId={propertyId} />
        </>
      )}
    </main>
  )
}
