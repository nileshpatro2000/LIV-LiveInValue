import {
  ApartmentRounded,
  CheckCircleOutlineRounded,
  ExpandMoreRounded,
  HomeRounded,
  InsightsRounded,
  LogoutRounded,
  ManageAccountsRounded,
  SupportAgentRounded,
} from '@mui/icons-material'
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
import { useState, type ReactNode } from 'react'
import { Link as RouterLink, Navigate, useNavigate } from 'react-router-dom'
import {
  getAdminComplaint,
  getAdminComplaints,
  getAdminProperties,
  getAdminUsers,
  retryAdminComplaintClassification,
  transitionAdminComplaint,
  updateAdminPropertyStatus,
  updateAdminUserStatus,
  type AdminComplaintAction,
} from '../../api/admin'
import {
  getAdminAnalyticsOverview,
  getAdminAnalyticsProperties,
  getAdminBookingCohorts,
  getAdminComplaintAnalytics,
} from '../../api/analytics'
import { getApiErrorMessage } from '../../api/errorMapper'
import type {
  AccountStatus,
  AdminAnalyticsOverview,
  AdminBookingCohort,
  AdminComplaintGroup,
  AnalyticsPeriod,
  ComplaintDetail,
  ComplaintPriority,
  ComplaintStatus,
  ListingStatus,
  PublicUser,
} from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import './admin.css'

type AdminSection = 'dashboard' | 'users' | 'properties' | 'complaints' | 'analytics'
const adminSections: Array<{ key: AdminSection; title: string; to: string; icon: ReactNode }> = [
  { key: 'dashboard', title: 'Overview', to: '/admin/dashboard', icon: <HomeRounded /> },
  { key: 'users', title: 'Users', to: '/admin/users', icon: <ManageAccountsRounded /> },
  { key: 'properties', title: 'Properties', to: '/admin/properties', icon: <ApartmentRounded /> },
  { key: 'complaints', title: 'Complaints', to: '/admin/complaints', icon: <SupportAgentRounded /> },
  { key: 'analytics', title: 'Analytics', to: '/admin/analytics', icon: <InsightsRounded /> },
]

const userStatuses: AccountStatus[] = ['ACTIVE', 'SUSPENDED', 'DEACTIVATED']
const listingStatuses: ListingStatus[] = ['DRAFT', 'PUBLISHED', 'INACTIVE', 'ARCHIVED']
const complaintStatuses: ComplaintStatus[] = ['OPEN', 'ACKNOWLEDGED', 'IN_PROGRESS', 'RESOLVED', 'USER_CONFIRMED']
const complaintPriorities: ComplaintPriority[] = ['LOW', 'MEDIUM', 'HIGH', 'URGENT']

function label(value: string | null | undefined): string {
  return value ? value.toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase()) : 'Not set'
}

function percent(value: number): string {
  return `${Math.round(value * 100)}%`
}

function dateOnly(date: Date): string {
  return date.toISOString().slice(0, 10)
}

function defaultPeriod(): AnalyticsPeriod {
  const end = new Date()
  const start = new Date(end)
  start.setDate(end.getDate() - 29)
  return { from_date: dateOnly(start), to_date: dateOnly(end) }
}

function useAdminGuard() {
  const { user } = useAuth()
  return { user, redirected: !user || user.role !== 'ADMIN' }
}

function AdminLayout({ section, title, description, children }: {
  section: AdminSection
  title: string
  description: string
  children: ReactNode
}) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [logoutError, setLogoutError] = useState<string | null>(null)
  const [signingOut, setSigningOut] = useState(false)

  if (!user) return <Navigate to="/login" replace />
  if (user.role !== 'ADMIN') return <Navigate to={getRoleHomePath(user.role)} replace />

  const signOut = async () => {
    setSigningOut(true)
    setLogoutError(null)
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch (error) {
      setLogoutError(getApiErrorMessage(error, 'We could not complete sign out. Please try again.'))
    } finally {
      setSigningOut(false)
    }
  }

  return (
    <main className="admin-shell">
      <header className="admin-topbar">
        <RouterLink className="admin-brand" to="/admin/dashboard">
          <span className="admin-brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV ADMIN</span>
        </RouterLink>
        <div className="admin-account">
          <span>{user.full_name}</span>
          <Button
            disabled={signingOut}
            onClick={() => void signOut()}
            startIcon={signingOut ? <CircularProgress size={15} /> : <LogoutRounded />}
            variant="outlined"
          >
            Sign out
          </Button>
        </div>
      </header>
      <nav className="admin-nav" aria-label="Administrator workspace">
        {adminSections.map((item) => (
          <Button
            aria-current={section === item.key ? 'page' : undefined}
            className={section === item.key ? 'is-active' : ''}
            component={RouterLink}
            key={item.key}
            startIcon={item.icon}
            to={item.to}
          >
            {item.title}
          </Button>
        ))}
      </nav>
      <header className="admin-page-heading">
        <div>
          <span className="admin-eyebrow">PLATFORM OPERATIONS</span>
          <h1>{title}</h1>
          <p>{description}</p>
        </div>
        <Chip color="success" label="Administrator access" size="small" variant="outlined" />
      </header>
      {logoutError && <Alert severity="error">{logoutError}</Alert>}
      {children}
    </main>
  )
}

