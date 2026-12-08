import { StarRounded } from '@mui/icons-material'
import { Alert, Button, CircularProgress, IconButton, TextField } from '@mui/material'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../api/errorMapper'
import { createReview, getBookingReview, updateReview } from '../../api/reviews'
import type { BookingRecord, ReviewCreateRequest, ReviewRecord, ReviewUpdateRequest } from '../../api/types'
import './reviews.css'

interface ReviewValues {
  overall_rating: number
  cleanliness_rating: number | null
  food_rating: number | null
  wifi_rating: number | null
  maintenance_rating: number | null
  location_rating: number | null
  comment: string
}

const emptyValues: ReviewValues = {
  overall_rating: 0,
  cleanliness_rating: null,
  food_rating: null,
  wifi_rating: null,
  maintenance_rating: null,
  location_rating: null,
  comment: '',
}

function valuesFromReview(review: ReviewRecord): ReviewValues {
  return {
    overall_rating: review.overall_rating,
    cleanliness_rating: review.cleanliness_rating,
    food_rating: review.food_rating,
    wifi_rating: review.wifi_rating,
    maintenance_rating: review.maintenance_rating,
    location_rating: review.location_rating,
    comment: review.comment ?? '',
  }
}

const reviewEditWindowMilliseconds = 7 * 24 * 60 * 60 * 1000

function isWithinEditWindow(review: ReviewRecord): boolean {
  return Date.now() <= new Date(review.created_at).getTime() + reviewEditWindowMilliseconds
}

function reviewPayload(values: ReviewValues): ReviewUpdateRequest {
  return {
    overall_rating: values.overall_rating,
    cleanliness_rating: values.cleanliness_rating,
    food_rating: values.food_rating,
    wifi_rating: values.wifi_rating,
    maintenance_rating: values.maintenance_rating,
    location_rating: values.location_rating,
    comment: values.comment.trim() || null,
  }
}

function ReviewRatingField({
  label,
  name,
  value,
  onChange,
  required = false,
}: {
  label: string
  name: string
  value: number | null
  onChange: (value: number | null) => void
  required?: boolean
}) {
  return (
    <div className="review-rating-field" role="group" aria-label={label}>
      <span>{label}{required ? ' (required)' : ' (optional)'}</span>
      <div className="review-rating-buttons" role="group" aria-label={`${label} stars`}>
        {[1, 2, 3, 4, 5].map((rating) => (
          <IconButton
            aria-label={`${rating} star${rating === 1 ? '' : 's'}`}
            aria-pressed={value === rating}
            className={value !== null && rating <= value ? 'review-star-button is-filled' : 'review-star-button'}
            key={`${name}-${rating}`}
            onClick={() => onChange(rating)}
            size="small"
            type="button"
          >
            <StarRounded aria-hidden="true" />
          </IconButton>
        ))}
      </div>
      <small>{value ? `${value}/5` : required ? 'Select an overall rating' : 'Not rated'}</small>
    </div>
  )
}

