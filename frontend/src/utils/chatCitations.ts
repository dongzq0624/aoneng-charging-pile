export interface ChatCitation {
  doc?: unknown
  section?: unknown
  page?: unknown
}

/** Remove model-generated chunk-level footnotes and citation prefixes.
 *  清理范围：
 *    - 「引用来源 / 参考来源：XXX」行
 *    - 「根据知识库：XXX」行（LLM 自发冗余前缀）
 *    - 「[外链版本] / [外链下载]」等 Markdown 链接（外链已移走，正文里不该有）
 */
export function stripInlineCitationText(content: string): string {
  return content
    // 引用来源行（行首独立一行）
    .replace(/(?:^|\n)\s*(?:引用来源|参考来源)\s*[：:]\s*[^\r\n]*/gi, '\n')
    // 引用来源括号内（行尾内联）
    .replace(/[（(]\s*(?:引用来源|参考来源)\s*[：:].*(?:[）)]|$)/gi, '')
    // 根据知识库 / 根据 XXX 文件 / 知识库里 这类 LLM 自发冗余前缀行
    .replace(/(?:^|\n)\s*(?:根据|依据|参考|见)(?:知识库|知识源|检索|上下文)?\s*[：:]\s*[^\r\n]*/gi, '\n')
    .replace(/(?:^|\n)\s*(?:来源|出处)\s*[：:]\s*[^\r\n]*/gi, '\n')
    // [外链版本] / [外链下载] / [原文链接] / [云储聚合科技] 这类外链链接文本
    .replace(/\s*\[外链版本?\][\s\S]{0,80}?(?=\n|$)/gi, '')
    .replace(/\s*\[原文?链接?\][\s\S]{0,80}?(?=\n|$)/gi, '')
    .replace(/\s*\[云储聚合科技\][\s\S]{0,80}?(?=\n|$)/gi, '')
    // 清理多余空白
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

/** 展示所有唯一的检索来源文档（后端已做 rerank + 相关性校验，无需二次过滤）。 */
export function getDisplayCitations(citations: unknown, _answer?: string): string[] {
  if (!Array.isArray(citations)) return []

  const names = new Set<string>()
  for (const citation of citations as Array<ChatCitation | string | null | undefined>) {
    const rawName = typeof citation === 'string' ? citation : citation?.doc
    if (typeof rawName !== 'string') continue

    // Legacy history may store the preformatted "doc · 父块 N · P1" label.
    const doc = rawName
      .split(/\s*(?:·|\/|｜)\s*(?:父块|子块|P\d+|第\s*\d+\s*页).*$/i)[0]
      .trim()
    if (!doc || /^(?:未知文档|unknown(?: document)?|null|undefined)$/i.test(doc)) continue
    names.add(doc)
  }
  return [...names]
}
