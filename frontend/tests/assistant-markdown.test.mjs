import assert from 'node:assert/strict'
import test from 'node:test'
import { renderAssistantMarkdown } from '../src/utils/assistantMarkdown.js'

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
