import {
  ApartmentRounded,
  ArrowBackRounded,
  CompareArrowsRounded,
  SearchRounded,
} from '@mui/icons-material'
import {
  Alert,
  Button,
  Checkbox,
  Chip,
  CircularProgress,
  FormControlLabel,
  InputAdornment,
  TextField,
} from '@mui/material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useState, type FormEvent } from 'react'
import { Link as RouterLink, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import {
  createMatchingRun,
  getMatchingAmenities,
  getMatchingResults,
  getTenantPreferences,
  saveTenantPreferences,
  type MatchingResult,
  type TenantPreferencePayload,
  type TenantPreferences,
} from '../../api/matching'
import type { PropertyAmenity, RoomType } from '../../api/types'
import { getApiErrorMessage } from '../../api/errorMapper'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import { MatchingResultsList } from './MatchingResultsList'
import './matching.css'

const roomTypes: { value: RoomType; label: string }[] = [
  { value: 'SINGLE', label: 'Single' },
  { value: 'DOUBLE_SHARING', label: 'Double sharing' },
  { value: 'TRIPLE_SHARING', label: 'Triple sharing' },
  { value: 'FOUR_SHARING', label: 'Four sharing' },
  { value: 'PRIVATE', label: 'Private' },
  { value: 'STUDIO', label: 'Studio' },
]

interface PreferenceForm {
  city: string
  minimumBudget: string
  maximumBudget: string
  strictBudget: boolean
  locations: string
  roomTypes: RoomType[]
  amenityIds: string[]
  availableFrom: string
}

const emptyForm: PreferenceForm = {
  city: '',
  minimumBudget: '',
  maximumBudget: '',
  strictBudget: false,
  locations: '',
  roomTypes: [],
  amenityIds: [],
  availableFrom: '',
}

function isNotFound(error: unknown): boolean {
  return axios.isAxiosError(error) && error.response?.status === 404
}

function uniqueLocations(value: string): string[] {
  const seen = new Set<string>()
  return value.split(',').map((part) => part.trim()).filter((location) => {
    const key = location.toLocaleLowerCase()
    if (!location || seen.has(key)) return false
    seen.add(key)
    return true
  })
}

function formFromPreferences(preferences: TenantPreferences): PreferenceForm {
  return {
    city: preferences.city,
    minimumBudget: preferences.minimum_budget_paise === null
      ? ''
      : String(preferences.minimum_budget_paise / 100),
    maximumBudget: preferences.maximum_budget_paise === null
      ? ''
      : String(preferences.maximum_budget_paise / 100),
    strictBudget: preferences.strict_budget,
    locations: preferences.preferred_locations.join(', '),
    roomTypes: preferences.room_types,
    amenityIds: [...new Set([...preferences.required_amenity_ids, ...preferences.optional_amenity_ids])],
    availableFrom: preferences.available_from ?? '',
  }
}

function makePayload(form: PreferenceForm): TenantPreferencePayload {
  const asPaise = (value: string) => value.trim() ? Math.round(Number(value) * 100) : null
  return {
    city: form.city.trim(),
    minimum_budget_paise: asPaise(form.minimumBudget),
    maximum_budget_paise: asPaise(form.maximumBudget),
    strict_budget: form.strictBudget,
    preferred_locations: uniqueLocations(form.locations),
    room_types: form.roomTypes,
    required_amenity_ids: form.amenityIds,
    optional_amenity_ids: [],
    available_from: form.availableFrom || null,
  }
}

function preferenceError(form: PreferenceForm): string | null {
  if (!form.city.trim()) return 'Enter a city to find suitable properties.'
  const minimum = form.minimumBudget.trim() ? Number(form.minimumBudget) : null
  const maximum = form.maximumBudget.trim() ? Number(form.maximumBudget) : null
  if ([minimum, maximum].some((value) => value !== null && (!Number.isFinite(value) || value < 0))) {
    return 'Enter valid, non-negative monthly budget amounts.'
  }
  if (minimum !== null && maximum !== null && maximum < minimum) {
    return 'Maximum monthly rent must be at least the minimum.'
  }
  if (uniqueLocations(form.locations).length > 20) {
    return 'Enter no more than 20 preferred locations.'
  }
  return null
}

function AmenityFilter({
  amenity,
  form,
  onChange,
  disabled,
}: {
  amenity: PropertyAmenity
  form: PreferenceForm
  onChange: (amenityId: string) => void
  disabled: boolean
}) {
  return (
    <div className="matching-amenity-row">
      <span>{amenity.name}</span>
      <FormControlLabel
        control={
          <Checkbox
            checked={form.amenityIds.includes(amenity.id)}
            disabled={disabled}
            onChange={() => onChange(amenity.id)}
            size="small"
          />
        }
        label={`Include ${amenity.name}`}
      />
    </div>
  )
}

export function MatchingPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const runId = searchParams.get('runId')
  const queryClient = useQueryClient()
  const [formOverride, setFormOverride] = useState<PreferenceForm | null>(null)
  const [selectedRoomIds, setSelectedRoomIds] = useState<string[]>([])
  const [validationError, setValidationError] = useState<string | null>(null)
  const [pageError, setPageError] = useState<string | null>(null)

  const preferencesQuery = useQuery({
    queryKey: ['tenant-preferences'],
    queryFn: getTenantPreferences,
    retry: false,
  })
  const amenitiesQuery = useQuery({
    queryKey: ['matching-amenities'],
    queryFn: getMatchingAmenities,
    staleTime: 60_000,
  })
  const resultsQuery = useQuery({
    queryKey: ['matching-results', runId],
    queryFn: () => getMatchingResults(runId ?? ''),
    enabled: Boolean(runId),
    retry: false,
    staleTime: 30_000,
  })
  const saveMutation = useMutation({
    mutationFn: saveTenantPreferences,
    onSuccess: (preferences) => {
      queryClient.setQueryData(['tenant-preferences'], preferences)
    },
  })
  const matchingMutation = useMutation({
    mutationFn: createMatchingRun,
  })

  const form = formOverride ?? (
    preferencesQuery.data ? formFromPreferences(preferencesQuery.data) : emptyForm
  )
  const availableAmenities = amenitiesQuery.data ?? []

  if (!user) return <Navigate to="/login" replace />
  if (user.role !== 'TENANT') return <Navigate to={getRoleHomePath(user.role)} replace />

  const handleAmenityChange = (amenityId: string) => {
    setFormOverride((currentForm) => {
      const current = currentForm ?? form
      const selected = current.amenityIds.includes(amenityId)
      return {
        ...current,
        amenityIds: selected
          ? current.amenityIds.filter((id) => id !== amenityId)
          : [...current.amenityIds, amenityId],
      }
    })
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setPageError(null)
    const formError = preferenceError(form)
    setValidationError(formError)
    if (formError) return

    try {
      const preferences = await saveMutation.mutateAsync(makePayload(form))
      const run = await matchingMutation.mutateAsync({ filters_override: null, limit: 20 })
      queryClient.setQueryData(['matching-results', run.run_id], run)
      setSearchParams({ runId: run.run_id }, { replace: true })
      setSelectedRoomIds([])
      queryClient.setQueryData(['tenant-preferences'], preferences)
    } catch (error) {
      setPageError(getApiErrorMessage(error, 'We could not run matching. Please try again.'))
    }
  }

  const toggleComparison = (result: MatchingResult) => {
    setSelectedRoomIds((current) => {
      if (current.includes(result.room_id)) return current.filter((id) => id !== result.room_id)
      if (current.length >= 3) return current
      return [...current, result.room_id]
    })
  }

  const results = resultsQuery.data?.results ?? null
  const goToComparison = () => {
    if (!runId || selectedRoomIds.length < 2) return
    const params = new URLSearchParams()
    params.set('runId', runId)
    selectedRoomIds.forEach((id) => params.append('roomId', id))
    navigate(`/tenant/matches/compare?${params.toString()}`)
  }

  const isBusy = preferencesQuery.isPending || saveMutation.isPending || matchingMutation.isPending
  const preferenceLoadError = preferencesQuery.isError && !isNotFound(preferencesQuery.error)

  return (
    <main className="discovery-shell matching-shell">
      <header className="discovery-header">
        <RouterLink className="brand" to="/tenant/dashboard">
          <span className="brand-mark"><ApartmentRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button component={RouterLink} startIcon={<ArrowBackRounded />} to="/tenant/dashboard" variant="text">
          Tenant workspace
        </Button>
      </header>

      <section className="discovery-heading" aria-labelledby="matching-title">
        <span className="discovery-kicker">PERSONALIZED DISCOVERY</span>
        <h1 id="matching-title">Find your best-fit stay.</h1>
        <p>Set your priorities, then let the matching service explain how each available room fits.</p>
      </section>

      {preferenceLoadError && (
        <Alert
          action={<Button color="inherit" onClick={() => void preferencesQuery.refetch()}>Retry</Button>}
          className="discovery-alert"
          severity="error"
          role="alert"
        >
          {getApiErrorMessage(preferencesQuery.error, 'We could not load your saved preferences.')}
        </Alert>
      )}
      {amenitiesQuery.isError && (
        <Alert severity="warning" className="discovery-alert">
          Amenity choices could not be loaded. You can still match by location, budget, room type, and date.
        </Alert>
      )}
      {pageError && <Alert severity="error" className="discovery-alert" role="alert">{pageError}</Alert>}
      {validationError && <Alert severity="warning" className="discovery-alert" role="alert">{validationError}</Alert>}
      {resultsQuery.isError && (
        <Alert severity="error" className="discovery-alert" role="alert">
          {getApiErrorMessage(resultsQuery.error, 'We could not load your previous matching results.')}
        </Alert>
      )}

      <form className="matching-preferences" onSubmit={(event) => void handleSubmit(event)}>
        <div className="matching-section-heading">
          <div>
            <span className="discovery-kicker">YOUR PREFERENCES</span>
            <h2>What matters in your next home?</h2>
          </div>
          {preferencesQuery.data && <Chip label="Saved preferences" size="small" />}
        </div>

        <div className="matching-fields-grid">
          <TextField
            required
            label="City"
            value={form.city}
            disabled={preferencesQuery.isPending}
            onChange={(event) => setFormOverride((current) => ({ ...(current ?? form), city: event.target.value }))}
            slotProps={{ htmlInput: { maxLength: 100 } }}
          />
          <TextField
            disabled={preferencesQuery.isPending}
            label="Areas to include"
            helperText="Only results in these localities are shown. Separate up to 20 with commas."
            value={form.locations}
            onChange={(event) => setFormOverride((current) => ({ ...(current ?? form), locations: event.target.value }))}
          />
          <TextField
            disabled={preferencesQuery.isPending}
            label="Minimum monthly rent"
            type="number"
            value={form.minimumBudget}
            onChange={(event) => setFormOverride((current) => ({ ...(current ?? form), minimumBudget: event.target.value }))}
            slotProps={{
              htmlInput: { min: 0, step: 1 },
              input: { startAdornment: <InputAdornment position="start">₹</InputAdornment> },
            }}
          />
          <TextField
            disabled={preferencesQuery.isPending}
            label="Maximum monthly rent"
            type="number"
            value={form.maximumBudget}
            onChange={(event) => setFormOverride((current) => ({ ...(current ?? form), maximumBudget: event.target.value }))}
            slotProps={{
              htmlInput: { min: 0, step: 1 },
              input: { startAdornment: <InputAdornment position="start">₹</InputAdornment> },
            }}
          />
          <TextField
            disabled={preferencesQuery.isPending}
            label="Move-in date"
            type="date"
            value={form.availableFrom}
            onChange={(event) => setFormOverride((current) => ({ ...(current ?? form), availableFrom: event.target.value }))}
            slotProps={{ inputLabel: { shrink: true } }}
          />
        </div>

        <FormControlLabel
          className="matching-strict-budget"
          control={
            <Checkbox
              checked={form.strictBudget}
              disabled={preferencesQuery.isPending}
              onChange={(event) => setFormOverride((current) => ({ ...(current ?? form), strictBudget: event.target.checked }))}
            />
          }
          label="Only include rooms within my budget"
        />

        <fieldset className="matching-choice-group">
          <legend>Room types to include</legend>
          <div className="matching-choice-list">
            {roomTypes.map((option) => (
              <FormControlLabel
                key={option.value}
                control={
                  <Checkbox
                    checked={form.roomTypes.includes(option.value)}
                    disabled={preferencesQuery.isPending}
                    onChange={() => setFormOverride((current) => {
                      const currentForm = current ?? form
                      return ({
                      ...currentForm,
                      roomTypes: currentForm.roomTypes.includes(option.value)
                        ? currentForm.roomTypes.filter((value) => value !== option.value)
                        : [...currentForm.roomTypes, option.value],
                    })
                    })}
                  />
                }
                label={option.label}
              />
            ))}
          </div>
        </fieldset>

        {availableAmenities.length > 0 && (
          <fieldset className="matching-choice-group">
            <legend>Amenities to include</legend>
            <p className="matching-help">Every selected amenity must be present in each result.</p>
            <div className="matching-amenities-list">
              {availableAmenities.map((amenity) => (
                <AmenityFilter
                  amenity={amenity}
                  form={form}
                  key={amenity.id}
                  onChange={handleAmenityChange}
                  disabled={preferencesQuery.isPending}
                />
              ))}
            </div>
          </fieldset>
        )}

        <Button
          className="matching-submit"
          disabled={isBusy}
          startIcon={isBusy ? <CircularProgress color="inherit" size={18} /> : <SearchRounded />}
          type="submit"
          variant="contained"
        >
          {matchingMutation.isPending ? 'Finding your matches…' : 'Save preferences & find matches'}
        </Button>
      </form>

      {results && (
        <section className="matching-results-section" aria-labelledby="matching-results-title">
          <div className="matching-section-heading">
            <div>
              <span className="discovery-kicker">MATCH RESULTS</span>
              <h2 id="matching-results-title">Rooms ranked for you</h2>
              <p>{results.length} {results.length === 1 ? 'match' : 'matches'} returned by the matching service</p>
            </div>
            <Button
              disabled={selectedRoomIds.length < 2}
              onClick={goToComparison}
              startIcon={<CompareArrowsRounded />}
              variant="outlined"
            >
              Compare selected ({selectedRoomIds.length}/3)
            </Button>
          </div>
          {results.length === 0 ? (
            <div className="discovery-empty">
              <ApartmentRounded />
              <h3>No matching rooms found</h3>
              <p>No available room matches all selected filters. Expand your areas, room types, or amenities, or adjust the move-in date and strict budget setting.</p>
            </div>
          ) : (
            <MatchingResultsList
              results={results}
              selectedRoomIds={selectedRoomIds}
              onToggle={toggleComparison}
            />
          )}
        </section>
      )}
    </main>
  )
}
