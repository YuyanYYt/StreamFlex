import MarkdownIt from 'markdown-it'

const markdown = new MarkdownIt({ html: false, breaks: true })
const clipLink = /^#clip-(C[1-9]\d*)$/

markdown.validateLink = (url) => /^https?:\/\//i.test(url) || clipLink.test(url)

markdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
  const token = tokens[index]
  const match = clipLink.exec(token.attrGet('href') ?? '')
  if (match) {
    if (env.clipIds.has(match[1])) {
      token.attrSet('data-story-clip', match[1])
      token.attrSet('class', 'assistant-markdown__clip')
    } else {
      token.attrs.splice(token.attrIndex('href'), 1)
    }
  } else {
    token.attrSet('target', '_blank')
    token.attrSet('rel', 'noopener noreferrer')
  }
  return renderer.renderToken(tokens, index, options)
}

// Display the description without requesting a model-supplied image URL.
markdown.renderer.rules.image = (tokens, index, options, env, renderer) => {
  const alt = renderer.renderInlineAsText(tokens[index].children, options, env)
  return markdown.utils.escapeHtml(alt)
}

markdown.renderer.rules.table_open = () =>
  '<div class="assistant-markdown__table" role="region" aria-label="回复表格" tabindex="0"><table>\n'
markdown.renderer.rules.table_close = () => '</table></div>\n'

export function renderAssistantMarkdown(content, citations = []) {
  return markdown.render(String(content ?? ''), { clipIds: new Set((citations ?? []).map(clip => clip.id)) })
}