function MetricCard({ title, value, detail, icon }: {
  title: string
  value: string | number
  detail?: string
  icon?: ReactNode
}) {
  return (
    <article className="admin-metric-card">
      {icon && <span className="admin-metric-icon">{icon}</span>}
      <span className="admin-metric-label">{title}</span>
      <strong>{value}</strong>
      {detail && <small>{detail}</small>}
    </article>
  )
}

function QueryError({ error, fallback, retry }: { error: unknown; fallback: string; retry: () => void }) {
  return (
    <Alert action={<Button color="inherit" onClick={retry}>Retry</Button>} role="alert" severity="error">
      {getApiErrorMessage(error, fallback)}
    </Alert>
  )
}

function MetricBar({ label: barLabel, value, max, suffix = '' }: {
  label: string
  value: number
  max: number
  suffix?: string
}) {
  const width = max > 0 ? Math.max(value > 0 ? 2 : 0, Math.min(100, (value / max) * 100)) : 0
  return (
    <div className="admin-bar-row">
      <div><span>{barLabel}</span><strong>{value}{suffix}</strong></div>
      <span className="admin-bar-track"><span style={{ width: `${width}%` }} /></span>
    </div>
  )
}

function PeriodFilter({ value, onChange, onApply }: {
  value: AnalyticsPeriod
  onChange: (value: AnalyticsPeriod) => void
  onApply: () => void
}) {
  const [maxDate] = useState(() => dateOnly(new Date()))
  return (
    <form
      className="admin-period-filter"
      onSubmit={(event) => {
        event.preventDefault()
        onApply()
      }}
    >
      <TextField
        label="From"
        onChange={(event) => onChange({ ...value, from_date: event.target.value })}
        size="small"
        slotProps={{ htmlInput: { max: maxDate, type: 'date' } }}
        value={value.from_date}
      />
      <TextField
        label="To"
        onChange={(event) => onChange({ ...value, to_date: event.target.value })}
        size="small"
        slotProps={{ htmlInput: { max: maxDate, type: 'date' } }}
        value={value.to_date}
      />
      <Button disabled={!value.from_date || !value.to_date || value.from_date > value.to_date} type="submit" variant="outlined">
        Apply period
      </Button>
    </form>
  )
}

function periodText(period: AnalyticsPeriod): string {
  return `${period.from_date} to ${period.to_date}`
}

function AdminOverviewCards({ overview }: { overview: AdminAnalyticsOverview }) {
  const { snapshot, reviews, complaints, bookings } = overview
  return (
    <>
      <div className="admin-metric-grid">
        <MetricCard title="Users" value={snapshot.user_count} detail={`${snapshot.tenant_count} tenants · ${snapshot.owner_count} owners`} />
        <MetricCard title="Published properties" value={snapshot.published_property_count} detail={`${snapshot.booking_count} total bookings`} />
        <MetricCard title="Portal page views" value={snapshot.portal_visit_count} detail="All-time total" />
        <MetricCard title="Complaints" value={snapshot.complaint_count} detail={`${complaints.open} open in selected period`} />
        <MetricCard title="Average rating" value={reviews.review_count ? `${reviews.average_rating.toFixed(2)} / 5` : 'No reviews'} detail={`${reviews.review_count} visible reviews`} />
        <MetricCard title="Booking conversion" value={percent(bookings.conversion_rate)} detail={`${bookings.confirmed} confirmed / ${bookings.requests} requests`} />
        <MetricCard title="Complaint resolution" value={percent(complaints.resolution_rate)} detail={`${complaints.resolved + complaints.user_confirmed} resolved`} />
      </div>
      <section className="admin-panel">
        <div className="admin-panel-heading">
          <div><h2>Service health snapshot</h2><p>Reporting period: {periodText(overview.period)}</p></div>
        </div>
        <div className="admin-split-grid">
          <div>
            <h3>Complaints · selected period</h3>
            <MetricBar label="Open" value={complaints.open} max={complaints.total} />
            <MetricBar label="In progress" value={complaints.in_progress} max={complaints.total} />
            <MetricBar label="Resolved" value={complaints.resolved} max={complaints.total} />
            <MetricBar label="Tenant confirmed" value={complaints.user_confirmed} max={complaints.total} />
          </div>
          <div>
            <h3>Bookings · selected period</h3>
            <MetricBar label="Requests" value={bookings.requests} max={bookings.requests} />
            <MetricBar label="Approved" value={bookings.approved} max={bookings.requests} />
            <MetricBar label="Confirmed" value={bookings.confirmed} max={bookings.requests} />
            <p className="admin-muted">
              All-time complaint resolution: {percent(overview.all_time_complaints.resolution_rate)}
              {overview.all_time_average_resolution_hours === null
                ? ''
                : ` · average ${overview.all_time_average_resolution_hours.toFixed(1)} hours`}
            </p>
          </div>
        </div>
      </section>
    </>
  )
}

