import { Alert, Button, CircularProgress, Rating } from '@mui/material'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { getApiErrorMessage } from '../../api/errorMapper'
import { getPropertyReviews } from '../../api/reviews'
import type { ReviewRecord } from '../../api/types'
import './reviews.css'

const pageSize = 10

function formatReviewDate(value: string): string {
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(value))
}

function PropertyReviewCard({ review }: { review: ReviewRecord }) {
  const subratings: Array<[string, number | null]> = [
    ['Cleanliness', review.cleanliness_rating],
    ['Food', review.food_rating],
    ['Wi-Fi', review.wifi_rating],
    ['Maintenance', review.maintenance_rating],
    ['Location', review.location_rating],
  ]

  return (
    <article className="property-review-card">
      <div className="property-review-card-heading">
        <strong>Tenant review</strong>
        <time dateTime={review.created_at}>{formatReviewDate(review.created_at)}</time>
      </div>
      <Rating
        aria-label={`Overall rating ${review.overall_rating} out of 5`}
        getLabelText={(value) => `${value} out of 5`}
        readOnly
        value={review.overall_rating}
      />
      {review.comment && <p className="property-review-comment">{review.comment}</p>}
      {subratings.some(([, value]) => value !== null) && (
        <div className="property-review-subratings" aria-label="Additional ratings">
          {subratings.filter(([, value]) => value !== null).map(([label, value]) => (
            <span key={label}>{label}: {value}/5</span>
          ))}
        </div>
      )}
    </article>
  )
}

export function PropertyReviews({ propertyId }: { propertyId: string }) {
  const [page, setPage] = useState(1)
  const query = useQuery({
    queryKey: ['property-reviews', propertyId, page],
    queryFn: () => getPropertyReviews(propertyId, page, pageSize),
    retry: false,
  })

  return (
    <section className="property-reviews-section" aria-labelledby="property-reviews-title">
      <div className="property-reviews-heading">
        <div>
          <span className="discovery-kicker">STAY EXPERIENCES</span>
          <h2 id="property-reviews-title">Tenant reviews</h2>
        </div>
        {query.data && <p>{query.data.total} {query.data.total === 1 ? 'review' : 'reviews'}</p>}
      </div>

      {query.isPending && (
        <div className="review-loading" role="status"><CircularProgress size={20} /> Loading reviews…</div>
      )}
      {query.isError && (
        <Alert
          action={<Button color="inherit" onClick={() => void query.refetch()}>Retry</Button>}
          severity="error"
        >
          {getApiErrorMessage(query.error, 'Property reviews could not be loaded. Please try again.')}
        </Alert>
      )}
      {query.data && query.data.items.length === 0 && (
        <div className="property-reviews-empty">
          No published reviews yet. Tenants can share feedback after checkout.
        </div>
      )}
      {query.data && query.data.items.length > 0 && (
        <>
          <div className="property-review-list" aria-label="Public property reviews">
            {query.data.items.map((review) => <PropertyReviewCard key={review.id} review={review} />)}
          </div>
          {query.data.total_pages > 1 && (
            <nav className="property-reviews-pagination" aria-label="Review pages">
              <Button
                disabled={page <= 1 || query.isFetching}
                onClick={() => setPage((value) => value - 1)}
                variant="outlined"
              >
                Previous
              </Button>
              <span>Page {page} of {query.data.total_pages}</span>
              <Button
                disabled={page >= query.data.total_pages || query.isFetching}
                onClick={() => setPage((value) => value + 1)}
                variant="outlined"
              >
                Next
              </Button>
            </nav>
          )}
        </>
      )}
    </section>
  )
}
