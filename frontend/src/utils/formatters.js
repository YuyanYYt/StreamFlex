export function formatCount(value) {
  const numeric = Number(value || 0)
  if (numeric >= 100000000) {
    return `${(numeric / 100000000).toFixed(1)}亿`
  }
  if (numeric >= 10000) {
    return `${(numeric / 10000).toFixed(1)}万`
  }
  return numeric.toLocaleString('zh-CN')
}

export function formatTimestamp(rawSeconds) {
  const total = Math.max(0, Math.round(Number(rawSeconds || 0)))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  const pad = (value) => String(value).padStart(2, '0')
  return hours > 0
    ? `${hours}:${pad(minutes)}:${pad(seconds)}`
    : `${pad(minutes)}:${pad(seconds)}`
}

export function formatPercent(value) {
  return `${Math.round(Number(value || 0))}%`
}
