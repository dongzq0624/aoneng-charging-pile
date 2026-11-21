"""语义分块 + 父子分块（方案 7.2）。"""
from __future__ import annotations


def chunk_parent(text: str, max_tokens: int = 800) -> list[str]:
    """语义切分出父块（上下文块）。骨架按段落切分。"""
    # TODO: 用 LangChain/LlamaIndex 语义分块（按句子 embedding 相似度）
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    parents = []
    buf = ""
    for p in paragraphs:
        if len(buf) + len(p) > max_tokens * 2:  # 粗略按字符估算
            parents.append(buf)
            buf = p
        else:
            buf = (buf + "\n" + p).strip()
    if buf:
        parents.append(buf)
    return parents or [text]


def chunk_children(parent: str, max_tokens: int = 200, overlap: float = 0.2) -> list[str]:
    """在父块内切子块（检索块），带重叠。"""
    step = max(1, int(max_tokens * (1 - overlap)))
    children = []
    for i in range(0, len(parent), step):
        children.append(parent[i : i + max_tokens])
        if i + max_tokens >= len(parent):
            break
    return children or [parent]
