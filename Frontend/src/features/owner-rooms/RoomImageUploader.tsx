import { AddPhotoAlternateRounded } from '@mui/icons-material'
import { Alert, Button, CircularProgress } from '@mui/material'
import { useState } from 'react'
import { uploadOwnerRoomImage, type OwnerRoom } from '../../api/ownerRooms'
import { getApiErrorMessage } from '../../api/errorMapper'

interface RoomImageUploaderProps {
  room: Pick<OwnerRoom, 'id' | 'room_number' | 'images'>
  onUploaded: () => void
}

export function RoomImageUploader({ room, onUploaded }: RoomImageUploaderProps) {
  const [selectedImages, setSelectedImages] = useState<File[]>([])
  const [uploadStartOrder, setUploadStartOrder] = useState(room.images.length)
  const [uploadedFileCount, setUploadedFileCount] = useState(0)
  const [isUploading, setIsUploading] = useState(false)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [uploadNotice, setUploadNotice] = useState<string | null>(null)

  const handleUpload = async () => {
    if (isUploading || selectedImages.length === 0 || uploadedFileCount >= selectedImages.length) {
      return
    }

    setUploadError(null)
    setUploadNotice(null)
    setIsUploading(true)
    let uploadedDuringAttempt = false
    try {
      for (let index = uploadedFileCount; index < selectedImages.length; index += 1) {
        await uploadOwnerRoomImage(room.id, selectedImages[index], uploadStartOrder + index)
        uploadedDuringAttempt = true
        setUploadedFileCount(index + 1)
      }
      const completedCount = selectedImages.length
      setSelectedImages([])
      setUploadedFileCount(0)
      setUploadNotice(`${completedCount} room photo${completedCount === 1 ? '' : 's'} uploaded.`)
    } catch (error) {
      setUploadError(getApiErrorMessage(error, 'We could not upload this room photo. Please try again.'))
    } finally {
      if (uploadedDuringAttempt) {
        onUploaded()
      }
      setIsUploading(false)
    }
  }

  return (
    <section className="owner-room-images" aria-label={`Photos for room ${room.room_number}`}>
      <div className="owner-room-images-heading">
        <div>
          <h4>Room photos <span>({room.images.length})</span></h4>
          <p>Upload multiple JPEG, PNG, or WebP photos for this room.</p>
        </div>
        <Button
          component="label"
          disabled={isUploading}
          startIcon={<AddPhotoAlternateRounded />}
          variant="outlined"
        >
          Choose room photos
          <input
            accept="image/jpeg,image/png,image/webp"
            aria-label={`Choose photos for room ${room.room_number}`}
            hidden
            multiple
            onChange={(event) => {
              const files = event.currentTarget.files
              setSelectedImages(files ? Array.from(files) : [])
              setUploadStartOrder(room.images.length)
              setUploadedFileCount(0)
              setUploadError(null)
              setUploadNotice(null)
              event.currentTarget.value = ''
            }}
            type="file"
          />
        </Button>
      </div>

      {room.images.length > 0 && (
        <div className="owner-room-image-list" aria-label={`Uploaded photos for room ${room.room_number}`}>
          {room.images.map((image, index) => (
            <img
              alt={image.caption || `Room ${room.room_number}, photo ${index + 1}`}
              key={image.id}
              loading="lazy"
              src={image.image_url}
            />
          ))}
        </div>
      )}

      {selectedImages.length > 0 && (
        <>
          <ul className="owner-room-selected-images" aria-label="Selected room photos">
            {selectedImages.map((file, index) => (
              <li key={`${file.name}-${index}`}>
                <span>{file.name}</span>
                <span>{(file.size / (1024 * 1024)).toFixed(1)} MB</span>
              </li>
            ))}
          </ul>
          {isUploading && (
            <div className="owner-room-upload-progress" role="status">
              <CircularProgress size={18} />
              <span>Uploading photo {uploadedFileCount + 1} of {selectedImages.length}…</span>
            </div>
          )}
          {uploadedFileCount > 0 && uploadedFileCount < selectedImages.length && (
            <Alert severity="info" role="status">
              {uploadedFileCount} of {selectedImages.length} photos saved. Retry to continue with the remaining photos.
            </Alert>
          )}
          <Button
            disabled={isUploading || uploadedFileCount >= selectedImages.length}
            onClick={() => void handleUpload()}
            startIcon={isUploading ? <CircularProgress size={16} /> : undefined}
            variant="contained"
          >
            {isUploading
              ? 'Uploading…'
              : uploadedFileCount > 0
                ? 'Retry remaining uploads'
                : 'Upload selected photos'}
          </Button>
        </>
      )}

      {uploadError && <Alert role="alert" severity="error">{uploadError}</Alert>}
      {uploadNotice && <Alert role="status" severity="success">{uploadNotice}</Alert>}
    </section>
  )
}
