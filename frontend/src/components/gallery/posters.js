import architecture from '@/assets/gallery/oasis.jpg'
import sculpture from '@/assets/gallery/creation-hands.jpg'
import terminal from '@/assets/gallery/optical-terminal.png'

// Seed-library placeholders can contain an unrelated film title. Use the exhibition
// plate for those records while displaying distributor and uploaded posters verbatim.
export function isDemoPoster(url) {
  return /^\/images\/poster-[\w-]+\.svg(?:[?#].*)?$/.test(url || '')
}

const exhibitionPlates = [architecture, sculpture, terminal]

// Seed posters have unrelated film titles baked into their artwork.
export function archivePoster(media) {
  if (media.posterUrl && !isDemoPoster(media.posterUrl)) return media.posterUrl
  let plate = 0
  for (const letter of media.id || media.title || '') plate = (plate * 31 + letter.codePointAt(0)) >>> 0
  return exhibitionPlates[plate % exhibitionPlates.length]
}
