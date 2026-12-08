import { ArrowBackRounded, HomeRounded } from '@mui/icons-material'
import { Alert, Button, Chip, CircularProgress, MenuItem, TextField } from '@mui/material'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link as RouterLink, Navigate } from 'react-router-dom'
import { getOwnerComplaintMetrics, getOwnerAnalyticsOverview, getOwnerPropertyHealth } from '../../api/analytics'
import { getApiErrorMessage } from '../../api/errorMapper'
import { getOwnerProperties } from '../../api/endpoints'
import type { OwnerAnalyticsOverview, OwnerPropertyHealth } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import { PropertyReviews } from '../reviews/PropertyReviews'
import './owner-insights.css'

function percent(value: number): string {
  return `${Math.round(value * 100)}%`
}

function MetricCard({ title, value, detail }: { title: string; value: string | number; detail?: string }) {
  return (
    <article className="owner-insight-metric">
      <span>{title}</span>
      <strong>{value}</strong>
      {detail && <small>{detail}</small>}
    </article>
  )
}

function OverviewMetrics({ data }: { data: OwnerAnalyticsOverview }) {
  return (
    <div className="owner-insight-grid">
      <MetricCard title="Your properties" value={data.property_count} detail={`${data.freshness.room_count} rooms tracked`} />
      <MetricCard title="Listing visits" value={data.visit_count} detail="All-time views across your properties" />
      <MetricCard title="Review score" value={data.review_summary.review_count ? `${data.review_summary.average_rating.toFixed(2)} / 5` : 'No reviews'} detail={`${data.review_summary.review_count} visible reviews`} />
      <MetricCard title="Booking conversion" value={percent(data.bookings.conversion_rate)} detail={`${data.bookings.confirmed} confirmed / ${data.bookings.requests} requests`} />
      <MetricCard title="Complaints" value={data.complaints.total} detail={`${data.complaints.open} open · ${data.complaints.in_progress} in progress`} />
      <MetricCard title="Resolution rate" value={percent(data.complaints.resolution_rate)} detail={`${data.complaints.resolved + data.complaints.user_confirmed} resolved`} />
      <MetricCard title="Room freshness" value={`${data.freshness.fresh_rooms} fresh`} detail={`${data.freshness.needs_update_rooms} need updates · ${data.freshness.stale_rooms} stale`} />
    </div>
  )
}

function PropertyHealthCard({ data }: { data: OwnerPropertyHealth }) {
  return (
    <div className="owner-property-health-grid">
      <MetricCard title="Listing visits" value={data.visit_count} detail="All-time views for this listing" />
      <MetricCard title="Rating" value={data.review_summary.review_count ? `${data.review_summary.average_rating.toFixed(2)} / 5` : 'No reviews'} detail={`${data.review_summary.review_count} reviews`} />
      <MetricCard title="Booking conversion" value={percent(data.booking_summary.conversion_rate)} detail={`${data.booking_summary.confirmed} confirmed / ${data.booking_summary.requests} requests`} />
      <MetricCard title="Complaints" value={data.complaints.total} detail={`${data.complaints.open} open · ${data.complaints.in_progress} in progress`} />
      <MetricCard title="Freshness" value={`${data.freshness.fresh_rooms} / ${data.freshness.room_count} fresh`} detail={`${data.freshness.stale_rooms} rooms stale`} />
    </div>
  )
}

