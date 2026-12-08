import { fireEvent, render, screen } from '@testing-library/react'
import { StrictMode, useState } from 'react'
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { usePageViewTracking } from './usePageViewTracking'

vi.mock('./endpoints', () => ({
  recordPageView: vi.fn().mockResolvedValue(undefined),
}))

import { recordPageView } from './endpoints'

const recordPageViewMock = vi.mocked(recordPageView)

function PortalPage() {
  const [renderCount, setRenderCount] = useState(0)
  const navigate = useNavigate()
  usePageViewTracking()
  return (
    <>
      <button onClick={() => setRenderCount((current) => current + 1)} type="button">
        Rerender {renderCount}
      </button>
      <button onClick={() => navigate('/properties/property-1')} type="button">
        Open listing
      </button>
    </>
  )
}

function ListingPage() {
  usePageViewTracking('property-1')
  return <div>Listing details</div>
}

describe('usePageViewTracking', () => {
  beforeEach(() => {
    recordPageViewMock.mockClear()
  })

  it('records each route page view once and ignores React rerenders', () => {
    render(
      <StrictMode>
        <MemoryRouter initialEntries={['/properties']}>
          <Routes>
            <Route element={<PortalPage />} path="/properties" />
            <Route element={<ListingPage />} path="/properties/:propertyId" />
          </Routes>
        </MemoryRouter>
      </StrictMode>,
    )

    expect(recordPageViewMock).toHaveBeenCalledTimes(1)
    fireEvent.click(screen.getByRole('button', { name: 'Rerender 0' }))
    expect(recordPageViewMock).toHaveBeenCalledTimes(1)

    fireEvent.click(screen.getByRole('button', { name: 'Open listing' }))
    expect(screen.getByText('Listing details')).toBeInTheDocument()
    expect(recordPageViewMock).toHaveBeenCalledTimes(2)
    expect(recordPageViewMock).toHaveBeenLastCalledWith('property-1')
  })
})
