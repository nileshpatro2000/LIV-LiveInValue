import { ApartmentRounded, ArrowBackRounded } from '@mui/icons-material'
import { Alert, Button, Chip, CircularProgress } from '@mui/material'
import { useQuery } from '@tanstack/react-query'
import { Link as RouterLink, Navigate, useSearchParams } from 'react-router-dom'
import { getMatchingResults, type MatchingResult } from '../../api/matching'
import { formatMatchingLabel, formatMatchingRent } from './matchingUtils'
import { getApiErrorMessage } from '../../api/errorMapper'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import './matching.css'

function ComparisonValue({ result, field }: { result: MatchingResult; field: string }) {
  switch (field) {
    case 'match':
      return <strong className="comparison-match-score">{result.total_score.toFixed(2)}%</strong>
    case 'room':
      return `${formatMatchingLabel(result.room_type)} · ${result.room_number}`
    case 'rent':
      return formatMatchingRent(result.monthly_rent_paise)
    case 'availability':
      return result.available_from || 'Date not specified'
    case 'vacancy':
      return `${result.available_beds} ${result.available_beds === 1 ? 'bed' : 'beds'}`
    case 'rating':
      return result.review_count
        ? `${result.average_rating.toFixed(1)} / 5 (${result.review_count})`
        : 'No reviews yet'
    case 'freshness':
      return formatMatchingLabel(result.freshness.overall)
    case 'amenities':
      return result.amenities.length
        ? result.amenities.flatMap((amenity) => amenity.name ?? []).join(', ') || 'Not listed'
        : 'Not listed'
    default:
      return '—'
  }
}

const comparisonRows = [
  { key: 'match', label: 'Match score' },
  { key: 'room', label: 'Best matching room' },
  { key: 'rent', label: 'Monthly rent per bed' },
  { key: 'availability', label: 'Available from' },
  { key: 'vacancy', label: 'Vacancy' },
  { key: 'rating', label: 'Rating' },
  { key: 'freshness', label: 'Listing freshness' },
  { key: 'amenities', label: 'Amenities from listing' },
]

export function PropertyComparisonPage() {
  const { user } = useAuth()
  const [searchParams] = useSearchParams()
  const runId = searchParams.get('runId')
  const propertyResultIds = [...new Set(searchParams.getAll('roomId'))].slice(0, 3)
  const resultsQuery = useQuery({
    queryKey: ['matching-results', runId],
    queryFn: () => getMatchingResults(runId ?? ''),
    enabled: Boolean(runId && propertyResultIds.length >= 2),
    retry: false,
  })

  if (!user) return <Navigate to="/login" replace />
  if (user.role !== 'TENANT') return <Navigate to={getRoleHomePath(user.role)} replace />
  if (!runId || propertyResultIds.length < 2) return <Navigate to="/tenant/matches" replace />

  const selectedIds = new Set(propertyResultIds)
  const selectedResults = resultsQuery.data?.results.filter((result) => selectedIds.has(result.room_id)) ?? []
  const hasDistinctProperties = new Set(selectedResults.map((result) => result.property_id)).size >= 2

  return (
    <main className="discovery-shell matching-shell comparison-shell">
      <header className="discovery-header">
        <RouterLink className="brand" to="/tenant/dashboard">
          <span className="brand-mark"><ApartmentRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button
          component={RouterLink}
          startIcon={<ArrowBackRounded />}
          to={`/tenant/matches?runId=${encodeURIComponent(runId)}`}
          variant="text"
        >
          Back to matches
        </Button>
      </header>
      <section className="discovery-heading" aria-labelledby="comparison-title">
        <span className="discovery-kicker">SIDE-BY-SIDE</span>
        <h1 id="comparison-title">Compare your shortlisted properties.</h1>
        <p>Compare the best matching available room and listing details returned by your matching run.</p>
      </section>

      {resultsQuery.isPending && (
        <div className="discovery-loading" role="status">
          <CircularProgress size={26} />
          <span>Loading your selected matches…</span>
        </div>
      )}
      {resultsQuery.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void resultsQuery.refetch()}>Retry</Button>}
          className="discovery-alert"
          role="alert"
          severity="error"
        >
          {getApiErrorMessage(resultsQuery.error, 'We could not load this comparison. Please try again.')}
        </Alert>
      )}
      {resultsQuery.data && !hasDistinctProperties && (
        <Alert severity="warning" role="alert">
          These saved matches are no longer available for comparison. Run matching again to refresh them.
        </Alert>
      )}
      {hasDistinctProperties && (
        <section className="comparison-panel" aria-label="Property comparison">
          <table className="comparison-table">
            <thead>
              <tr>
                <th className="comparison-column-heading" scope="col">Property details</th>
                {selectedResults.map((result) => (
                  <th className="comparison-property-cell" key={result.room_id} scope="col">
                    <div className="comparison-property-heading">
                      <span className="comparison-property-icon"><ApartmentRounded /></span>
                      <h2>{result.property_name}</h2>
                      <p>{result.locality}, {result.city}</p>
                      <Chip label={formatMatchingLabel(result.property_type)} size="small" />
                      <Button
                        component={RouterLink}
                        to={`/properties/${encodeURIComponent(result.property_id)}`}
                        variant="text"
                      >
                        View property
                      </Button>
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {comparisonRows.map((row) => (
                <tr key={row.key}>
                  <th className="comparison-row-label" scope="row">{row.label}</th>
                  {selectedResults.map((result) => (
                    <td className="comparison-value" key={result.room_id}>
                      <ComparisonValue field={row.key} result={result} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  )
}
