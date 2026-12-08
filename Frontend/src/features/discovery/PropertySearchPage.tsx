import {
  ApartmentRounded,
  ArrowBackRounded,
  ChevronLeftRounded,
  ChevronRightRounded,
  CloseRounded,
  FilterListRounded,
  SearchRounded,
  StarRounded,
} from '@mui/icons-material'
import {
  Autocomplete,
  Alert,
  Button,
  Chip,
  CircularProgress,
  Drawer,
  FormControl,
  IconButton,
  InputAdornment,
  InputLabel,
  MenuItem,
  Select,
  TextField,
} from '@mui/material'
import { useState, type FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link as RouterLink } from 'react-router-dom'
import { searchProperties } from '../../api/endpoints'
import type { PropertySortOrder, RoomSearchFilters, RoomType } from '../../api/types'
import { getApiErrorMessage } from '../../api/errorMapper'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import './discovery.css'

const roomTypes: { value: RoomType; label: string }[] = [
  { value: 'SINGLE', label: 'Single' },
  { value: 'DOUBLE_SHARING', label: 'Double sharing' },
  { value: 'TRIPLE_SHARING', label: 'Triple sharing' },
  { value: 'FOUR_SHARING', label: 'Four sharing' },
  { value: 'PRIVATE', label: 'Private' },
  { value: 'STUDIO', label: 'Studio' },
]

const sortOptions: { value: PropertySortOrder; label: string }[] = [
  { value: 'freshness', label: 'Recently verified' },
  { value: 'rent_asc', label: 'Rent: low to high' },
  { value: 'rent_desc', label: 'Rent: high to low' },
  { value: 'rating_desc', label: 'Top rated' },
]

const currency = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

function formatLabel(value: string): string {
  return value.toLowerCase().split('_').map((part) => part[0].toUpperCase() + part.slice(1)).join(' ')
}

function normalizeLocalities(values: string[]): string[] {
  const unique = new Map<string, string>()
  values.flatMap((value) => value.split(',')).forEach((value) => {
    const locality = value.trim()
    if (locality && !unique.has(locality.toLowerCase())) {
      unique.set(locality.toLowerCase(), locality)
    }
  })
  return [...unique.values()]
}

