import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createProperty, uploadPropertyImage } from '../../api/endpoints'
import type { PropertyDetail, PropertyImage } from '../../api/types'
import { CreatePropertyPage } from './CreatePropertyPage'

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ user: { role: 'OWNER', full_name: 'Olivia Owner', email: 'owner@example.test' } }),
}))

vi.mock('../../api/endpoints', () => ({
  createProperty: vi.fn(),
  uploadPropertyImage: vi.fn(),
}))

const createPropertyMock = vi.mocked(createProperty)
const uploadPropertyImageMock = vi.mocked(uploadPropertyImage)

const createdProperty: PropertyDetail = {
  id: 'property-1',
  owner_id: 'owner-1',
  name: 'Maple House',
  description: null,
  property_type: 'PG',
  gender_preference: 'ANY',
  address_line1: '12 Park Road',
  address_line2: null,
  locality: 'Koregaon Park',
  city: 'Pune',
  state: 'Maharashtra',
  pincode: '411001',
  latitude: null,
  longitude: null,
  rules: {},
  contact_phone: null,
  listing_status: 'DRAFT',
  details_verified_at: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  images: [],
  amenities: [],
}

const uploadedImage: PropertyImage = {
  id: 'image-1',
  storage_path: 'properties/property-1/owner-1/front.jpg',
  image_url: 'https://storage.example.test/signed/read',
  caption: null,
  display_order: 0,
  is_cover: true,
  created_at: '2026-01-01T00:00:00Z',
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/owner/properties/new']}>
        <Routes>
          <Route element={<CreatePropertyPage />} path="/owner/properties/new" />
          <Route element={<div>Property list updated</div>} path="/owner/properties" />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('CreatePropertyPage', () => {
  beforeEach(() => {
    createPropertyMock.mockReset()
    uploadPropertyImageMock.mockReset()
    createPropertyMock.mockResolvedValue(createdProperty)
    uploadPropertyImageMock.mockResolvedValue(uploadedImage)
  })

  it('creates a draft with the entered property details and offers the image step', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByRole('textbox', { name: /Property name/ }), 'Maple House')
    await user.type(screen.getByRole('textbox', { name: /Street address/ }), '12 Park Road')
    await user.type(screen.getByRole('textbox', { name: /Area \/ locality/ }), 'Koregaon Park')
    await user.type(screen.getByRole('textbox', { name: /^City/ }), 'Pune')
    await user.type(screen.getByRole('textbox', { name: /^State/ }), 'Maharashtra')
    await user.type(screen.getByRole('textbox', { name: /PIN code/ }), '411001')
    await user.click(screen.getByRole('button', { name: 'Save as draft' }))

    await waitFor(() => {
      expect(createPropertyMock).toHaveBeenCalledWith(
        {
          name: 'Maple House',
          description: null,
          property_type: 'PG',
          gender_preference: 'ANY',
          address_line1: '12 Park Road',
          address_line2: null,
          locality: 'Koregaon Park',
          city: 'Pune',
          state: 'Maharashtra',
          pincode: '411001',
          contact_phone: null,
          rules: {},
          amenity_ids: [],
        },
        expect.any(String),
      )
    })
    expect(await screen.findByRole('heading', { name: 'Property photos' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Continue later' })).toHaveAttribute(
      'href',
      '/owner/properties',
    )
  })

  it('blocks submission when required fields are missing', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.click(screen.getByRole('button', { name: 'Save as draft' }))

    expect(await screen.findByText('Enter a property name.')).toBeInTheDocument()
    expect(screen.getByText('Enter the street address.')).toBeInTheDocument()
    expect(createPropertyMock).not.toHaveBeenCalled()
  })

  it('uploads the selected image after saving the draft and displays its Storage URL', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByRole('textbox', { name: /Property name/ }), 'Maple House')
    await user.type(screen.getByRole('textbox', { name: /Street address/ }), '12 Park Road')
    await user.type(screen.getByRole('textbox', { name: /Area \/ locality/ }), 'Koregaon Park')
    await user.type(screen.getByRole('textbox', { name: /^City/ }), 'Pune')
    await user.type(screen.getByRole('textbox', { name: /^State/ }), 'Maharashtra')
    await user.type(screen.getByRole('textbox', { name: /PIN code/ }), '411001')
    const file = new File(['image'], 'front.jpg', { type: 'image/jpeg' })
    await user.upload(screen.getByLabelText('Choose property images'), file)
    await user.click(screen.getByRole('button', { name: 'Save as draft' }))
    await screen.findByRole('heading', { name: 'Maple House' })
    await user.click(screen.getByRole('button', { name: 'Upload selected images' }))

    await waitFor(() => {
      expect(uploadPropertyImageMock).toHaveBeenCalledWith('property-1', file, 0, true)
    })
    expect(await screen.findByRole('img', { name: 'Maple House' })).toHaveAttribute(
      'src',
      uploadedImage.image_url,
    )
  })

  it('shows API errors, preserves the form, and reuses the idempotency key on retry', async () => {
    const user = userEvent.setup()
    createPropertyMock.mockRejectedValueOnce(new Error('Gateway unavailable'))
    createPropertyMock.mockResolvedValue(createdProperty)
    renderPage()

    await user.type(screen.getByRole('textbox', { name: /Property name/ }), 'Maple House')
    await user.type(screen.getByRole('textbox', { name: /Street address/ }), '12 Park Road')
    await user.type(screen.getByRole('textbox', { name: /Area \/ locality/ }), 'Koregaon Park')
    await user.type(screen.getByRole('textbox', { name: /^City/ }), 'Pune')
    await user.type(screen.getByRole('textbox', { name: /^State/ }), 'Maharashtra')
    await user.type(screen.getByRole('textbox', { name: /PIN code/ }), '411001')
    await user.click(screen.getByRole('button', { name: 'Save as draft' }))

    expect(await screen.findByText('We could not save this property. Please try again.')).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: /Property name/ })).toHaveValue('Maple House')
    await user.click(screen.getByRole('button', { name: 'Save as draft' }))
    await screen.findByRole('heading', { name: 'Property photos' })

    expect(createPropertyMock.mock.calls[0][1]).toBe(createPropertyMock.mock.calls[1][1])
  })
})
