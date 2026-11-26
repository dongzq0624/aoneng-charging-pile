import DOMPurify from 'dompurify'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/core'
import bash from 'highlight.js/lib/languages/bash'
import css from 'highlight.js/lib/languages/css'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import python from 'highlight.js/lib/languages/python'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'

for (const [name, language] of Object.entries({ bash, css, javascript, json, python, sql, typescript, xml })) {
  hljs.registerLanguage(name, language)
}

const markdown = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  highlight(code, language) {
    // Avoid expensive highlighting on unbounded or unsupported model output.
    if (code.length <= 32_000 && language && hljs.getLanguage(language)) {
      try {
        return `<pre class="hljs"><code>${hljs.highlight(code, { language, ignoreIllegals: true }).value}</code></pre>`
      } catch {
        // MarkdownIt escapes the code when the highlighter returns an empty string.
      }
    }
    return ''
  }
})

markdown.validateLink = (url: string) => {
  const normalized = url.trim().replace(/[\u0000-\u0020]+/g, '')
  return /^(https?:\/\/|mailto:)/i.test(normalized) || /^(?!\/\/)(?:\/|#|\.\.?\/)/.test(normalized)
}

const defaultLinkOpen = markdown.renderer.rules.link_open
markdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
  const token = tokens[index]
  if (/^https?:\/\//i.test(String(token.attrGet('href') || ''))) {
    token.attrSet('target', '_blank')
    token.attrSet('rel', 'noopener noreferrer')
  }
  return defaultLinkOpen
    ? defaultLinkOpen(tokens, index, options, env, renderer)
    : renderer.renderToken(tokens, index, options)
}

const safeHtmlOptions = {
  ALLOWED_TAGS: [
    'a', 'blockquote', 'br', 'code', 'del', 'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'hr', 'li', 'ol', 'p', 'pre', 's', 'span', 'strong', 'table', 'tbody', 'td', 'th',
    'thead', 'tr', 'ul'
  ],
  ALLOWED_ATTR: ['class', 'href', 'rel', 'start', 'target'],
  ALLOW_DATA_ATTR: false,
  ALLOW_ARIA_ATTR: false
}

interface RenderedBlock {
  signature: string
  html: string
}

/** One cache per message; unchanged blocks keep both their HTML and DOM nodes. */
export function createMarkdownRenderer() {
  let previous: RenderedBlock[] = []
  return (content: string): RenderedBlock[] => {
    const env: Record<string, unknown> = {}
    // Parse the complete document to preserve references and nested structures.
    // CommonMark accepts open fences at EOF and keeps incomplete inline marks
    // as escaped text until complete; never invent links or mutate stored content.
    const tokens = markdown.parse(content, env)
    const context = JSON.stringify(env)
    const blocks: RenderedBlock[] = []
    let start = 0
    for (let i = 0; i < tokens.length; i++) {
      if (tokens[i].level !== 0 || tokens[i].nesting === 1) continue
      const blockTokens = tokens.slice(start, i + 1)
      const signature = context + JSON.stringify(blockTokens)
      const cached = previous[blocks.length]
      blocks.push(cached?.signature === signature ? cached : {
        signature,
        html: DOMPurify.sanitize(markdown.renderer.render(blockTokens, markdown.options, env), safeHtmlOptions)
      })
      start = i + 1
    }
    previous = blocks
    return blocks
  }
}