export function AdminDashboardPage() {
  const guard = useAdminGuard()
  const query = useQuery({
    queryKey: ['admin-analytics-overview', 'last-30-days'],
    queryFn: () => getAdminAnalyticsOverview(),
    retry: false,
  })
  if (guard.redirected) return <Navigate to={guard.user ? getRoleHomePath(guard.user.role) : '/login'} replace />

  return (
    <AdminLayout
      description="A data-backed snapshot of platform activity and moderation work."
      section="dashboard"
      title="Platform overview"
    >
      {query.isError && <QueryError error={query.error} fallback="Platform overview could not be loaded." retry={() => void query.refetch()} />}
      {query.isPending && <div className="admin-loading" role="status"><CircularProgress size={24} /> Loading platform metrics…</div>}
      {query.data && <AdminOverviewCards overview={query.data} />}
      <section className="admin-quick-links" aria-label="Administrator tasks">
        {adminSections.slice(1).map((item) => (
          <Button component={RouterLink} key={item.key} startIcon={item.icon} to={item.to} variant="outlined">
            Manage {item.title.toLowerCase()}
          </Button>
        ))}
      </section>
    </AdminLayout>
  )
}

export function AdminUsersPage() {
  const guard = useAdminGuard()
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [role, setRole] = useState<'ALL' | PublicUser['role']>('ALL')
  const [status, setStatus] = useState<'ALL' | AccountStatus>('ALL')
  const [search, setSearch] = useState('')
  const [appliedSearch, setAppliedSearch] = useState('')
  const [targetUser, setTargetUser] = useState<PublicUser | null>(null)
  const [nextStatus, setNextStatus] = useState<AccountStatus>('SUSPENDED')
  const [reason, setReason] = useState('')
  const [actionError, setActionError] = useState<string | null>(null)
  const usersQuery = useQuery({
    queryKey: ['admin-users', page, role, status, appliedSearch],
    queryFn: () => getAdminUsers({
      page,
      pageSize: 20,
      role: role === 'ALL' ? undefined : role,
      accountStatus: status === 'ALL' ? undefined : status,
      query: appliedSearch || undefined,
    }),
    retry: false,
  })
  const updateMutation = useMutation({
    mutationFn: () => {
      if (!targetUser) throw new Error('Choose a user before changing account status.')
      return updateAdminUserStatus(targetUser.id, nextStatus, reason.trim())
    },
    onSuccess: async () => {
      setTargetUser(null)
      setReason('')
      setActionError(null)
      await queryClient.invalidateQueries({ queryKey: ['admin-users'] })
    },
    onError: (error: unknown) => setActionError(getApiErrorMessage(error, 'Account status could not be updated.')),
  })
  if (guard.redirected) return <Navigate to={guard.user ? getRoleHomePath(guard.user.role) : '/login'} replace />

  const openStatusDialog = (user: PublicUser) => {
    setTargetUser(user)
    setNextStatus(user.account_status === 'ACTIVE' ? 'SUSPENDED' : 'ACTIVE')
    setReason('')
    setActionError(null)
  }

  return (
    <AdminLayout description="Search accounts and change status with a recorded reason." section="users" title="User management">
      <form className="admin-filter-bar" onSubmit={(event) => {
        event.preventDefault()
        setPage(1)
        setAppliedSearch(search.trim())
      }}>
        <TextField label="Search name or email" onChange={(event) => setSearch(event.target.value)} size="small" value={search} />
        <TextField label="Role" onChange={(event) => { setRole(event.target.value as typeof role); setPage(1) }} select size="small" value={role}>
          <MenuItem value="ALL">All roles</MenuItem>
          <MenuItem value="TENANT">Tenant</MenuItem>
          <MenuItem value="OWNER">Owner</MenuItem>
          <MenuItem value="ADMIN">Admin</MenuItem>
        </TextField>
        <TextField label="Account status" onChange={(event) => { setStatus(event.target.value as typeof status); setPage(1) }} select size="small" value={status}>
          <MenuItem value="ALL">All statuses</MenuItem>
          {userStatuses.map((value) => <MenuItem key={value} value={value}>{label(value)}</MenuItem>)}
        </TextField>
        <Button type="submit" variant="contained">Search users</Button>
      </form>
      {usersQuery.isError && <QueryError error={usersQuery.error} fallback="Users could not be loaded." retry={() => void usersQuery.refetch()} />}
      {usersQuery.isPending && <div className="admin-loading" role="status"><CircularProgress size={22} /> Loading user accounts…</div>}
      {usersQuery.data && (
        <>
          <div className="admin-result-count">{usersQuery.data.total} accounts</div>
          {usersQuery.data.items.length === 0 ? <EmptyAdminState title="No users found" /> : (
            <section className="admin-record-list" aria-label="User accounts">
              {usersQuery.data.items.map((user) => (
                <article className="admin-record-card" key={user.id}>
                  <div className="admin-record-copy">
                    <h2>{user.full_name}</h2>
                    <p>{user.email}</p>
                    <span>{user.phone || 'No phone'} · ID {user.id}</span>
                  </div>
                  <div className="admin-record-tags">
                    <Chip label={label(user.role)} size="small" variant="outlined" />
                    <Chip color={user.account_status === 'ACTIVE' ? 'success' : 'warning'} label={label(user.account_status)} size="small" />
                  </div>
                  {user.id === guard.user?.id ? (
                    <Chip label="Current administrator" size="small" variant="outlined" />
                  ) : (
                    <Button onClick={() => openStatusDialog(user)} size="small" variant="outlined">
                      Change status
                    </Button>
                  )}
                </article>
              ))}
            </section>
          )}
          <PaginationBar page={page} pages={usersQuery.data.total_pages} onPage={setPage} />
        </>
      )}
      <Dialog onClose={() => setTargetUser(null)} open={Boolean(targetUser)}>
        <DialogTitle>Change account status</DialogTitle>
        <DialogContent className="admin-dialog-content">
          <p>{targetUser?.full_name} · {targetUser?.email}</p>
          <TextField label="New status" onChange={(event) => setNextStatus(event.target.value as AccountStatus)} select value={nextStatus}>
            {userStatuses.filter((value) => value !== targetUser?.account_status).map((value) => (
              <MenuItem key={value} value={value}>{label(value)}</MenuItem>
            ))}
          </TextField>
          <TextField
            label="Reason (required)"
            minRows={3}
            multiline
            onChange={(event) => setReason(event.target.value)}
            slotProps={{ htmlInput: { maxLength: 500 } }}
            value={reason}
          />
          {actionError && <Alert severity="error">{actionError}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setTargetUser(null)}>Cancel</Button>
          <Button disabled={reason.trim().length === 0 || updateMutation.isPending} onClick={() => updateMutation.mutate()} variant="contained">
            {updateMutation.isPending ? 'Saving…' : 'Save status'}
          </Button>
        </DialogActions>
      </Dialog>
    </AdminLayout>
  )
}

