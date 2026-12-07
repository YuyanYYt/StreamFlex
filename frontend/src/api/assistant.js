import http from '@/api/http'

export async function chatWithAssistant(payload) {
  const { data } = await http.post('/assistant/chat', payload, { timeout: 600000 })
  return data
}

export async function chatWithStoryAi(payload, signal) {
  const { data } = await http.post('/story-ai/chat', payload, { signal, timeout: 1830000 })
  return data
}

export async function fetchStoryLiveTrace(params, signal) {
  const { data } = await http.get('/story-ai/live-trace', { params, signal, timeout: 2500 })
  return data
}
