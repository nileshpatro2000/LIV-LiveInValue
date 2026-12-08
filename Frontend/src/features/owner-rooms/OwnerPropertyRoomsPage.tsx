import { AddRounded, ArrowBackRounded, ApartmentRounded, ChevronLeftRounded, ChevronRightRounded, EditRounded, HomeRounded, PublishRounded } from '@mui/icons-material'
import { Alert, Button, Chip, CircularProgress } from '@mui/material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { Link as RouterLink, Navigate, useParams } from 'react-router-dom'
import {
  createOwnerRoom,
  getOwnerProperty,
  getOwnerPropertyRooms,
  patchOwnerRoom,
  publishOwnerProperty,
  type OwnerRoom,
  type OwnerRoomCreateRequest,
} from '../../api/ownerRooms'
import type { FreshnessStatus } from '../../api/types'
import { getApiErrorMessage } from '../../api/errorMapper'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import { OwnerRoomForm } from './OwnerRoomForm'
import { RoomImageUploader } from './RoomImageUploader'
import './owner-rooms.css'

const statusLabels: Record<OwnerRoom['listing_status'], string> = {
  DRAFT: 'Draft',
  PUBLISHED: 'Published',
  INACTIVE: 'Inactive',
  ARCHIVED: 'Archived',
}

const freshnessLabels: Record<FreshnessStatus, string> = {
  FRESH: 'Fresh',
  NEEDS_UPDATE: 'Needs Update',
  STALE: 'Stale',
}

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

const roomPageSize = 100

function formatLabel(value: string): string {
  return value.toLowerCase().split('_').map((part) => part[0].toUpperCase() + part.slice(1)).join(' ')
}

function verifiedLabel(label: string, value: string | null): string {
  if (!value) {
    return `${label}: Not yet verified`
  }
  return `${label} verified ${new Intl.DateTimeFormat('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))}`
}

