// Keep nine complete exchanges and the latest question within the API's 20-message limit.
export function buildPayloadMessages(messages) {
  const recent = messages
    .filter((message) => !message.localOnly && !message.failed)
    .slice(-19)
  while (recent.length && recent[0].role !== 'user') recent.shift()
  return recent.map(({ role, content }) => ({ role, content }))
}
