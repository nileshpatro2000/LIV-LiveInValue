import { zodResolver } from '@hookform/resolvers/zod'
import { AddHomeRounded, ArrowBackRounded, HomeRounded } from '@mui/icons-material'
import { Alert, Button, CircularProgress, MenuItem, TextField } from '@mui/material'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { Link as RouterLink, Navigate } from 'react-router-dom'
import { createProperty, uploadPropertyImage } from '../../api/endpoints'
import { getApiErrorMessage } from '../../api/errorMapper'
import type { GenderPreference, PropertyCreateRequest, PropertyDetail, PropertyImage, PropertyType } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { getRoleHomePath } from '../../auth/roleNavigation'
import './owner-properties.css'
import { propertyCreateSchema, type PropertyCreateValues } from './propertySchemas'
import './property-form.css'

const propertyTypes: { value: PropertyType; label: string }[] = [
  { value: 'PG', label: 'PG' },
  { value: 'FLAT', label: 'Flat' },
  { value: 'HOSTEL', label: 'Hostel' },
  { value: 'COLIVING', label: 'Coliving' },
]

const genderPreferences: { value: GenderPreference; label: string }[] = [
  { value: 'ANY', label: 'Any' },
  { value: 'MALE', label: 'Men only' },
  { value: 'FEMALE', label: 'Women only' },
]

