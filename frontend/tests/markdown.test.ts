import { afterEach, describe, expect, it } from 'vitest'
import { createApp, h, nextTick, ref } from 'vue'
import { createMarkdownRenderer } from '../src/utils/markdown'
import MarkdownContent from '../src/components/MarkdownContent.vue'

const sample = [
  '# 入职指引', '', '**工作时间**为 `09:00`。', '',
  '- 携带身份证', '- 办理工牌', '', '1. 报到', '2. 培训', '',
  '> 停车请联系行政。', '', '[指引](https://example.com/guide)', '',
  '| 项目 | 说明 |', '| --- | --- |', '| 停车 | 免费 |', '',
  '```python', 'print("你好")', '```'
].join('\n')

function html(source: string) {
  return createMarkdownRenderer()(source).map((block) => block.html).join('')
}

describe('safe Markdown rendering', () => {
  it('renders headings, lists, quotes, links, tables and highlighted code', () => {
    const root = document.createElement('div')
    root.innerHTML = html(sample)
    for (const selector of ['h1', 'strong', 'ul', 'ol', 'blockquote', 'table', 'pre code .hljs-built_in']) {
      expect(root.querySelector(selector), selector).not.toBeNull()
    }
    const link = root.querySelector('a')!
    expect(link.target).toBe('_blank')
    expect(link.rel).toBe('noopener noreferrer')
  })

  it('keeps HTML, event attributes, unsafe protocols and embedded resources inert', () => {
    const source = [
      '<script>alert(1)</script><img src=x onerror=alert(1)>',
      '<svg onload=alert(1)></svg><iframe src="https://evil.test"></iframe>',
      '[x](javascript:alert%281%29)', '[x](JaVaScRiPt:alert%281%29)',
      '[x](data:text/html;base64,abc)', '[x](vbscript:alert%281%29)',
      '[x](//evil.test)', '[x](&#106;avascript:alert%281%29)',
      '![image](https://evil.test/tracker)',
      '```html\n<img src=x onerror=alert(1)>\n```'
    ].join('\n\n')
    const root = document.createElement('div')
    root.innerHTML = html(source)
    expect(root.querySelector('script, img, svg, iframe, [onerror], [onload]')).toBeNull()
    for (const link of root.querySelectorAll('a')) {
      expect(link.getAttribute('href')).toMatch(/^(https?:\/\/|mailto:|\/(?!\/)|#|\.\.?\/)/i)
      expect(link.getAttribute('href')).not.toMatch(/^(?:javascript|data|vbscript):/i)
    }
    expect(root.querySelector('code')!.textContent).toContain('<img')
  })

  it('accepts common language aliases and safely escapes unknown or large code blocks', () => {
    expect(html('```js\nconst n = 1\n```')).toContain('hljs-keyword')
    expect(html('```unknown\n<script>bad()</script>\n```')).toContain('&lt;script&gt;')
    expect(html('```js\n' + 'x'.repeat(32_001) + '\n```')).not.toContain('hljs-keyword')
  })

  it('retains incomplete fences and inline text, without activating incomplete links', () => {
    expect(html('```python\nprint(1)')).toContain('<pre')
    const root = document.createElement('div')
    root.innerHTML = html('**尚未结束\n\n`inline\n\n[官网](javascript:')
    expect(root.textContent).toContain('尚未结束')
    expect(root.textContent).toContain('inline')
    expect(root.querySelector('a[href^="javascript:"]')).toBeNull()
  })

  it('renders every stream prefix safely and converges to the history rendering', () => {
    const render = createMarkdownRenderer()
    let streamed = ''
    for (const char of sample) {
      streamed += char
      expect(() => render(streamed)).not.toThrow()
    }
    expect(render(streamed).map((block) => block.html).join('')).toBe(html(sample))
  })

  it('reuses closed blocks, but updates earlier reference links when definitions arrive', () => {
    const render = createMarkdownRenderer()
    const first = render('# 标题\n\n```js\nconst a = 1\n```\n\n正文')
    const second = render('# 标题\n\n```js\nconst a = 1\n```\n\n正文继续')
    expect(second[0]).toBe(first[0])
    expect(second[1]).toBe(first[1])
    expect(second[2]).not.toBe(first[2])
    render('[行政][hr]')
    expect(render('[行政][hr]\n\n[hr]: https://example.com')[0].html).toContain('<a ')
  })
})

describe('Markdown message component', () => {
  let cleanup: (() => void) | undefined
  afterEach(() => cleanup?.())

  it('preserves the DOM of completed code blocks while the next block streams', async () => {
    const content = ref('```js\nconst n = 1\n```\n\n后续')
    const root = document.createElement('div')
    const app = createApp({ render: () => h(MarkdownContent, { content: content.value }) })
    app.mount(root)
    cleanup = () => app.unmount()
    const code = root.querySelector('pre')!
    code.scrollLeft = 42
    content.value += '内容'
    await nextTick()
    expect(root.querySelector('pre')).toBe(code)
    expect(code.scrollLeft).toBe(42)
    expect(root.textContent).toContain('后续内容')
  })
})
