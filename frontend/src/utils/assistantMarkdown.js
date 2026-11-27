import MarkdownIt from 'markdown-it'

const markdown = new MarkdownIt({ html: false, breaks: true })

markdown.validateLink = (url) => /^https?:\/\//i.test(url)

markdown.renderer.rules.link_open = (tokens, index, options, _env, renderer) => {
  tokens[index].attrSet('target', '_blank')
  tokens[index].attrSet('rel', 'noopener noreferrer')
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

export function renderAssistantMarkdown(content) {
  return markdown.render(content)
}
