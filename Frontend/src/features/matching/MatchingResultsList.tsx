import { ApartmentRounded, PlaceRounded, StarRounded } from '@mui/icons-material'
import { Button, Checkbox, Chip, FormControlLabel } from '@mui/material'
import { Link as RouterLink } from 'react-router-dom'
import type { MatchingResult } from '../../api/matching'
import { formatMatchingLabel, formatMatchingRent } from './matchingUtils'

const scoreLabels: Record<string, string> = {
  budget: 'Budget',
  location: 'Location',
  room_type: 'Room type',
  amenities: 'Amenities',
  availability: 'Move-in date',
  rating: 'Rating',
  freshness: 'Listing freshness',
}

export function MatchingResultsList({
  results,
  selectedRoomIds,
  onToggle,
}: {
  results: MatchingResult[]
  selectedRoomIds: string[]
  onToggle: (result: MatchingResult) => void
}) {
  return (
    <div className="matching-results-list">
      {results.map((result) => {
        const selected = selectedRoomIds.includes(result.room_id)
        const anotherRoomFromPropertySelected = results.some(
          (other) => other.property_id === result.property_id &&
            selectedRoomIds.includes(other.room_id) &&
            other.room_id !== result.room_id,
        )
        return (
          <article className="matching-result-card" key={result.room_id}>
            <div className="matching-result-topline">
              <span className="matching-rank">#{result.rank} match</span>
              <span className="matching-score" aria-label={`${result.total_score} percent match`}>
                {result.total_score.toFixed(2)}%
              </span>
            </div>
            <div className="matching-result-title">
              <div className="matching-result-icon"><ApartmentRounded aria-hidden="true" /></div>
              <div>
                <h3>{result.property_name}</h3>
                <p>{result.locality}, {result.city}</p>
              </div>
              <span className="room-rating">
                <StarRounded fontSize="small" />
                {result.review_count ? result.average_rating.toFixed(1) : 'New'}
              </span>
            </div>
            <div className="room-meta">
              <Chip label={formatMatchingLabel(result.property_type)} size="small" variant="outlined" />
              <Chip label={`${formatMatchingLabel(result.room_type)} · Room ${result.room_number}`} size="small" variant="outlined" />
              <Chip label={`${result.available_beds} ${result.available_beds === 1 ? 'bed' : 'beds'} vacant`} size="small" variant="outlined" />
              <Chip label={formatMatchingLabel(result.freshness.overall)} size="small" variant="outlined" />
            </div>
            <div className="matching-result-price">
              <strong>{formatMatchingRent(result.monthly_rent_paise)}</strong>
              <span>per bed / month</span>
            </div>
            {result.amenities.length > 0 && (
              <div className="room-amenities" aria-label="Available amenities">
                {result.amenities.map((amenity) => (
                  amenity.name && <span key={amenity.id}>{amenity.name}</span>
                ))}
              </div>
            )}
            <div className="matching-score-breakdown" aria-label="Match score breakdown">
              <h4>Why this match</h4>
              {Object.entries(result.component_scores).map(([key, score], index) => (
                <div className="matching-score-row" key={key}>
                  <div className="matching-score-row-heading">
                    <strong>{scoreLabels[key] ?? formatMatchingLabel(key)}</strong>
                    <span>{score.toFixed(1)}%</span>
                  </div>
                  <div
                    aria-label={`${scoreLabels[key] ?? formatMatchingLabel(key)} score: ${score}%`}
                    className="matching-score-track"
                    role="meter"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={score}
                  >
                    <span style={{ width: `${Math.min(100, Math.max(0, score))}%` }} />
                  </div>
                  {result.explanations[index] && <p>{result.explanations[index]}</p>}
                </div>
              ))}
            </div>
            <div className="matching-result-actions">
              <FormControlLabel
                control={
                  <Checkbox
                    checked={selected}
                    disabled={anotherRoomFromPropertySelected || (!selected && selectedRoomIds.length >= 3)}
                    onChange={() => onToggle(result)}
                  />
                }
                label="Compare this property"
              />
              <Button
                component={RouterLink}
                startIcon={<PlaceRounded />}
                to={`/properties/${encodeURIComponent(result.property_id)}`}
                variant="text"
              >
                Property details
              </Button>
            </div>
          </article>
        )
      })}
    </div>
  )
}
