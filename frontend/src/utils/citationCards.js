// Compare on the source millisecond timeline, before rounding times for display.
const MIN_SEPARATE_GAP_MS = 30_000

export function citationCards(citations) {
  const sortedCitations = [...citations].sort((a, b) => a.startSeconds - b.startSeconds || a.endSeconds - b.endSeconds)
  const cards = []
  for (const citation of sortedCitations) {
    const previous = cards.at(-1)
    if (!previous || Math.round((citation.startSeconds - previous.endSeconds) * 1000) >= MIN_SEPARATE_GAP_MS) {
      cards.push({
        id: citation.id,
        startSeconds: citation.startSeconds,
        endSeconds: citation.endSeconds,
        thumbnail: citation.thumbnail,
        titles: new Set([citation.title])
      })
      continue
    }

    previous.endSeconds = Math.max(previous.endSeconds, citation.endSeconds)
    previous.titles.add(citation.title)
    if (!previous.thumbnail && citation.thumbnail) previous.thumbnail = citation.thumbnail
  }

  return cards.map(({ titles, ...card }) => ({ ...card, title: [...titles].filter(Boolean).join(' · ') }))
}