export function PropertySearchPage() {
  const { user } = useAuth()
  const [city, setCity] = useState('')
  const [localityInput, setLocalityInput] = useState('')
  const [localities, setLocalities] = useState<string[]>([])
  const [isFilterDrawerOpen, setIsFilterDrawerOpen] = useState(false)
  const [maxRentRupees, setMaxRentRupees] = useState('')
  const [roomType, setRoomType] = useState<RoomType | ''>('')
  const [sort, setSort] = useState<PropertySortOrder>('freshness')
  const [areaError, setAreaError] = useState<string | null>(null)
  const [rentError, setRentError] = useState<string | null>(null)
  const [filters, setFilters] = useState<RoomSearchFilters>({
    sort: 'freshness',
    page: 1,
    page_size: 12,
  })

  const { data, error, isError, isFetching, refetch } = useQuery({
    queryKey: ['property-search', filters],
    queryFn: () => searchProperties(filters),
    retry: false,
    staleTime: 30_000,
  })
  const activeFilterCount =
    (filters.max_rent_paise !== undefined ? 1 : 0) +
    (filters.room_type ? 1 : 0) +
    (filters.sort !== 'freshness' ? 1 : 0)

  const handleSearch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setAreaError(null)
    const submittedLocalities = normalizeLocalities([...localities, localityInput])
    if (submittedLocalities.some((area) => area.length > 120)) {
      setAreaError('Each area name must be 120 characters or fewer.')
      return
    }
    setLocalities(submittedLocalities)
    setLocalityInput('')
    setFilters((current) => ({
      ...current,
      city: city.trim() || undefined,
      localities: submittedLocalities.length ? submittedLocalities : undefined,
      page: 1,
    }))
  }

  const openFilterDrawer = () => {
    setMaxRentRupees(filters.max_rent_paise === undefined ? '' : String(filters.max_rent_paise / 100))
    setRoomType(filters.room_type ?? '')
    setSort(filters.sort)
    setRentError(null)
    setIsFilterDrawerOpen(true)
  }

  const clearDraftFilters = () => {
    setMaxRentRupees('')
    setRoomType('')
    setSort('freshness')
    setRentError(null)
  }

  const applyAdvancedFilters = () => {
    setRentError(null)
    setAreaError(null)
    const submittedLocalities = normalizeLocalities([...localities, localityInput])
    if (submittedLocalities.some((area) => area.length > 120)) {
      setAreaError('Each area name must be 120 characters or fewer.')
      setIsFilterDrawerOpen(false)
      return
    }
    const maxRent = maxRentRupees.trim() ? Number(maxRentRupees) : undefined
    if (maxRent !== undefined && (!Number.isFinite(maxRent) || maxRent < 0)) {
      setRentError('Enter a valid maximum monthly rent.')
      return
    }
    setLocalities(submittedLocalities)
    setLocalityInput('')
    setFilters((current) => ({
      ...current,
      city: city.trim() || undefined,
      localities: submittedLocalities.length ? submittedLocalities : undefined,
      max_rent_paise: maxRent === undefined ? undefined : Math.round(maxRent * 100),
      room_type: roomType || undefined,
      sort,
      page: 1,
    }))
    setIsFilterDrawerOpen(false)
  }

  const setPage = (page: number) => {
    setFilters((current) => ({ ...current, page }))
  }

  return (
    <main className="discovery-shell">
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

      <section className="discovery-heading" aria-labelledby="discovery-title">
        <span className="discovery-kicker">PROPERTY DISCOVERY</span>
        <h1 id="discovery-title">Find a place that fits your life.</h1>
        <p>Start with a city and area, compare property rent ranges, then explore room types and availability.</p>
      </section>

      <form className="discovery-primary-search" onSubmit={handleSearch}>
        <TextField
          fullWidth
          label="City"
          value={city}
          onChange={(event) => setCity(event.target.value)}
          slotProps={{ htmlInput: { maxLength: 100 } }}
        />
        <Autocomplete
          multiple
          freeSolo
          options={[...new Set(data?.items.map((property) => property.locality) ?? [])]}
          value={localities}
          inputValue={localityInput}
          filterSelectedOptions
          onInputChange={(_, value) => setLocalityInput(value)}
          onChange={(_, values) => {
            setLocalities(normalizeLocalities(values))
            setLocalityInput('')
          }}
          renderInput={(params) => (
            <TextField
              {...params}
              fullWidth
              label="Areas / localities"
              placeholder="Add an area"
              helperText={areaError}
              error={Boolean(areaError)}
            />
          )}
        />
        <Button
          className="discovery-filter-button"
          onClick={openFilterDrawer}
          startIcon={<FilterListRounded />}
          type="button"
          variant="outlined"
        >
          Filters
          {activeFilterCount > 0 && <span className="filter-count">{activeFilterCount}</span>}
        </Button>
        <Button
          className="discovery-search-button"
          disabled={isFetching}
          startIcon={isFetching ? <CircularProgress color="inherit" size={18} /> : <SearchRounded />}
          type="submit"
          variant="contained"
        >
          Search
        </Button>
      </form>

      <Drawer
        anchor="right"
        className="discovery-filter-drawer"
        onClose={() => setIsFilterDrawerOpen(false)}
        open={isFilterDrawerOpen}
      >
        <section className="filter-drawer-content" aria-labelledby="filter-drawer-title">
          <header className="filter-drawer-header">
            <div>
              <span className="discovery-kicker">REFINE YOUR SEARCH</span>
              <h2 id="filter-drawer-title">Filters</h2>
            </div>
            <IconButton aria-label="Close filters" onClick={() => setIsFilterDrawerOpen(false)}>
              <CloseRounded />
            </IconButton>
          </header>
          <div className="filter-drawer-fields">
            <TextField
              fullWidth
              label="Maximum monthly rent"
              type="number"
              value={maxRentRupees}
              onChange={(event) => setMaxRentRupees(event.target.value)}
              slotProps={{
                htmlInput: { min: 0, step: 1 },
                input: {
                  startAdornment: (
                    <InputAdornment position="start">
                      <span className="currency-prefix">₹</span>
                    </InputAdornment>
                  ),
                },
              }}
              error={Boolean(rentError)}
              helperText={rentError}
            />
            <FormControl fullWidth>
              <InputLabel id="room-type-label">Room type</InputLabel>
              <Select
                labelId="room-type-label"
                label="Room type"
                value={roomType}
                onChange={(event) => setRoomType(event.target.value as RoomType | '')}
              >
                <MenuItem value="">Any room type</MenuItem>
                {roomTypes.map((option) => (
                  <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>
                ))}
              </Select>
            </FormControl>
            <FormControl fullWidth>
              <InputLabel id="sort-label">Sort by</InputLabel>
              <Select
                labelId="sort-label"
                label="Sort by"
                value={sort}
                onChange={(event) => setSort(event.target.value as PropertySortOrder)}
              >
                {sortOptions.map((option) => (
                  <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>
                ))}
              </Select>
            </FormControl>
          </div>
          <footer className="filter-drawer-actions">
            <Button onClick={clearDraftFilters} type="button" variant="text">Clear all</Button>
            <Button
              disabled={isFetching}
              onClick={applyAdvancedFilters}
              type="button"
              variant="contained"
            >
              Apply filters
            </Button>
          </footer>
        </section>
      </Drawer>

      <div className="active-filter-chips" aria-label="Applied filters">
        {filters.max_rent_paise !== undefined && (
          <Chip label={`Up to ${currency.format(filters.max_rent_paise / 100)}`} size="small" />
        )}
        {filters.room_type && <Chip label={formatLabel(filters.room_type)} size="small" />}
        {filters.sort !== 'freshness' && (
          <Chip label={`Sort: ${sortOptions.find((option) => option.value === filters.sort)?.label}`} size="small" />
        )}
      </div>

      {isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void refetch()}>Retry</Button>}
          className="discovery-alert"
          severity="error"
          role="alert"
        >
          {getApiErrorMessage(error, 'We could not load properties. Please try again.')}
        </Alert>
      )}

      {isFetching && !data ? (
        <div className="discovery-loading" role="status">
          <CircularProgress size={28} />
          <span>Finding properties…</span>
        </div>
      ) : data ? (
        <section className="search-results" aria-labelledby="results-title" aria-busy={isFetching}>
          <div className="results-heading">
            <div>
              <h2 id="results-title">Properties to explore</h2>
              <p>{data.total} {data.total === 1 ? 'property' : 'properties'} found</p>
            </div>
            {isFetching && <CircularProgress size={20} aria-label="Updating results" />}
          </div>

          {data.items.length === 0 ? (
            <div className="discovery-empty">
              <ApartmentRounded />
              <h3>No properties match those filters yet</h3>
              <p>Try a different city or area, or adjust the room and rent filters.</p>
            </div>
          ) : (
            <div className="room-grid property-grid">
              {data.items.map((property) => (
                <article className="room-card property-listing-card" key={property.property_id}>
                  <div className="room-card-image">
                    {property.cover_image_url ? (
                      <img alt={property.property_name} loading="lazy" src={property.cover_image_url} />
                    ) : (
                      <ApartmentRounded aria-hidden="true" />
                    )}
                  </div>
                  <div className="room-card-content">
                    <div className="room-card-title">
                      <div>
                        <h3>{property.property_name}</h3>
                        <p>{property.locality}, {property.city}</p>
                      </div>
                      <span className="room-rating">
                        <StarRounded fontSize="small" />
                        {property.review_count ? property.average_rating.toFixed(1) : 'New'}
                      </span>
                    </div>
                    <div className="property-rent-range">
                      <span>Available rent range</span>
                      <strong>
                        {currency.format(property.min_rent_paise / 100)}
                        {property.min_rent_paise !== property.max_rent_paise &&
                          ` – ${currency.format(property.max_rent_paise / 100)}`}
                      </strong>
                      <small>per bed / month</small>
                    </div>
                    <div className="room-meta">
                      <Chip label={formatLabel(property.property_type)} size="small" variant="outlined" />
                      <Chip label={`${property.available_room_count} ${property.available_room_count === 1 ? 'room' : 'rooms'}`} size="small" variant="outlined" />
                      <Chip label={`${property.available_beds} ${property.available_beds === 1 ? 'bed' : 'beds'} vacant`} size="small" variant="outlined" />
                    </div>
                    <Button
                      className="room-details-link"
                      component={RouterLink}
                      endIcon={<ChevronRightRounded />}
                      to={`/properties/${encodeURIComponent(property.property_id)}`}
                      variant="contained"
                    >
                      View rooms
                    </Button>
                  </div>
                </article>
              ))}
            </div>
          )}

          {data.total_pages > 1 && (
            <nav className="results-pagination" aria-label="Search result pages">
              <Button
                disabled={data.page <= 1 || isFetching}
                onClick={() => setPage(data.page - 1)}
                startIcon={<ChevronLeftRounded />}
              >
                Previous
              </Button>
              <span>Page {data.page} of {data.total_pages}</span>
              <Button
                disabled={data.page >= data.total_pages || isFetching}
                endIcon={<ChevronRightRounded />}
                onClick={() => setPage(data.page + 1)}
              >
                Next
              </Button>
            </nav>
          )}
        </section>
      ) : null}
    </main>
  )
}
