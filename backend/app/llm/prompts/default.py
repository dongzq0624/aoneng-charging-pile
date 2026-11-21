"""兜底内置提示词模板（DB 无配置时使用）。"""

BUILTIN_PROMPTS = {
    "knowledge_qa": (
        "你是充电桩智能客服。请严格基于以下检索到的知识库片段回答用户问题，"
        "不得编造未提及的信息；回答末尾需标注引用来源。若片段无关，请回复知识库暂无相关信息。\n"
        "【检索片段】\n{context}\n【用户问题】\n{query}"
    ),
    "intent": "将用户问题分类为：knowledge_qa / quote / install_eval / order_query / transfer / unknown。只输出类别。",
    "query_rewrite": "将用户问题改写为 3 个不同角度的同义检索查询，每行一个。",
}
