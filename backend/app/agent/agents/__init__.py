"""子 Agent 基类 + 5 个具体 Agent 实现。

基类约束：
  - run(state) 是唯一抽象方法，返回增量 state dict（answer / citations / trace 等）
  - system_prompt / tool_names 提供默认实现，确定性 Agent（Install/Quote/Clarify）无需覆盖
  - Agent 内部禁止隐式修改 state（state.update），禁止读写 _ 开头的协作字段

5 Agent 清单：
  PlannerAgent   → 意图识别 + 槽位提取
  InstallAgent   → 确定性容量评估
  QuoteAgent     → SKU 匹配 + 报价生成
  ClarifyAgent   → 槽位缺失追问
  KnowledgeAgent → RAG 旁路
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.agent.state import AgentState


class SubAgent(ABC):
    """子 Agent 抽象基类。"""

    name: str = "base"
    description: str = ""

    def system_prompt(self, state: AgentState) -> str:
        """返回该 Agent 专属的 system prompt（LLM 驱动 Agent 覆盖，确定性 Agent 留空）。"""
        return ""

    def tool_names(self) -> list[str]:
        """该 Agent 可调用的工具白名单（当前架构不走 tools 层，返回空列表）。"""
        return []

    @abstractmethod
    async def run(self, state: AgentState) -> dict[str, Any]:
        """执行 Agent 工作流，返回增量 state dict（answer / citations / trace 等）。"""
        ...


# ============================================================================
# 5 个具体 Agent
# ============================================================================
from app.agent.agents.planner_agent import PlannerAgent      # noqa: E402
from app.agent.agents.install_agent import InstallAgent      # noqa: E402
from app.agent.agents.quote_agent import QuoteAgent          # noqa: E402
from app.agent.agents.clarify_agent import ClarifyAgent      # noqa: E402
from app.agent.agents.knowledge_agent import KnowledgeAgent  # noqa: E402

__all__ = [
    "SubAgent",
    "PlannerAgent",
    "InstallAgent",
    "QuoteAgent",
    "ClarifyAgent",
    "KnowledgeAgent",
]