export function CreatePropertyPage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [requestError, setRequestError] = useState<string | null>(null)
  const [createdProperty, setCreatedProperty] = useState<PropertyDetail | null>(null)
  const [selectedImages, setSelectedImages] = useState<File[]>([])
  const [uploadedImages, setUploadedImages] = useState<PropertyImage[]>([])
  const [uploadedFileCount, setUploadedFileCount] = useState(0)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [isUploadingImages, setIsUploadingImages] = useState(false)
  const [idempotencyKeys, setIdempotencyKeys] = useState<Record<string, string>>({})
  const form = useForm<PropertyCreateValues>({
    resolver: zodResolver(propertyCreateSchema),
    defaultValues: {
      name: '',
      description: '',
      property_type: 'PG',
      gender_preference: 'ANY',
      address_line1: '',
      address_line2: '',
      locality: '',
      city: '',
      state: '',
      pincode: '',
      contact_phone: '',
    },
  })
  const createMutation = useMutation({
    mutationFn: ({ payload, key }: { payload: PropertyCreateRequest; key: string }) =>
      createProperty(payload, key),
    onSuccess: async (property) => {
      await queryClient.invalidateQueries({ queryKey: ['owner-properties'] })
      setCreatedProperty(property)
    },
    onError: (error) => {
      setRequestError(getApiErrorMessage(error, 'We could not save this property. Please try again.'))
    },
  })

  if (!user) {
    return <Navigate to="/login" replace />
  }
  if (user.role !== 'OWNER') {
    return <Navigate to={getRoleHomePath(user.role)} replace />
  }

  const handleCreateProperty = (values: PropertyCreateValues) => {
    setRequestError(null)
    const payload: PropertyCreateRequest = {
      ...values,
      description: values.description.trim() || null,
      address_line2: values.address_line2.trim() || null,
      contact_phone: values.contact_phone.trim() || null,
      rules: {},
      amenity_ids: [],
    }
    const fingerprint = JSON.stringify(payload)
    let key = idempotencyKeys[fingerprint]
    if (!key) {
      key = crypto.randomUUID()
      const newKey = key
      setIdempotencyKeys((current) => current[fingerprint]
        ? current
        : { ...current, [fingerprint]: newKey })
    }
    createMutation.mutate({ payload, key })
  }
  const submit = form.handleSubmit(handleCreateProperty)

  const handleSelectImages = (files: FileList | null) => {
    setSelectedImages(files ? Array.from(files) : [])
    setUploadedFileCount(0)
    setUploadError(null)
  }

  const handleUploadImages = async () => {
    if (!createdProperty || isUploadingImages || uploadedFileCount >= selectedImages.length) {
      return
    }

    setUploadError(null)
    setIsUploadingImages(true)
    let displayOrder = uploadedImages.length
    let isCover = uploadedImages.length === 0
    try {
      for (let index = uploadedFileCount; index < selectedImages.length; index += 1) {
        const image = await uploadPropertyImage(
          createdProperty.id,
          selectedImages[index],
          displayOrder,
          isCover,
        )
        setUploadedImages((current) => [...current, image])
        setUploadedFileCount(index + 1)
        displayOrder += 1
        isCover = false
      }
    } catch (error) {
      setUploadError(getApiErrorMessage(error, 'We could not upload this image. Please try again.'))
    } finally {
      setIsUploadingImages(false)
    }
  }

  if (createdProperty) {
    return (
      <main className="owner-properties-shell">
        <header className="owner-properties-header">
          <RouterLink className="brand" to="/owner/dashboard">
            <span className="brand-mark"><HomeRounded fontSize="small" /></span>
            <span>LIV</span>
          </RouterLink>
          <Button
            component={RouterLink}
            startIcon={<ArrowBackRounded />}
            to="/owner/properties"
            variant="text"
          >
            Your properties
          </Button>
        </header>
        <section className="property-form-intro">
          <span className="workspace-kicker">DRAFT SAVED</span>
          <h1>{createdProperty.name}</h1>
          <p>Upload property photos now, or continue later from your property list.</p>
        </section>
        <section className="property-image-step" aria-labelledby="property-image-title">
          <div>
            <h2 id="property-image-title">Property photos</h2>
            <p>
              Images are uploaded to private Supabase Storage. LIV stores the Storage path and image
              details, then returns a signed Storage URL for the React app to display.
            </p>
          </div>
          <Button component="label" disabled={isUploadingImages} variant="outlined">
            Choose property images
            <input
              accept="image/jpeg,image/png,image/webp"
              aria-label="Choose property images"
              hidden
              multiple
              onChange={(event) => {
                handleSelectImages(event.currentTarget.files)
                event.currentTarget.value = ''
              }}
              type="file"
            />
          </Button>

          {selectedImages.length > 0 && (
            <ul className="property-selected-images" aria-label="Selected property images">
              {selectedImages.map((file, index) => (
                <li key={`${file.name}-${index}`}>
                  <span>{file.name}</span>
                  <span>{(file.size / (1024 * 1024)).toFixed(1)} MB</span>
                </li>
              ))}
            </ul>
          )}

          {uploadError && <Alert severity="error" role="alert">{uploadError}</Alert>}
          {uploadedImages.length > 0 && (
            <div className="property-uploaded-images" aria-label="Uploaded property images">
              {uploadedImages.map((image) => (
                <figure key={image.id}>
                  <img alt={image.caption ?? createdProperty.name} src={image.image_url} />
                  {image.is_cover && <figcaption>Cover image</figcaption>}
                </figure>
              ))}
            </div>
          )}
          {isUploadingImages && (
            <div className="property-upload-progress" role="status">
              <CircularProgress size={18} />
              <span>Uploading image {uploadedFileCount + 1} of {selectedImages.length}…</span>
            </div>
          )}
          {uploadedFileCount > 0 && uploadedFileCount < selectedImages.length && (
            <Alert severity="info" role="status">
              {uploadedFileCount} of {selectedImages.length} images saved. Retry to continue with the remaining images.
            </Alert>
          )}
          <div className="property-form-actions">
            <Button
              component={RouterLink}
              disabled={isUploadingImages}
              to="/owner/properties"
              variant="text"
            >
              Continue later
            </Button>
            <Button
              disabled={selectedImages.length === 0 || uploadedFileCount >= selectedImages.length || isUploadingImages}
              onClick={() => void handleUploadImages()}
              startIcon={isUploadingImages ? <CircularProgress size={16} /> : undefined}
              variant="contained"
            >
              {isUploadingImages
                ? 'Uploading…'
                : uploadedFileCount > 0
                  ? 'Retry remaining uploads'
                  : 'Upload selected images'}
            </Button>
          </div>
        </section>
      </main>
    )
  }

  return (
    <main className="owner-properties-shell">
      <header className="owner-properties-header">
        <RouterLink className="brand" to="/owner/dashboard">
          <span className="brand-mark"><HomeRounded fontSize="small" /></span>
          <span>LIV</span>
        </RouterLink>
        <Button
          component={RouterLink}
          startIcon={<ArrowBackRounded />}
          to="/owner/properties"
          variant="text"
        >
          Your properties
        </Button>
      </header>

      <section className="property-form-intro">
        <span className="workspace-kicker">OWNER WORKSPACE</span>
        <h1>Add a property</h1>
        <p>Start with the property and location details. Your listing will be saved as a draft.</p>
      </section>

      <form className="property-form-card" noValidate onSubmit={submit}>
        {requestError && <Alert severity="error" role="alert">{requestError}</Alert>}
        <div className="property-form-grid">
          <TextField
            {...form.register('name')}
            autoFocus
            error={Boolean(form.formState.errors.name)}
            helperText={form.formState.errors.name?.message}
            label="Property name"
            required
          />
          <Controller
            control={form.control}
            name="property_type"
            render={({ field }) => (
              <TextField {...field} label="Property type" required select>
                {propertyTypes.map((option) => (
                  <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>
                ))}
              </TextField>
            )}
          />
          <Controller
            control={form.control}
            name="gender_preference"
            render={({ field }) => (
              <TextField {...field} label="Occupancy preference" required select>
                {genderPreferences.map((option) => (
                  <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>
                ))}
              </TextField>
            )}
          />
          <TextField
            {...form.register('contact_phone')}
            error={Boolean(form.formState.errors.contact_phone)}
            helperText={form.formState.errors.contact_phone?.message}
            label="Contact phone (optional)"
            type="tel"
          />
          <TextField
            {...form.register('address_line1')}
            error={Boolean(form.formState.errors.address_line1)}
            helperText={form.formState.errors.address_line1?.message}
            label="Street address"
            required
          />
          <TextField
            {...form.register('address_line2')}
            error={Boolean(form.formState.errors.address_line2)}
            helperText={form.formState.errors.address_line2?.message}
            label="Apartment, suite, etc. (optional)"
          />
          <TextField
            {...form.register('locality')}
            error={Boolean(form.formState.errors.locality)}
            helperText={form.formState.errors.locality?.message}
            label="Area / locality"
            required
          />
          <TextField
            {...form.register('city')}
            error={Boolean(form.formState.errors.city)}
            helperText={form.formState.errors.city?.message}
            label="City"
            required
          />
          <TextField
            {...form.register('state')}
            error={Boolean(form.formState.errors.state)}
            helperText={form.formState.errors.state?.message}
            label="State"
            required
          />
          <TextField
            {...form.register('pincode')}
            error={Boolean(form.formState.errors.pincode)}
            helperText={form.formState.errors.pincode?.message}
            label="PIN code"
            required
          />
          <TextField
            {...form.register('description')}
            className="property-form-description"
            helperText="A short overview can be added now or updated later."
            label="About this property (optional)"
            multiline
            minRows={3}
          />
          <Button
            className="property-image-picker"
            component="label"
            variant="outlined"
          >
            {selectedImages.length
              ? `${selectedImages.length} image${selectedImages.length === 1 ? '' : 's'} selected`
              : 'Choose property images (optional)'}
            <input
              accept="image/jpeg,image/png,image/webp"
              aria-label="Choose property images"
              hidden
              multiple
              onChange={(event) => {
                handleSelectImages(event.currentTarget.files)
                event.currentTarget.value = ''
              }}
              type="file"
            />
          </Button>
        </div>
        <Alert className="property-draft-note" severity="info">
          New listings start as drafts. Add at least one valid room before you can publish the property.
        </Alert>
        <div className="property-form-actions">
          <Button
            component={RouterLink}
            disabled={createMutation.isPending}
            to="/owner/properties"
            variant="text"
          >
            Cancel
          </Button>
          <Button
            disabled={createMutation.isPending}
            startIcon={createMutation.isPending ? <CircularProgress size={16} /> : <AddHomeRounded />}
            type="submit"
            variant="contained"
          >
            {createMutation.isPending ? 'Saving draft…' : 'Save as draft'}
          </Button>
        </div>
      </form>
    </main>
  )
}
