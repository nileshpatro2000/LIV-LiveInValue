import { CloseRounded, ZoomInRounded } from '@mui/icons-material'
import { Dialog, DialogContent, DialogTitle, IconButton } from '@mui/material'
import { useState } from 'react'

export interface GalleryPhoto {
  id: string
  image_url: string
  caption: string | null
}

function flickrSource(caption: string | null): string | null {
  return caption?.match(/https:\/\/(?:www\.)?flickr\.com\/photos\/[^\s;]+/)?.[0] ?? null
}

function visibleCaption(caption: string | null): string {
  return (caption || '').replace(/;\s*https:\/\/(?:www\.)?flickr\.com\/photos\/[^\s;]+$/, '')
}

export function PhotoGallery({ images, title }: { images: GalleryPhoto[]; title: string }) {
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null)
  const selectedPhoto = selectedIndex === null ? null : images[selectedIndex]

  return (
    <section className="photo-gallery" aria-label={`${title} photos`}>
      {images.length > 0 ? (
        <>
          <div className="photo-gallery-main">
            {images.map((image, index) => (
              <button
                aria-label={`View full-size photo ${index + 1}`}
                className={`photo-gallery-preview${index === 0 ? ' photo-gallery-preview-active' : ''}`}
                key={image.id}
                onClick={() => setSelectedIndex(index)}
                type="button"
              >
                <img
                  alt={image.caption || `${title} photo ${index + 1}`}
                  loading={index === 0 ? 'eager' : 'lazy'}
                  src={image.image_url}
                />
                <span><ZoomInRounded fontSize="small" /> View photo</span>
              </button>
            ))}
          </div>
          {images.length > 1 && (
            <p className="photo-gallery-count">{images.length} photos</p>
          )}
          <p className="photo-gallery-attribution">
            Images sourced via{' '}
            <a href="https://openverse.org/" rel="noreferrer" target="_blank">Openverse</a>;
            {' '}not endorsed or certified by Openverse.
          </p>
        </>
      ) : (
        <div className="photo-gallery-empty" aria-label={`No photos for ${title}`} />
      )}

      <Dialog
        aria-labelledby="photo-gallery-dialog-title"
        className="photo-gallery-dialog"
        fullWidth
        maxWidth="lg"
        onClose={() => setSelectedIndex(null)}
        open={selectedPhoto !== null}
      >
        {selectedPhoto && (
          <>
            <DialogTitle id="photo-gallery-dialog-title" className="photo-gallery-dialog-title">
              <span>
                {visibleCaption(selectedPhoto.caption) || `${title} photo ${(selectedIndex ?? 0) + 1}`}
                {flickrSource(selectedPhoto.caption) && (
                  <a
                    className="photo-gallery-source"
                    href={flickrSource(selectedPhoto.caption) ?? undefined}
                    rel="noopener noreferrer"
                    target="_blank"
                  >
                    View photo source and license
                  </a>
                )}
              </span>
              <IconButton
                aria-label="Close full-size photo"
                onClick={() => setSelectedIndex(null)}
                size="small"
              >
                <CloseRounded />
              </IconButton>
            </DialogTitle>
            <DialogContent className="photo-gallery-dialog-content">
              <img alt={selectedPhoto.caption || `${title} full-size photo`} src={selectedPhoto.image_url} />
            </DialogContent>
          </>
        )}
      </Dialog>
    </section>
  )
}