export function OwnerPropertyRoomsPage() {
  const { propertyId } = useParams()
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [editingRoom, setEditingRoom] = useState<OwnerRoom | null>(null)
  const [showCreateForm, setShowCreateForm] = useState(false)
  const [formInstance, setFormInstance] = useState(0)
  const [roomPage, setRoomPage] = useState(1)
  const createIdempotencyKey = useRef<string | null>(null)

  const propertyQuery = useQuery({
    queryKey: ['owner-property', propertyId],
    queryFn: () => getOwnerProperty(propertyId ?? ''),
    enabled: Boolean(propertyId && user?.role === 'OWNER'),
    retry: false,
  })
  const roomsQuery = useQuery({
    queryKey: ['owner-property-rooms', propertyId, roomPage],
    queryFn: () => getOwnerPropertyRooms(propertyId ?? '', roomPage, roomPageSize),
    enabled: Boolean(propertyId && user?.role === 'OWNER'),
    retry: false,
  })

  const refreshOwnerData = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['owner-property', propertyId] }),
      queryClient.invalidateQueries({ queryKey: ['owner-property-rooms', propertyId] }),
      queryClient.invalidateQueries({ queryKey: ['owner-properties'] }),
    ])
  }

  const saveMutation = useMutation({
    mutationFn: async ({ roomId, payload }: { roomId: string | null; payload: OwnerRoomCreateRequest }) => {
      if (roomId) {
        return patchOwnerRoom(roomId, payload)
      }
      if (!propertyId) {
        throw new Error('A property is required before creating a room.')
      }
      createIdempotencyKey.current ??= crypto.randomUUID()
      return createOwnerRoom(propertyId, payload, createIdempotencyKey.current)
    },
    onSuccess: async () => {
      createIdempotencyKey.current = null
      setEditingRoom(null)
      setShowCreateForm(false)
      setFormInstance((value) => value + 1)
      await refreshOwnerData()
    },
  })
  const publishMutation = useMutation({
    mutationFn: () => publishOwnerProperty(propertyId ?? ''),
    onSuccess: refreshOwnerData,
  })

  if (!user) {
    return <Navigate to="/login" replace />
  }
  if (user.role !== 'OWNER') {
    return <Navigate to={getRoleHomePath(user.role)} replace />
  }
  if (!propertyId) {
    return <Navigate to="/owner/properties" replace />
  }

  const rooms = roomsQuery.data?.items ?? []
  const saveError = saveMutation.isError
    ? getApiErrorMessage(saveMutation.error, 'We could not save this room. Please try again.')
    : null
  const publishError = publishMutation.isError
    ? getApiErrorMessage(publishMutation.error, 'We could not publish this property. Please try again.')
    : null
  const formVisible = showCreateForm || Boolean(editingRoom)

  const handleSaveRoom = (payload: OwnerRoomCreateRequest) => {
    saveMutation.mutate({ roomId: editingRoom?.id ?? null, payload })
  }

  return (
    <main className="owner-rooms-shell">
      <header className="owner-rooms-header">
        <RouterLink className="brand" to="/owner/dashboard">
          <span className="brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button
          component={RouterLink}
          startIcon={<ArrowBackRounded />}
          to="/owner/properties"
          variant="text"
        >
          Your properties
        </Button>
      </header>

      <section className="owner-rooms-intro">
        <div>
          <span className="owner-room-kicker">OWNER WORKSPACE</span>
          <h1>{propertyQuery.data?.name ?? 'Manage rooms'}</h1>
          <p>Manage room details, pricing, bed counts, and availability for this property.</p>
        </div>
        <div className="owner-rooms-actions">
          {propertyQuery.data && (
            <Chip
              className={`owner-room-status owner-room-status--${propertyQuery.data.listing_status.toLowerCase()}`}
              label={formatLabel(propertyQuery.data.listing_status)}
            />
          )}
          {propertyQuery.data && propertyQuery.data.listing_status !== 'PUBLISHED' && (
            <Button
              disabled={publishMutation.isPending || propertyQuery.isPending}
              onClick={() => publishMutation.mutate()}
              startIcon={publishMutation.isPending ? <CircularProgress size={16} /> : <PublishRounded />}
              variant="contained"
            >
              {publishMutation.isPending ? 'Publishing…' : 'Publish property'}
            </Button>
          )}
        </div>
      </section>

      {propertyQuery.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void propertyQuery.refetch()}>Retry</Button>}
          role="alert"
          severity="error"
        >
          {getApiErrorMessage(propertyQuery.error, 'We could not load this property. Please try again.')}
        </Alert>
      )}
      {publishError && <Alert role="alert" severity="error">{publishError}</Alert>}
      {publishMutation.isSuccess && (
        <Alert role="status" severity="success">{propertyQuery.data?.name} is published.</Alert>
      )}

      {propertyQuery.isPending && (
        <div className="owner-rooms-state" role="status">
          <CircularProgress size={26} />
          <span>Loading property details…</span>
        </div>
      )}

      {propertyQuery.data && (
        <>
          <section className="owner-rooms-section" aria-labelledby="owner-room-list-title">
            <div className="owner-rooms-section-heading">
              <div>
                <h2 id="owner-room-list-title">Rooms</h2>
                <p>Draft rooms are included in this owner view.</p>
              </div>
              {!showCreateForm && !editingRoom && (
                <Button
                  onClick={() => {
                    saveMutation.reset()
                    setShowCreateForm(true)
                  }}
                  startIcon={<AddRounded />}
                  variant="outlined"
                >
                  Add a room
                </Button>
              )}
            </div>

            {roomsQuery.isError && (
              <Alert
                action={<Button color="inherit" onClick={() => void roomsQuery.refetch()}>Retry</Button>}
                role="alert"
                severity="error"
              >
                {getApiErrorMessage(roomsQuery.error, 'We could not load this property’s rooms. Please try again.')}
              </Alert>
            )}
            {roomsQuery.isPending && (
              <div className="owner-rooms-state" role="status">
                <CircularProgress size={24} />
                <span>Loading rooms…</span>
              </div>
            )}
            {!roomsQuery.isPending && !roomsQuery.isError && rooms.length === 0 && (
              <div className="owner-rooms-empty">
                <ApartmentRounded aria-hidden="true" />
                <h3>No rooms added</h3>
                <p>Add a room and its availability before publishing this property.</p>
                {!showCreateForm && (
                  <Button onClick={() => setShowCreateForm(true)} variant="contained">Add the first room</Button>
                )}
              </div>
            )}
            {!roomsQuery.isPending && rooms.length > 0 && (
              <div className="owner-room-list">
                {rooms.map((room) => (
                  <article className="owner-room-card" key={room.id}>
                    <div className="owner-room-card-title">
                      <div>
                        <span className="owner-room-kicker">ROOM {room.room_number}</span>
                        <h3>{room.title || formatLabel(room.room_type)}</h3>
                      </div>
                      <Chip
                        className={`owner-room-status owner-room-status--${room.listing_status.toLowerCase()}`}
                        label={statusLabels[room.listing_status]}
                        size="small"
                      />
                    </div>
                    <div className="owner-room-facts">
                      <span>{formatLabel(room.room_type)} · {formatLabel(room.furnishing_status)}</span>
                      <span>{room.total_beds} total · {room.available_beds} available · {room.occupied_beds} occupied · {room.reserved_beds} reserved</span>
                      <span>{currency.format(room.monthly_rent_paise / 100)} / bed monthly</span>
                      <span>
                        {room.available_from
                          ? `Available from ${new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(`${room.available_from}T00:00:00`))}`
                          : 'Availability date not set'}
                      </span>
                    </div>
                    <div className="owner-room-freshness" aria-label={`Freshness for room ${room.room_number}`}>
                      {(['overall', 'details', 'rent', 'availability'] as const).map((dimension) => {
                        const status = room.freshness[dimension]
                        const label = dimension === 'overall'
                          ? 'Overall'
                          : dimension[0].toUpperCase() + dimension.slice(1)
                        return (
                          <Chip
                            className={`owner-freshness owner-freshness--${status.toLowerCase()}`}
                            key={dimension}
                            label={`${label}: ${freshnessLabels[status]}`}
                            size="small"
                          />
                        )
                      })}
                    </div>
                    <div className="owner-room-verification" aria-label={`Verification for room ${room.room_number}`}>
                      <span>{verifiedLabel('Room details', room.details_verified_at)}</span>
                      <span>{verifiedLabel('Rent', room.rent_verified_at)}</span>
                      <span>{verifiedLabel('Availability', room.availability_verified_at)}</span>
                    </div>
                    <RoomImageUploader room={room} onUploaded={() => void refreshOwnerData()} />
                    <Button
                      onClick={() => {
                        saveMutation.reset()
                        setShowCreateForm(false)
                        setEditingRoom(room)
                      }}
                      startIcon={<EditRounded />}
                      variant="outlined"
                    >
                      Edit room
                    </Button>
                  </article>
                ))}
              </div>
            )}
            {roomsQuery.data && roomsQuery.data.total_pages > 1 && (
              <nav className="owner-room-pagination" aria-label="Room pages">
                <Button
                  disabled={roomPage <= 1 || roomsQuery.isFetching}
                  onClick={() => setRoomPage((current) => current - 1)}
                  startIcon={<ChevronLeftRounded />}
                  variant="outlined"
                >
                  Previous
                </Button>
                <span>Page {roomsQuery.data.page} of {roomsQuery.data.total_pages}</span>
                <Button
                  disabled={roomPage >= roomsQuery.data.total_pages || roomsQuery.isFetching}
                  endIcon={<ChevronRightRounded />}
                  onClick={() => setRoomPage((current) => current + 1)}
                  variant="outlined"
                >
                  Next
                </Button>
              </nav>
            )}
          </section>

          {formVisible && (
            <section aria-label={editingRoom ? 'Edit room' : 'Create room'}>
              <OwnerRoomForm
                key={editingRoom?.id ?? `new-room-${formInstance}`}
                error={saveError}
                isSaving={saveMutation.isPending}
                onCancel={editingRoom ? () => {
                  saveMutation.reset()
                  setEditingRoom(null)
                } : undefined}
                onSubmit={handleSaveRoom}
                room={editingRoom ?? undefined}
              />
            </section>
          )}
        </>
      )}
    </main>
  )
}