export function AdminPropertiesPage() {
  const guard = useAdminGuard()
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [city, setCity] = useState('')
  const [appliedCity, setAppliedCity] = useState('')
  const [status, setStatus] = useState<'ALL' | ListingStatus>('ALL')
  const [target, setTarget] = useState<{ id: string; name: string; current: ListingStatus } | null>(null)
  const [nextStatus, setNextStatus] = useState<ListingStatus>('INACTIVE')
  const [reason, setReason] = useState('')
  const [actionError, setActionError] = useState<string | null>(null)
  const propertiesQuery = useQuery({
    queryKey: ['admin-properties', page, appliedCity, status],
    queryFn: () => getAdminProperties({
      page,
      pageSize: 20,
      city: appliedCity || undefined,
      listingStatus: status === 'ALL' ? undefined : status,
    }),
    retry: false,
  })
  const updateMutation = useMutation({
    mutationFn: () => {
      if (!target) throw new Error('Choose a property before changing its listing status.')
      return updateAdminPropertyStatus(target.id, nextStatus, reason.trim())
    },
    onSuccess: async () => {
      setTarget(null)
      setReason('')
      setActionError(null)
      await queryClient.invalidateQueries({ queryKey: ['admin-properties'] })
      await queryClient.invalidateQueries({ queryKey: ['admin-analytics-properties'] })
    },
    onError: (error: unknown) => setActionError(getApiErrorMessage(error, 'Property listing status could not be updated.')),
  })
  if (guard.redirected) return <Navigate to={guard.user ? getRoleHomePath(guard.user.role) : '/login'} replace />

  return (
    <AdminLayout description="Review listings across the platform and record moderation decisions." section="properties" title="Property moderation">
      <form className="admin-filter-bar" onSubmit={(event) => {
        event.preventDefault()
        setPage(1)
        setAppliedCity(city.trim())
      }}>
        <TextField label="City" onChange={(event) => setCity(event.target.value)} size="small" value={city} />
        <TextField label="Listing status" onChange={(event) => { setStatus(event.target.value as typeof status); setPage(1) }} select size="small" value={status}>
          <MenuItem value="ALL">All listing statuses</MenuItem>
          {listingStatuses.map((value) => <MenuItem key={value} value={value}>{label(value)}</MenuItem>)}
        </TextField>
        <Button type="submit" variant="contained">Filter listings</Button>
      </form>
      {propertiesQuery.isError && <QueryError error={propertiesQuery.error} fallback="Properties could not be loaded." retry={() => void propertiesQuery.refetch()} />}
      {propertiesQuery.isPending && <div className="admin-loading" role="status"><CircularProgress size={22} /> Loading property listings…</div>}
      {propertiesQuery.data && (
        <>
          <div className="admin-result-count">{propertiesQuery.data.total} listings</div>
          {propertiesQuery.data.items.length === 0 ? <EmptyAdminState title="No properties found" /> : (
            <section className="admin-record-list" aria-label="Property listings">
              {propertiesQuery.data.items.map((property) => (
                <article className="admin-record-card admin-property-card" key={property.id}>
                  <div className="admin-record-copy">
                    <h2>{property.name}</h2>
                    <p>{property.locality}, {property.city}, {property.state}</p>
                    <span>{label(property.property_type)} · Owner {property.owner_id}</span>
                  </div>
                  <div className="admin-record-tags">
                    <Chip label={label(property.listing_status)} size="small" />
                    <Chip label={label(property.gender_preference)} size="small" variant="outlined" />
                  </div>
                  <Button component={RouterLink} size="small" to={`/properties/${encodeURIComponent(property.id)}`} variant="text">
                    Open listing
                  </Button>
                  <Button
                    onClick={() => {
                      setTarget({ id: property.id, name: property.name, current: property.listing_status })
                      setNextStatus(property.listing_status === 'PUBLISHED' ? 'INACTIVE' : 'PUBLISHED')
                      setReason('')
                      setActionError(null)
                    }}
                    size="small"
                    variant="outlined"
                  >
                    Moderate
                  </Button>
                </article>
              ))}
            </section>
          )}
          <PaginationBar page={page} pages={propertiesQuery.data.total_pages} onPage={setPage} />
        </>
      )}
      <Dialog onClose={() => setTarget(null)} open={Boolean(target)}>
        <DialogTitle>Moderate property listing</DialogTitle>
        <DialogContent className="admin-dialog-content">
          <p>{target?.name} · current status: {label(target?.current)}</p>
          <TextField label="New listing status" onChange={(event) => setNextStatus(event.target.value as ListingStatus)} select value={nextStatus}>
            {listingStatuses.filter((value) => value !== target?.current).map((value) => (
              <MenuItem key={value} value={value}>{label(value)}</MenuItem>
            ))}
          </TextField>
          {nextStatus === 'PUBLISHED' && (
            <Alert severity="info">Publishing runs the service’s normal listing validation and may be rejected if the listing is incomplete.</Alert>
          )}
          <TextField
            label="Moderation reason (required)"
            minRows={3}
            multiline
            onChange={(event) => setReason(event.target.value)}
            slotProps={{ htmlInput: { maxLength: 500 } }}
            value={reason}
          />
          {actionError && <Alert severity="error">{actionError}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setTarget(null)}>Cancel</Button>
          <Button disabled={reason.trim().length < 3 || updateMutation.isPending} onClick={() => updateMutation.mutate()} variant="contained">
            {updateMutation.isPending ? 'Saving…' : 'Record decision'}
          </Button>
        </DialogActions>
      </Dialog>
    </AdminLayout>
  )
}

