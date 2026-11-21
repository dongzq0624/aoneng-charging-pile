"""安装条件评估工具：调用规则引擎判定，LLM 仅生成解释（方案 6.5）。"""
from __future__ import annotations

from app.services.install_rules import evaluate_install


async def evaluate(args: dict) -> dict:
    return evaluate_install(args)
