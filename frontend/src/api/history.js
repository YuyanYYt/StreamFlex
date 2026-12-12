let historyQueue = null

// Keep saves, list reads and deletions in order, even across route changes.
export async function queueHistoryRequest(session, send) {
  if (!session?.isCurrent()) return
  const previous = historyQueue?.session.isCurrent() ? historyQueue.pending : Promise.resolve()
  const pending = previous.catch(() => {}).then(() => {
    if (!session.isCurrent()) return
    return send({ isSessionCurrent: session.isCurrent })
  })
  historyQueue = { session, pending }
  try {
    return await pending
  } finally {
    if (historyQueue?.pending === pending) historyQueue = null
  }
}