export function AdminComplaintsPage() {
  const guard = useAdminGuard()
  const queryClient = useQueryClient()
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState<'ALL' | ComplaintStatus>('ALL')
  const [priority, setPriority] = useState<'ALL' | ComplaintPriority>('ALL')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [prompt, setPrompt] = useState<{ action: AdminComplaintAction; complaint: ComplaintDetail } | null>(null)
  const [auditReason, setAuditReason] = useState('')
  const [actionNote, setActionNote] = useState('')
  const [actionError, setActionError] = useState<string | null>(null)
  const listQuery = useQuery({
    queryKey: ['admin-complaints', page, status, priority],
    queryFn: () => getAdminComplaints({
      page,
      pageSize: 20,
      status: status === 'ALL' ? undefined : status,
      priority: priority === 'ALL' ? undefined : priority,
    }),
    retry: false,
  })
  const detailQuery = useQuery({
    queryKey: ['admin-complaint', selectedId],
    queryFn: () => getAdminComplaint(selectedId ?? ''),
    enabled: Boolean(selectedId),
    retry: false,
  })
  const transitionMutation = useMutation({
    mutationFn: () => {
      if (!prompt) throw new Error('Choose a complaint action first.')
      return transitionAdminComplaint(
        prompt.complaint.id,
        prompt.action,
        auditReason.trim(),
        actionNote.trim() || undefined,
      )
    },
    onSuccess: async (complaint) => {
      setPrompt(null)
      setAuditReason('')
      setActionNote('')
      setActionError(null)
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['admin-complaints'] }),
        queryClient.invalidateQueries({ queryKey: ['admin-complaint', complaint.id] }),
      ])
    },
    onError: (error: unknown) => setActionError(getApiErrorMessage(error, 'Complaint action could not be recorded.')),
  })
  const retryMutation = useMutation({
    mutationFn: retryAdminComplaintClassification,
    onSuccess: async (complaint) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['admin-complaints'] }),
        queryClient.invalidateQueries({ queryKey: ['admin-complaint', complaint.id] }),
      ])
    },
  })
  if (guard.redirected) return <Navigate to={guard.user ? getRoleHomePath(guard.user.role) : '/login'} replace />

  const openAction = (complaint: ComplaintDetail, action: AdminComplaintAction) => {
    setPrompt({ complaint, action })
    setAuditReason('')
    setActionNote('')
    setActionError(null)
  }

  return (
    <AdminLayout description="Inspect complaints platform-wide and use auditable administrative lifecycle actions." section="complaints" title="Complaint oversight">
      <div className="admin-filter-bar">
        <TextField label="Status" onChange={(event) => { setStatus(event.target.value as typeof status); setPage(1) }} select size="small" value={status}>
          <MenuItem value="ALL">All statuses</MenuItem>
          {complaintStatuses.map((value) => <MenuItem key={value} value={value}>{label(value)}</MenuItem>)}
        </TextField>
        <TextField label="Priority" onChange={(event) => { setPriority(event.target.value as typeof priority); setPage(1) }} select size="small" value={priority}>
          <MenuItem value="ALL">All priorities</MenuItem>
          {complaintPriorities.map((value) => <MenuItem key={value} value={value}>{label(value)}</MenuItem>)}
        </TextField>
        {listQuery.data && <span>{listQuery.data.total} complaints</span>}
      </div>
      {listQuery.isError && <QueryError error={listQuery.error} fallback="Complaints could not be loaded." retry={() => void listQuery.refetch()} />}
      {listQuery.isPending && <div className="admin-loading" role="status"><CircularProgress size={22} /> Loading complaints…</div>}
      {listQuery.data && (
        <>
          {listQuery.data.items.length === 0 ? <EmptyAdminState title="No complaints match these filters" /> : (
            <section className="admin-complaint-list" aria-label="Platform complaints">
              {listQuery.data.items.map((complaint) => (
                <Accordion
                  className="admin-complaint-card"
                  expanded={selectedId === complaint.id}
                  key={complaint.id}
                  onChange={(_, expanded) => setSelectedId(expanded ? complaint.id : null)}
                >
                  <AccordionSummary expandIcon={<ExpandMoreRounded />}>
                    <div className="admin-complaint-summary">
                      <div><strong>{complaint.title}</strong><span>Booking {complaint.booking_id.slice(0, 8)} · {complaint.created_at.slice(0, 10)}</span></div>
                      <div className="admin-record-tags">
                        <Chip label={label(complaint.status)} size="small" />
                        <Chip label={`${label(complaint.priority)} priority`} size="small" variant="outlined" />
                      </div>
                    </div>
                  </AccordionSummary>
                  <AccordionDetails>
                    {detailQuery.isPending && selectedId === complaint.id && <div className="admin-loading"><CircularProgress size={18} /> Loading complaint…</div>}
                    {detailQuery.isError && selectedId === complaint.id && (
                      <QueryError error={detailQuery.error} fallback="Complaint details could not be loaded." retry={() => void detailQuery.refetch()} />
                    )}
                    {detailQuery.data?.id === complaint.id && (
                      <>
                        <AdminComplaintDetail
                          complaint={detailQuery.data}
                          onAction={openAction}
                          onRetry={() => retryMutation.mutate(complaint.id)}
                          retryPending={retryMutation.isPending}
                        />
                        {retryMutation.isError && selectedId === complaint.id && (
                          <QueryError
                            error={retryMutation.error}
                            fallback="Classification retry could not be started."
                            retry={() => retryMutation.mutate(complaint.id)}
                          />
                        )}
                      </>
                    )}
                  </AccordionDetails>
                </Accordion>
              ))}
            </section>
          )}
          <PaginationBar page={page} pages={listQuery.data.total_pages} onPage={setPage} />
        </>
      )}
      <Dialog onClose={() => setPrompt(null)} open={Boolean(prompt)}>
        <DialogTitle>{prompt ? `${label(prompt.action)} complaint` : 'Complaint action'}</DialogTitle>
        <DialogContent className="admin-dialog-content">
          {prompt && ['resolve', 'reopen'].includes(prompt.action) && (
            <TextField
              label={prompt.action === 'resolve' ? 'Resolution note' : 'Reopen reason'}
              minRows={3}
              multiline
              onChange={(event) => setActionNote(event.target.value)}
              required
              value={actionNote}
            />
          )}
          {prompt?.action === 'confirm' && (
            <TextField label="Tenant feedback (optional)" onChange={(event) => setActionNote(event.target.value)} value={actionNote} />
          )}
          <TextField
            label="Audit reason (required)"
            minRows={3}
            multiline
            onChange={(event) => setAuditReason(event.target.value)}
            required
            slotProps={{ htmlInput: { maxLength: 2000 } }}
            value={auditReason}
          />
          {actionError && <Alert severity="error">{actionError}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPrompt(null)}>Cancel</Button>
          <Button
            disabled={
              !auditReason.trim()
              || (prompt && ['resolve', 'reopen'].includes(prompt.action) && !actionNote.trim())
              || transitionMutation.isPending
            }
            onClick={() => transitionMutation.mutate()}
            variant="contained"
          >
            {transitionMutation.isPending ? 'Saving…' : 'Record audited action'}
          </Button>
        </DialogActions>
      </Dialog>
    </AdminLayout>
  )
}

