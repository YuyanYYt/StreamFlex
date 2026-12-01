import http from '@/api/http'

export async function fetchSearchSuggestions(query) {
  const { data } = await http.get('/search/suggestions', { params: { q: query || '' } })
  return data
}

export async function searchByContent(query, limit = 6, signal) {
  const { data } = await http.get('/search/semantic', {
    params: { q: query, limit },
    timeout: 20000,
    signal
  })
  return data
}
