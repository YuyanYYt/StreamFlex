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

export function formatPercent(value) {
  return `${Math.round(Number(value || 0))}%`
}