function AdminComplaintDetail({ complaint, onAction, onRetry, retryPending }: {
  complaint: ComplaintDetail
  onAction: (complaint: ComplaintDetail, action: AdminComplaintAction) => void
  onRetry: () => void
  retryPending: boolean
}) {
  const availableActions: Partial<Record<ComplaintStatus, AdminComplaintAction[]>> = {
    OPEN: ['acknowledge'],
    ACKNOWLEDGED: ['start'],
    IN_PROGRESS: ['resolve'],
    RESOLVED: ['confirm', 'reopen'],
  }
  return (
    <div className="admin-complaint-detail">
      <p className="admin-complaint-description">{complaint.description}</p>
      <div className="admin-complaint-facts">
        <span>Tenant ID: {complaint.tenant_id}</span>
        <span>Owner ID: {complaint.owner_id}</span>
        <span>Property ID: {complaint.property_id}</span>
        <span>Classification: {label(complaint.classification.status)}</span>
        <span>Suggested category: {label(complaint.classification.predicted_category)}</span>
        <span>Suggested priority: {label(complaint.classification.predicted_priority)}</span>
      </div>
      {complaint.resolution_note && <Alert severity="info"><strong>Resolution:</strong> {complaint.resolution_note}</Alert>}
      {complaint.attachments.length > 0 && (
        <div>
          <h4>Attachments</h4>
          {complaint.attachments.map((item) => (
            <a className="admin-attachment-link" href={item.download_url} key={item.id} rel="noreferrer" target="_blank">
              {item.file_name} · private signed link
            </a>
          ))}
        </div>
      )}
      <div>
        <h4>Status history</h4>
        <ol className="admin-history-list">
          {complaint.history.map((item) => (
            <li key={item.id}>
              <strong>{label(item.to_status)}</strong>
              <span>{item.created_at.slice(0, 16).replace('T', ' ')} · {label(item.actor_role)}</span>
              {item.note && <p>{item.note}</p>}
            </li>
          ))}
        </ol>
      </div>
      <div className="admin-action-row">
        {(availableActions[complaint.status] ?? []).map((action) => (
          <Button key={action} onClick={() => onAction(complaint, action)} size="small" variant="outlined">
            {label(action)}
          </Button>
        ))}
        {['PENDING', 'FAILED'].includes(complaint.classification.status) && (
          <Button disabled={retryPending} onClick={onRetry} size="small" variant="outlined">
            Retry classification
          </Button>
        )}
      </div>
    </div>
  )
}

