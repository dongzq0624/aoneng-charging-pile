import { describe, expect, it } from 'vitest'
import { getDisplayCitations, stripInlineCitationText } from '../src/utils/chatCitations'

describe('chat citation display', () => {
  it('shows unique, explicitly cited document names only', () => {
    const answer = '工作时间为 8:30–17:30。（引用来源：新员工入职指引.pdf / 父块 1）'
    const citations = [
      { doc: '新员工入职指引.pdf', section: '父块 1', page: 1 },
      { doc: '测试服务器服务与插件清单.md', section: '父块 4', page: 1 },
      { doc: '新员工入职指引.pdf', section: '父块 2', page: 1 }
    ]

    expect(getDisplayCitations(citations, answer)).toEqual(['新员工入职指引.pdf'])
    expect(stripInlineCitationText(answer)).toBe('工作时间为 8:30–17:30。')
  })

  it('normalizes legacy labels, drops missing/unknown sources, and avoids uncited chunks', () => {
    const answer = '参考文档 A.pdf。\n引用来源：文档 A.pdf / 父块 1'
    expect(getDisplayCitations([
      '文档 A.pdf · 父块 1 · P1',
      '文档 A.pdf / 父块 2',
      '无关文档.pdf · 父块 3',
      '未知文档 · 父块 1',
      { section: '父块 7' }
    ], answer)).toEqual(['文档 A.pdf'])
    expect(stripInlineCitationText(answer)).toBe('参考文档 A.pdf。')
  })

  it('hides incomplete citation footnotes during streaming', () => {
    expect(stripInlineCitationText('答案内容。（引用来源：新员工入职指引.pdf / 父块')).toBe('答案内容。')
    expect(stripInlineCitationText('答案内容\n引用来源：新员工入职')).toBe('答案内容')
  })

  it('handles parenthesized punctuation inside document names', () => {
    const answer = '员工须知。（引用来源：新员工（2026版）入职指引.pdf / 父块 2）'
    expect(stripInlineCitationText(answer)).toBe('员工须知。')
    expect(getDisplayCitations([{ doc: '新员工（2026版）入职指引.pdf' }], answer))
      .toEqual(['新员工（2026版）入职指引.pdf'])
  })

  it('does not invent citations if no source document was named in the answer', () => {
    expect(getDisplayCitations([{ doc: '新员工入职指引.pdf' }], '知识库暂无此信息。')).toEqual([])
  })
})
