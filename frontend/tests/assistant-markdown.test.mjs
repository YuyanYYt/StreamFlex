import assert from 'node:assert/strict'
import test from 'node:test'
import { renderAssistantMarkdown } from '../src/utils/assistantMarkdown.js'
import { citationCards } from '../src/utils/citationCards.js'

test('an empty assistant response and citations render safely', () => {
  assert.equal(renderAssistantMarkdown(null, null), '')
})

test('adjacent lines share one timeline card while all inline links keep their precise targets', () => {
  const citations = [
    { id: 'C14', startSeconds: 453, endSeconds: 453.6, title: '我们离开这里' },
    { id: 'C10', startSeconds: 444, endSeconds: 445.6, title: '你身上怎么这么多伤' },
    { id: 'C12', startSeconds: 451, endSeconds: 451.8, title: '我没事', thumbnail: 'preview' },
    { id: 'C11', startSeconds: 450, endSeconds: 450.6, title: '一点皮外伤' },
    { id: 'C13', startSeconds: 452, endSeconds: 452.8, title: '快跟我走吧' }
  ]
  const original = structuredClone(citations)
  const cards = citationCards(citations)
  assert.deepEqual(cards.map(c => [c.startSeconds, c.endSeconds]), [[444, 453.6]])
  assert.equal(cards[0].title, '你身上怎么这么多伤 · 一点皮外伤 · 我没事 · 快跟我走吧 · 我们离开这里')
  assert.equal(cards[0].thumbnail, 'preview')
  assert.deepEqual(citations, original)
  const html = renderAssistantMarkdown(citations.map(c => `[${c.title}](#clip-${c.id})`).join(''), citations)
  for (const c of citations) assert.ok(html.includes(`data-story-clip="${c.id}"`))
})

test('nested and touching ranges chain across a 29.999s gap; 30s and 30.001s start new cards', () => {
  const spans = [[0, 4], [1, 2], [4, 5], [34.999, 35.123], [65.123, 66], [96.001, 97]]
  const citations = spans.map(([startSeconds, endSeconds], i) => ({
    id: `C${i + 1}`, startSeconds, endSeconds, title: '等一下', thumbnail: `data:image/jpeg;base64,thumb-${i + 1}`
  }))
  assert.deepEqual(citationCards(citations).map(c => [c.startSeconds, c.endSeconds, c.title, c.thumbnail]),
    [
      [0, 35.123, '等一下', 'data:image/jpeg;base64,thumb-1'],
      [65.123, 66, '等一下', 'data:image/jpeg;base64,thumb-5'],
      [96.001, 97, '等一下', 'data:image/jpeg;base64,thumb-6']
    ])
  assert.deepEqual(citationCards([]), [])
})

test('formats a Chinese answer and preserves its timestamp reference', () => {
  const html = renderAssistantMarkdown([
    '### 1. CPU核心规格不同',
    '- **麒麟9030 Pro**：9核14线程 [02:58]。',
    '- **麒麟9030**：8核12线程。',
    '',
    '| 型号 | 核心 |',
    '| --- | --- |',
    '| Pro | 9 核 |',
    '',
    '```text',
    '保留 <屏幕文字>',
    '```'
  ].join('\n'))

  assert.match(html, /<h3>1\. CPU核心规格不同<\/h3>/)
  assert.match(html, /<ul>\s*<li><strong>麒麟9030 Pro<\/strong>：9核14线程 \[02:58\]。<\/li>/)
  assert.match(html, /<div class="assistant-markdown__table"[^>]*><table>/)
  assert.match(html, /<td>9 核<\/td>/)
  assert.match(html, /<pre><code class="language-text">保留 &lt;屏幕文字&gt;/)
})

test('escapes raw HTML and renders only explicit web links and image descriptions', () => {
  const html = renderAssistantMarkdown([
    '<strong>原始标签</strong>',
    '[资料](https://example.com/reference)',
    '[邮件](mailto:demo@example.com)',
    '![&lt;图示&gt;](https://example.com/chart.png)'
  ].join('\n'))

  assert.match(html, /&lt;strong&gt;原始标签&lt;\/strong&gt;/)
  assert.match(html, /<a href="https:\/\/example\.com\/reference" target="_blank" rel="noopener noreferrer">资料<\/a>/)
  assert.doesNotMatch(html, /href="mailto:/)
  assert.doesNotMatch(html, /<img\b/)
  assert.match(html, /&lt;图示&gt;/)
})

test('enables in-text seeking only for a clip from the same answer', () => {
  const html = renderAssistantMarkdown(
    '钥匙先在[红盒里](#clip-C1)，之后[拿去开门](#clip-C2)。',
    [{ id: 'C1', startSeconds: 0, endSeconds: 5 }]
  )
  assert.match(html, /<a href="#clip-C1" data-story-clip="C1"[^>]*>红盒里<\/a>/)
  assert.doesNotMatch(html, /href="#clip-C2"|data-story-clip="C2"|target="_blank"/)
  assert.match(html, /拿去开门/)
  assert.doesNotMatch(renderAssistantMarkdown('[红盒里](#clip-C1)'), /href=/)
})

test('inline clips beyond the four preview cards still seek', () => {
  const links = [{id:'C5', startSeconds:70}]
  const html = renderAssistantMarkdown('[窗外](#clip-C5)和[门边](#clip-C5)，[未知](#clip-C9)',links)
  assert.equal((html.match(/data-story-clip="C5"/g) ?? []).length,2)
  assert.doesNotMatch(html,/href="#clip-C9"/)
})