function PaginationBar({ page, pages, onPage }: { page: number; pages: number; onPage: (page: number) => void }) {
  if (pages <= 1) return null
  return (
    <nav className="admin-pagination" aria-label="Result pages">
      <Button disabled={page <= 1} onClick={() => onPage(page - 1)} variant="outlined">Previous</Button>
      <span>Page {page} of {pages}</span>
      <Button disabled={page >= pages} onClick={() => onPage(page + 1)} variant="outlined">Next</Button>
    </nav>
  )
}

function EmptyAdminState({ title }: { title: string }) {
  return <section className="admin-empty"><CheckCircleOutlineRounded /><h2>{title}</h2><p>Try changing the filters or check again later.</p></section>
}

export function AdminAnalyticsPage() {
  const guard = useAdminGuard()
  const [period, setPeriod] = useState(defaultPeriod)
  const [appliedPeriod, setAppliedPeriod] = useState(defaultPeriod)
  const [groupBy, setGroupBy] = useState<'category' | 'priority' | 'status'>('category')
  const overviewQuery = useQuery({
    queryKey: ['admin-analytics-overview', appliedPeriod],
    queryFn: () => getAdminAnalyticsOverview({ fromDate: appliedPeriod.from_date, toDate: appliedPeriod.to_date }),
    retry: false,
  })
  const propertiesQuery = useQuery({
    queryKey: ['admin-analytics-properties', 1],
    queryFn: () => getAdminAnalyticsProperties({ page: 1, pageSize: 20 }),
    retry: false,
  })
  const complaintsQuery = useQuery({
    queryKey: ['admin-complaint-analytics', groupBy, appliedPeriod],
    queryFn: () => getAdminComplaintAnalytics(groupBy, {
      fromDate: appliedPeriod.from_date,
      toDate: appliedPeriod.to_date,
      page: 1,
      pageSize: 50,
    }),
    retry: false,
  })
  const bookingsQuery = useQuery({
    queryKey: ['admin-booking-cohorts', appliedPeriod],
    queryFn: () => getAdminBookingCohorts({
      fromDate: appliedPeriod.from_date,
      toDate: appliedPeriod.to_date,
      page: 1,
      pageSize: 20,
    }),
    retry: false,
  })
  if (guard.redirected) return <Navigate to={guard.user ? getRoleHomePath(guard.user.role) : '/login'} replace />

  return (
    <AdminLayout description="Platform-level complaints, booking conversion, property health, and review measures." section="analytics" title="Platform analytics">
      <PeriodFilter value={period} onChange={setPeriod} onApply={() => setAppliedPeriod(period)} />
      {overviewQuery.isError && <QueryError error={overviewQuery.error} fallback="Analytics overview could not be loaded." retry={() => void overviewQuery.refetch()} />}
      {overviewQuery.isPending && <div className="admin-loading" role="status"><CircularProgress size={22} /> Loading analytics…</div>}
      {overviewQuery.data && <AdminOverviewCards overview={overviewQuery.data} />}

      <section className="admin-panel">
        <div className="admin-panel-heading">
          <div><h2>Complaint distribution</h2><p>Counts grouped by the selected dimension.</p></div>
          <TextField label="Group by" onChange={(event) => setGroupBy(event.target.value as typeof groupBy)} select size="small" value={groupBy}>
            <MenuItem value="category">Category</MenuItem>
            <MenuItem value="priority">Priority</MenuItem>
            <MenuItem value="status">Status</MenuItem>
          </TextField>
        </div>
        {complaintsQuery.isError && <QueryError error={complaintsQuery.error} fallback="Complaint analytics could not be loaded." retry={() => void complaintsQuery.refetch()} />}
        {complaintsQuery.isPending && <div className="admin-loading"><CircularProgress size={18} /> Loading groups…</div>}
        {complaintsQuery.data && <AnalyticsGroupList items={complaintsQuery.data.items} />}
      </section>

      <section className="admin-panel">
        <div className="admin-panel-heading"><div><h2>Booking cohorts</h2><p>Requests by date and their approval/confirmation conversion.</p></div></div>
        {bookingsQuery.isError && <QueryError error={bookingsQuery.error} fallback="Booking analytics could not be loaded." retry={() => void bookingsQuery.refetch()} />}
        {bookingsQuery.isPending && <div className="admin-loading"><CircularProgress size={18} /> Loading cohorts…</div>}
        {bookingsQuery.data && <BookingCohortList items={bookingsQuery.data.items} />}
      </section>

      <section className="admin-panel">
        <div className="admin-panel-heading"><div><h2>Property health sample</h2><p>Showing up to 20 platform properties from analytics.</p></div></div>
        {propertiesQuery.isError && <QueryError error={propertiesQuery.error} fallback="Property analytics could not be loaded." retry={() => void propertiesQuery.refetch()} />}
        {propertiesQuery.isPending && <div className="admin-loading"><CircularProgress size={18} /> Loading property health…</div>}
        {propertiesQuery.data && <AdminAnalyticsPropertyList items={propertiesQuery.data.items} />}
      </section>
    </AdminLayout>
  )
}