export function TenantBookingReview({ booking }: { booking: BookingRecord }) {
  const queryClient = useQueryClient()
  const [editedValues, setEditedValues] = useState<ReviewValues | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const reviewQuery = useQuery({
    queryKey: ['booking-review', booking.id],
    queryFn: () => getBookingReview(booking.id),
    retry: false,
    refetchOnMount: 'always',
  })
  const values = editedValues ?? (reviewQuery.data ? valuesFromReview(reviewQuery.data) : emptyValues)

  const reviewMutation = useMutation({
    mutationFn: async () => {
      const payload = reviewPayload(values)
      const currentReview = reviewQuery.data
      return currentReview
        ? updateReview(currentReview.id, payload)
        : createReview({ booking_id: booking.id, ...payload } satisfies ReviewCreateRequest)
    },
    onSuccess: async (review) => {
      setEditedValues(valuesFromReview(review))
      setMessage(review.moderation_status === 'VISIBLE'
        ? 'Your review has been saved and is visible on the property page.'
        : 'Your review has been saved. It is not currently visible on the public property page.')
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['booking-review', booking.id] }),
        queryClient.invalidateQueries({ queryKey: ['property-reviews', booking.property_id] }),
      ])
    },
  })

  const existingReview = reviewQuery.data
  const editingAllowed = existingReview ? isWithinEditWindow(existingReview) : true

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setMessage(null)
    reviewMutation.mutate()
  }

  const updateValue = <K extends keyof ReviewValues>(field: K, value: ReviewValues[K]) => {
    setEditedValues((current) => ({ ...(current ?? values), [field]: value }))
  }

  return (
    <section className="booking-review-panel" aria-labelledby={`review-heading-${booking.id}`}>
      <div className="review-panel-heading">
        <div>
          <span className="review-kicker">YOUR COMPLETED STAY</span>
          <h3 id={`review-heading-${booking.id}`}>{existingReview ? 'Your review' : 'Share your experience'}</h3>
          <p>One review per completed booking. You can edit it for seven days after submission.</p>
        </div>
      </div>

      {reviewQuery.isPending && (
        <div className="review-loading" role="status"><CircularProgress size={18} /> Checking for your review…</div>
      )}
      {reviewQuery.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void reviewQuery.refetch()}>Retry</Button>}
          severity="error"
        >
          {getApiErrorMessage(reviewQuery.error, 'We could not check this booking’s review.')}
        </Alert>
      )}
      {reviewMutation.isError && (
        <Alert role="alert" severity="error">
          {getApiErrorMessage(reviewMutation.error, 'Your review could not be saved. Please try again.')}
        </Alert>
      )}
      {message && <Alert role="status" severity="success">{message}</Alert>}

      {reviewQuery.data !== undefined && !reviewQuery.isError && (
        <>
          {existingReview && (
            <div className="review-existing-summary">
              <span>
                {existingReview.moderation_status === 'VISIBLE'
                  ? 'Published'
                  : `Visibility: ${existingReview.moderation_status.toLowerCase().replaceAll('_', ' ')}`}
                {' · '}submitted {new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(existingReview.created_at))}
              </span>
            </div>
          )}
          {editingAllowed ? (
            <form className="booking-review-form" onSubmit={submit}>
              <ReviewRatingField
                label="Overall rating"
                name={`overall-${booking.id}`}
                onChange={(value) => updateValue('overall_rating', value ?? 0)}
                required
                value={values.overall_rating || null}
              />
              <div className="review-subratings">
                <ReviewRatingField label="Cleanliness" name={`cleanliness-${booking.id}`} value={values.cleanliness_rating} onChange={(value) => updateValue('cleanliness_rating', value)} />
                <ReviewRatingField label="Food" name={`food-${booking.id}`} value={values.food_rating} onChange={(value) => updateValue('food_rating', value)} />
                <ReviewRatingField label="Wi-Fi" name={`wifi-${booking.id}`} value={values.wifi_rating} onChange={(value) => updateValue('wifi_rating', value)} />
                <ReviewRatingField label="Maintenance" name={`maintenance-${booking.id}`} value={values.maintenance_rating} onChange={(value) => updateValue('maintenance_rating', value)} />
                <ReviewRatingField label="Location" name={`location-${booking.id}`} value={values.location_rating} onChange={(value) => updateValue('location_rating', value)} />
              </div>
              <TextField
                helperText={`${values.comment.length}/5000`}
                label="Comment (optional)"
                maxRows={6}
                minRows={3}
                multiline
                onChange={(event) => updateValue('comment', event.target.value)}
                slotProps={{ htmlInput: { maxLength: 5000 } }}
                value={values.comment}
              />
              <Button
                disabled={!values.overall_rating || reviewMutation.isPending}
                type="submit"
                variant="contained"
              >
                {reviewMutation.isPending
                  ? 'Saving…'
                  : existingReview ? 'Save review changes' : 'Submit review'}
              </Button>
            </form>
          ) : (
            <p className="review-readonly-note">The seven-day edit period has ended. Your saved review remains unchanged.</p>
          )}
        </>
      )}
    </section>
  )
}