export function OwnerInsightsPage() {
  const { user } = useAuth()
  const [selectedPropertyId, setSelectedPropertyId] = useState('')
  const overviewQuery = useQuery({
    queryKey: ['owner-analytics-overview'],
    queryFn: () => getOwnerAnalyticsOverview(),
    retry: false,
  })
  const propertiesQuery = useQuery({
    queryKey: ['owner-properties', 'insights'],
    queryFn: () => getOwnerProperties(1, 100),
    retry: false,
  })
  const properties = propertiesQuery.data?.items ?? []
  const activePropertyId = selectedPropertyId || properties[0]?.id || ''
  const selectedProperty = properties.find((property) => property.id === activePropertyId)
  const healthQuery = useQuery({
    queryKey: ['owner-property-health', activePropertyId],
    queryFn: () => getOwnerPropertyHealth(activePropertyId),
    enabled: Boolean(activePropertyId),
    retry: false,
  })
  const complaintMetricsQuery = useQuery({
    queryKey: ['owner-complaint-metrics', activePropertyId],
    queryFn: () => getOwnerComplaintMetrics({ propertyId: activePropertyId || undefined, page: 1, pageSize: 50 }),
    retry: false,
  })

  if (!user) return <Navigate to="/login" replace />
  if (user.role !== 'OWNER') return <Navigate to={getRoleHomePath(user.role)} replace />

  return (
    <main className="owner-insights-shell">
      <header className="owner-insights-header">
        <RouterLink className="brand" to="/owner/dashboard">
          <span className="brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button component={RouterLink} startIcon={<ArrowBackRounded />} to="/owner/dashboard" variant="text">Workspace</Button>
      </header>
      <section className="owner-insights-intro">
        <span className="workspace-kicker">OWNER WORKSPACE · ANALYTICS</span>
        <h1>Property insights</h1>
        <p>Track reviews, room freshness, booking outcomes, and complaint trends using your service data.</p>
      </section>

      <section className="owner-insights-section" aria-labelledby="owner-overview-heading">
        <div className="owner-insights-section-heading">
          <div><h2 id="owner-overview-heading">Your portfolio</h2><p>Rolling 30-day operating metrics unless otherwise noted.</p></div>
          <Button component={RouterLink} to="/owner/properties" variant="outlined">Manage properties</Button>
        </div>
        {overviewQuery.isError && <Alert action={<Button color="inherit" onClick={() => void overviewQuery.refetch()}>Retry</Button>} severity="error">{getApiErrorMessage(overviewQuery.error, 'Your overview could not be loaded.')}</Alert>}
        {overviewQuery.isPending && <div className="owner-insights-loading" role="status"><CircularProgress size={22} /> Loading portfolio insights…</div>}
        {overviewQuery.data && <OverviewMetrics data={overviewQuery.data} />}
      </section>

      <section className="owner-insights-section" aria-labelledby="property-health-heading">
        <div className="owner-insights-section-heading">
          <div><h2 id="property-health-heading">Property health</h2><p>Select one of your listings to inspect its service metrics.</p></div>
          {properties.length > 0 && (
            <TextField
              label="Property"
              onChange={(event) => setSelectedPropertyId(event.target.value)}
              select
              size="small"
              value={activePropertyId}
            >
              {properties.map((property) => <MenuItem key={property.id} value={property.id}>{property.name} · {property.city}</MenuItem>)}
            </TextField>
          )}
        </div>
        {propertiesQuery.isError && <Alert action={<Button color="inherit" onClick={() => void propertiesQuery.refetch()}>Retry</Button>} severity="error">{getApiErrorMessage(propertiesQuery.error, 'Your properties could not be loaded.')}</Alert>}
        {propertiesQuery.isPending && <div className="owner-insights-loading" role="status"><CircularProgress size={20} /> Loading properties…</div>}
        {propertiesQuery.data && properties.length === 0 && <div className="owner-insights-empty"><h3>No properties to analyze yet</h3><p>Create a listing and add rooms to start seeing property health.</p></div>}
        {selectedProperty && (
          <div className="owner-selected-property">
            <div className="owner-selected-property-heading">
              <div><h3>{selectedProperty.name}</h3><p>{selectedProperty.locality}, {selectedProperty.city} · {selectedProperty.listing_status.toLowerCase()}</p></div>
              <Chip label={selectedProperty.listing_status} size="small" variant="outlined" />
            </div>
            {healthQuery.isError && <Alert action={<Button color="inherit" onClick={() => void healthQuery.refetch()}>Retry</Button>} severity="error">{getApiErrorMessage(healthQuery.error, 'Property health could not be loaded.')}</Alert>}
            {healthQuery.isPending && <div className="owner-insights-loading"><CircularProgress size={20} /> Loading health…</div>}
            {healthQuery.data && <PropertyHealthCard data={healthQuery.data} />}
            {complaintMetricsQuery.isError && <Alert action={<Button color="inherit" onClick={() => void complaintMetricsQuery.refetch()}>Retry</Button>} severity="error">{getApiErrorMessage(complaintMetricsQuery.error, 'Complaint metrics could not be loaded.')}</Alert>}
            {complaintMetricsQuery.data && (
              <div className="owner-complaint-trends">
                <h4>Complaint trend groups</h4>
                {!complaintMetricsQuery.data.items.length
                  ? <p>No complaint groups in the last 30 days.</p>
                  : complaintMetricsQuery.data.items.map((item) => (
                    <div className="owner-complaint-trend" key={`${item.status}-${item.category}-${item.priority}`}>
                      <span>{item.category ? item.category.toLowerCase().replaceAll('_', ' ') : item.status.toLowerCase().replaceAll('_', ' ')}</span>
                      <Chip label={`${item.complaint_count} · ${item.priority.toLowerCase()}`} size="small" />
                    </div>
                  ))}
              </div>
            )}
            <PropertyReviews propertyId={activePropertyId} />
          </div>
        )}
      </section>
    </main>
  )
}
