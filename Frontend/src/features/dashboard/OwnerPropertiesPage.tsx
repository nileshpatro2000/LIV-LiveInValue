import { AddRounded, ApartmentRounded, ArrowBackRounded, ChevronLeftRounded, ChevronRightRounded, HomeRounded, OpenInNewRounded } from '@mui/icons-material'
import { Alert, Button, Chip, CircularProgress } from '@mui/material'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link as RouterLink, Navigate, useLocation } from 'react-router-dom'
import { getApiErrorMessage } from '../../api/errorMapper'
import { getOwnerProperties } from '../../api/endpoints'
import type { ListingStatus } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import './owner-properties.css'

const pageSize = 12

const listingStatusLabels: Record<ListingStatus, string> = {
  DRAFT: 'Draft',
  PUBLISHED: 'Published',
  INACTIVE: 'Inactive',
  ARCHIVED: 'Archived',
}

const propertyTypeLabels: Record<string, string> = {
  PG: 'PG',
  FLAT: 'Flat',
  HOSTEL: 'Hostel',
  COLIVING: 'Coliving',
}

export function OwnerPropertiesPage() {
  const { user } = useAuth()
  const location = useLocation()
  const [page, setPage] = useState(1)
  const { data, isPending, isError, error, refetch, isFetching } = useQuery({
    queryKey: ['owner-properties', page],
    queryFn: () => getOwnerProperties(page, pageSize),
    retry: false,
  })

  if (!user) {
    return <Navigate to="/login" replace />
  }
  if (user.role !== 'OWNER') {
    return <Navigate to={getRoleHomePath(user.role)} replace />
  }

  const items = data?.items ?? []
  const locationState: unknown = location.state
  const createdPropertyName =
    typeof locationState === 'object' &&
    locationState !== null &&
    'createdPropertyName' in locationState &&
    typeof locationState.createdPropertyName === 'string'
      ? locationState.createdPropertyName
      : null

  return (
    <main className="owner-properties-shell">
      <header className="owner-properties-header">
        <RouterLink className="brand" to="/owner/dashboard">
          <span className="brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button
          component={RouterLink}
          startIcon={<ArrowBackRounded />}
          to="/owner/dashboard"
          variant="text"
        >
          Owner workspace
        </Button>
      </header>

      <section className="owner-properties-intro" aria-labelledby="owner-properties-title">
        <div>
          <span className="workspace-kicker">OWNER WORKSPACE</span>
          <h1 id="owner-properties-title">Your properties</h1>
          <p>Review your listings and their current publication status.</p>
        </div>
        <div className="owner-properties-actions">
          {data && <Chip label={`${data.total} ${data.total === 1 ? 'property' : 'properties'}`} />}
          <Button
            component={RouterLink}
            startIcon={<AddRounded />}
            to="/owner/properties/new"
            variant="contained"
          >
            Add property
          </Button>
        </div>
      </section>

      {createdPropertyName && (
        <Alert severity="success" role="status">
          {createdPropertyName} was saved as a draft. Add at least one valid room before publishing.
        </Alert>
      )}

      {isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void refetch()}>Retry</Button>}
          severity="error"
          role="alert"
        >
          {getApiErrorMessage(error, 'We could not load your properties. Please try again.')}
        </Alert>
      )}

      {isPending && (
        <div className="owner-properties-state" role="status">
          <CircularProgress size={26} />
          <span>Loading your properties…</span>
        </div>
      )}

      {!isPending && !isError && items.length === 0 && (
        <section className="owner-properties-empty">
          <span className="owner-properties-empty-icon"><ApartmentRounded /></span>
          <h2>No properties yet</h2>
          <p>Your property listings will appear here once they have been added to your account.</p>
          <Button component={RouterLink} to="/owner/properties/new" variant="contained">
            Add your first property
          </Button>
        </section>
      )}

      {!isPending && !isError && items.length > 0 && (
        <>
          <section className="owner-property-list" aria-label="Your property listings">
            {items.map((property) => (
              <article className="owner-property-card" key={property.id}>
                <div className="owner-property-icon" aria-hidden="true"><ApartmentRounded /></div>
                <div className="owner-property-copy">
                  <div className="owner-property-title-row">
                    <h2>{property.name}</h2>
                    <Chip
                      className={`owner-listing-status owner-listing-status--${property.listing_status.toLowerCase()}`}
                      label={listingStatusLabels[property.listing_status]}
                      size="small"
                    />
                  </div>
                  <p>{property.locality}, {property.city}, {property.state}</p>
                  <span>{propertyTypeLabels[property.property_type] ?? property.property_type}</span>
                </div>
                <div className="owner-property-actions">
                  <Button
                    component={RouterLink}
                    to={`/owner/properties/${encodeURIComponent(property.id)}/rooms`}
                    variant="contained"
                  >
                    Manage rooms
                  </Button>
                  <Button
                    component={RouterLink}
                    endIcon={<OpenInNewRounded />}
                    to={`/properties/${encodeURIComponent(property.id)}`}
                    variant="outlined"
                  >
                    View property
                  </Button>
                </div>
              </article>
            ))}
          </section>

          {data && data.total_pages > 1 && (
            <nav className="owner-properties-pagination" aria-label="Property pages">
              <Button
                disabled={page <= 1 || isFetching}
                onClick={() => setPage((current) => current - 1)}
                startIcon={<ChevronLeftRounded />}
                variant="outlined"
              >
                Previous
              </Button>
              <span>Page {data.page} of {data.total_pages}</span>
              <Button
                disabled={page >= data.total_pages || isFetching}
                endIcon={<ChevronRightRounded />}
                onClick={() => setPage((current) => current + 1)}
                variant="outlined"
              >
                Next
              </Button>
            </nav>
          )}
        </>
      )}
    </main>
  )
}
