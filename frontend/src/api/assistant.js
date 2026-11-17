import http from '@/api/http'

export async function chatWithAssistant(payload) {
  const { data } = await http.post('/assistant/chat', payload)
  return data
}

export async function chatWithStoryAi(payload) {
  const { data } = await http.post('/story-ai/chat', payload, { timeout: 60000 })
  return data
}