function AnalyticsGroupList({ items }: { items: AdminComplaintGroup[] }) {
  if (!items.length) return <p className="admin-muted">No complaint observations in this period.</p>
  const max = Math.max(...items.map((item) => item.complaint_count))
  return <div className="admin-bar-list">{items.map((item) => <MetricBar key={item.value ?? 'unclassified'} label={label(item.value)} value={item.complaint_count} max={max} />)}</div>
}

function BookingCohortList({ items }: { items: AdminBookingCohort[] }) {
  if (!items.length) return <p className="admin-muted">No booking requests in this period.</p>
  return (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead><tr><th>Date</th><th>Requests</th><th>Approved</th><th>Confirmed</th><th>Conversion</th></tr></thead>
        <tbody>{items.map((item) => (
          <tr key={item.cohort_date}>
            <td>{item.cohort_date}</td><td>{item.requests}</td><td>{item.approved}</td><td>{item.confirmed}</td><td>{percent(item.conversion_rate)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function AdminAnalyticsPropertyList({ items }: { items: Array<{
  property_id: string
  owner_id: string
  name: string
  city: string
  listing_status: ListingStatus
  review_summary: { average_rating: number; review_count: number }
  complaint_count: number
  room_count: number
  visit_count: number
  freshness: { fresh_rooms: number; needs_update_rooms: number; stale_rooms: number; room_count: number }
}> }) {
  if (!items.length) return <p className="admin-muted">No property health results available.</p>
  return (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead><tr><th>Property</th><th>Status</th><th>Rooms</th><th>Visits</th><th>Rating</th><th>Complaints</th><th>Stale rooms</th></tr></thead>
        <tbody>{items.map((item) => (
          <tr key={item.property_id}>
            <td><strong>{item.name}</strong><small>{item.city} · owner {item.owner_id.slice(0, 8)}</small></td>
            <td>{label(item.listing_status)}</td><td>{item.room_count}</td><td>{item.visit_count}</td>
            <td>{item.review_summary.review_count ? `${item.review_summary.average_rating.toFixed(1)} (${item.review_summary.review_count})` : 'No reviews'}</td>
            <td>{item.complaint_count}</td><td>{item.freshness.stale_rooms} / {item.freshness.room_count}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}
