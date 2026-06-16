import http from '@/api/http'

export async function chatWithAssistant(payload) {
  const { data } = await http.post('/assistant/chat', payload)
  return data
}
