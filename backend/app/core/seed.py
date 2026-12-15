"""测试数据种子：幂等插入演示数据，供前端各页面联调展示。

幂等策略：以 sys_dashboard_stat 表存在 key='stat_cards' 作为"已 seed"标记，
存在则跳过全部插入，避免重复。如需重置，清空 aoneng 库各表或删库重建即可。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.core.security import hash_password
from app.models.db.session import ChatMessage, ChatSession
from app.models.db.dashboard import DashboardStat
from app.models.db.knowledge import KnowledgeCategory, KnowledgeChunk, KnowledgeDoc
from app.models.db.prompt import Prompt
from app.models.db.quote import Quote
from app.models.db.ticket import Ticket
from app.models.db.user import User

logger = get_logger(__name__)

# 演示数据统一默认密码（仅开发环境植入；全部标记首登强制改密，见 R1）
DEFAULT_PWD = "123456"

async def is_seeded(session) -> bool:
    row = await session.scalar(
        select(DashboardStat).where(DashboardStat.stat_key == "stat_cards")
    )
    return row is not None

async def seed_all() -> None:
    """全量插入演示数据（幂等）。"""
    async with AsyncSessionLocal() as session:
        if await is_seeded(session):
            logger.info("检测到种子数据已存在，跳过 seed")
            return

        now = datetime.now()

 # ---- 1. 用户（admin + 坐席）----
        admin = User(id=1, username="admin", name="系统管理员", role="admin",
                     permissions=["*"], is_active=True, must_change_password=True,
                     password_hash=hash_password(DEFAULT_PWD))
        agents = [
            User(username="zhang", name="张工", role="agent", permissions=["ticket:*"], is_active=True, must_change_password=True, password_hash=hash_password(DEFAULT_PWD)),
            User(username="li", name="李工", role="agent", permissions=["ticket:*"], is_active=True, must_change_password=True, password_hash=hash_password(DEFAULT_PWD)),
            User(username="wang", name="王工", role="agent", permissions=["ticket:*"], is_active=True, must_change_password=True, password_hash=hash_password(DEFAULT_PWD)),
            User(username="zhao", name="赵工", role="agent", permissions=["ticket:*"], is_active=True, must_change_password=True, password_hash=hash_password(DEFAULT_PWD)),
            User(username="kefu", name="客服", role="agent", permissions=["ticket:*"], is_active=True, must_change_password=True, password_hash=hash_password(DEFAULT_PWD)),
            User(username="operator1", name="运营专员", role="operator", permissions=["knowledge:*","quote:*"], is_active=True, must_change_password=True, password_hash=hash_password(DEFAULT_PWD)),
        ]
        session.add(admin)
        session.add_all(agents)
        await session.flush()  # 拿到 id
        agent_map = {a.name: a.id for a in agents}

 # ---- 2. 会话 ----
        sessions = [
            ChatSession(user_id=1, title="故障码 E08 排查咨询", status="active", created_at=now - timedelta(hours=2)),
            ChatSession(user_id=1, title="7kW 家用桩安装条件评估", status="closed", created_at=now - timedelta(days=1, hours=3)),
            ChatSession(user_id=1, title="DC 120kW 直流桩报价", status="closed", created_at=now - timedelta(days=1, hours=6)),
            ChatSession(user_id=1, title="订单安装进度查询", status="closed", created_at=now - timedelta(days=3)),
            ChatSession(user_id=1, title="APP 无法启动充电", status="active", created_at=now - timedelta(days=3, hours=2)),
            ChatSession(user_id=1, title="充电桩运维保养周期", status="closed", created_at=now - timedelta(days=5)),
            ChatSession(user_id=1, title="峰谷电价计费规则咨询", status="active", created_at=now - timedelta(hours=5)),
        ]
        session.add_all(sessions)
        await session.flush()
        sids = [s.id for s in sessions]

 # ---- 3. 消息 ----
        messages = [
 # 会话 1：E08 完整对话
            ChatMessage(session_id=sids[0], role="user", content="你好，我的充电桩显示故障码 E08，充不上电，怎么处理？", created_at=now - timedelta(hours=2, minutes=10)),
            ChatMessage(
                session_id=sids[0], role="assistant",
                content='<p>故障码 <b>E08</b> 通常表示<strong>漏保（剩余电流保护）动作</strong>，建议按以下步骤排查：</p><ol><li>检查充电桩输入端接线是否松动、受潮</li><li>测量供电回路对地绝缘电阻，应 ≥ 0.5MΩ</li><li>尝试复位漏保开关（按 TEST 后复位）</li><li>若仍告警，可能是内部 RCMU 模块故障，需联系售后更换</li></ol>',
                citations=["《充电桩故障码手册》P12", "《安装调试规范》4.2 节"],
                agent_trace=["意图识别 → 故障问答", "检索召回 12 条 → 重排取 Top3", "匹配故障码 E08 字典", "回答合成（带引用）"],
                created_at=now - timedelta(hours=2, minutes=9),
            ),
 # 会话 2：安装评估
            ChatMessage(session_id=sids[1], role="user", content="我想装个 7kW 家用桩，需要什么条件？", created_at=now - timedelta(days=1, hours=3)),
            ChatMessage(
                session_id=sids[1], role="assistant",
                content="<p>安装 7kW 家用交流桩需满足：</p><ol><li>车位有独立电表且容量 ≥ 7kW（建议 10kW 以上裕量）</li><li>物业同意施工并出具许可证明</li><li>接地电阻 ≤ 4Ω，具备可靠 PE 线</li><li>进线线缆 ≥ 6mm² 铜芯，长度 ≤ 30m</li></ol><p>满足以上条件可在线提交安装评估。</p>",
                citations=["《家用充电桩安装指南》2.1 节"],
                agent_trace=["意图识别 → 安装评估", "规则引擎校验 4 项前置条件", "生成评估结论"],
                created_at=now - timedelta(days=1, hours=3, minutes=1),
            ),
 # 会话 3：报价
            ChatMessage(session_id=sids[2], role="user", content="4 台 120kW 直流桩多少钱？", created_at=now - timedelta(days=1, hours=6)),
            ChatMessage(
                session_id=sids[2], role="assistant",
                content="<p>已为您生成报价：DC-120kW 直流桩 × 4，含 60kW 功率模块与 3 年质保，含税总价 <b>¥ 268,000</b>。详情请见报价中心。</p>",
                citations=["报价单 BJ20261119001"],
                agent_trace=["意图识别 → 报价", "确定性金额计算", "LLM 生成文案"],
                created_at=now - timedelta(days=1, hours=6, minutes=1),
            ),
 # 会话 4：订单查询
            ChatMessage(session_id=sids[3], role="user", content="我的安装订单到哪一步了？", created_at=now - timedelta(days=3)),
            ChatMessage(
                session_id=sids[3], role="assistant",
                content="<p>您的订单（订单号 ORD20261115003）当前状态：<b>线缆敷设完成，待接电调试</b>，预计 2 个工作日内完成。</p>",
                agent_trace=["意图识别 → 订单查询", "调用订单中心工具"],
                created_at=now - timedelta(days=3, minutes=1),
            ),
 # 会话 5：APP 问题
            ChatMessage(session_id=sids[4], role="user", content="APP 点启动充电没反应", created_at=now - timedelta(days=3, hours=2)),
            ChatMessage(
                session_id=sids[4], role="assistant",
                content="<p>请尝试：① 关闭 APP 重新打开并下拉刷新；② 检查蓝牙是否开启且靠近桩体；③ 确认桩体 4G 信号正常。若仍无法启动，已为您转接人工坐席。</p>",
                agent_trace=["意图识别 → 故障问答", "检索 → 重排 → 生成", "低于置信阈值 → 转人工"],
                created_at=now - timedelta(days=3, hours=2, minutes=1),
            ),
        ]
        session.add_all(messages)

 # ---- 4. 知识库文档 ----
        docs = [
            KnowledgeDoc(name="交流充电桩 AC-7kW 产品说明书.pdf", category="产品说明书", file_type="pdf", status="ready", chunk_count=328, created_at=now - timedelta(days=2)),
            KnowledgeDoc(name="直流快充桩 DC-120kW 技术规格书.pdf", category="产品说明书", file_type="pdf", status="ready", chunk_count=512, created_at=now - timedelta(days=3)),
            KnowledgeDoc(name="家用充电桩安装调试规范.pdf", category="安装指南", file_type="pdf", status="ready", chunk_count=196, created_at=now - timedelta(days=4)),
            KnowledgeDoc(name="充电桩故障码速查手册.pdf", category="故障码手册", file_type="pdf", status="ready", chunk_count=88, created_at=now - timedelta(days=5)),
            KnowledgeDoc(name="2026 版充电服务条款.docx", category="服务条款", file_type="docx", status="processing", chunk_count=64, created_at=now - timedelta(days=1)),
            KnowledgeDoc(name="商业地产充电桩施工指南.pdf", category="安装指南", file_type="pdf", status="processing", chunk_count=0, created_at=now - timedelta(hours=8)),
            KnowledgeDoc(name="直流超充桩 DC-180kW 液冷技术白皮书.pdf", category="产品说明书", file_type="pdf", status="ready", chunk_count=240, created_at=now - timedelta(days=6)),
        ]
        session.add_all(docs)
        await session.flush()
        dids = [d.id for d in docs]

 # ---- 5. 文档分块（示例）----
        chunks = [
            KnowledgeChunk(doc_id=dids[0], parent_id=f"p{dids[0]}-1", content="AC-7kW 交流桩额定输入电压 220V，额定电流 32A，防护等级 IP54……", section="技术参数", page=5, token_count=120),
            KnowledgeChunk(doc_id=dids[0], parent_id=f"p{dids[0]}-1", content="壁挂式安装孔位间距 240mm，建议安装高度 1.2~1.5m……", section="安装说明", page=12, token_count=95),
            KnowledgeChunk(doc_id=dids[3], parent_id=f"p{dids[3]}-1", content="故障码 E08：剩余电流保护动作，检查输入接线与绝缘电阻……", section="故障码 E08", page=12, token_count=110),
            KnowledgeChunk(doc_id=dids[3], parent_id=f"p{dids[3]}-1", content="故障码 E01：急停回路断开，检查急停按钮是否旋起……", section="故障码 E01", page=8, token_count=80),
            KnowledgeChunk(doc_id=dids[2], parent_id=f"p{dids[2]}-1", content="家用桩安装前置条件：独立电表容量 ≥ 7kW、物业许可、接地可靠……", section="2.1 前置条件", page=6, token_count=150),
        ]
        session.add_all(chunks)

 # ---- 6. 报价单 ----
        quotes = [
            Quote(quote_no="BJ20261119001", user_id=1, customer_name="华润置地 · 万象城地下车库",
                  config={"items": ["DC-120kW 直流桩 × 4", "60kW 功率模块", "含 3 年质保"]},
                  amount_detail={"device": 24000000, "module": 2000000, "warranty": 800000},
                  total_amount=26800000, status="confirmed", remark="已签字确认", created_at=now - timedelta(days=1)),
            Quote(quote_no="BJ20261118002", user_id=1, customer_name="万科城 · 业主家用车位",
                  config={"items": ["AC-7kW 交流桩 × 12", "壁挂式安装", "含漏保开关"]},
                  amount_detail={"device": 3600000, "install": 240000},
                  total_amount=3840000, status="pending_confirm", remark="待业主确认", created_at=now - timedelta(days=2)),
            Quote(quote_no="BJ20261117003", user_id=1, customer_name="国家电网 · 高速服务区",
                  config={"items": ["DC-180kW 超充桩 × 8", "液冷散热", "含运营平台对接"]},
                  amount_detail={"device": 88000000, "cooling": 6000000, "platform": 2000000},
                  total_amount=96000000, status="resolved", remark="已交付运营", created_at=now - timedelta(days=3)),
            Quote(quote_no="BJ20261115004", user_id=1, customer_name="碧桂园社区 · 公共车位",
                  config={"items": ["AC-7kW 交流桩 × 20", "落地式安装", "含运营平台对接"]},
                  amount_detail={"device": 6000000, "install": 1000000, "platform": 1000000},
                  total_amount=8000000, status="pending_confirm", remark="方案待审", created_at=now - timedelta(days=5)),
        ]
        session.add_all(quotes)

 # ---- 7. 工单 ----
        tickets = [
            Ticket(ticket_no="T2031", user_id=1, type="install", title="家用桩上门安装", description="万科城 3 栋 B2 车位，电表已就位", status="pending", priority="high", handler_id=agent_map["张工"], contact="138****1234", created_at=now - timedelta(hours=1)),
            Ticket(ticket_no="T2030", user_id=1, type="after_sales", title="DC 桩屏幕黑屏", description="万象城 B2 区 04 号桩，按下无反应", status="pending", priority="urgent", handler_id=agent_map["李工"], contact="139****5678", created_at=now - timedelta(hours=2)),
            Ticket(ticket_no="T2029", user_id=1, type="install", title="服务区超充桩调试", description="京港澳高速保定服务区，8 台 180kW", status="processing", priority="high", handler_id=agent_map["王工"], contact="137****9012", created_at=now - timedelta(days=1)),
            Ticket(ticket_no="T2028", user_id=1, type="after_sales", title="故障码 E08 漏保更换", description="已更换 RCMU 模块，测试通过", status="resolved", priority="normal", handler_id=agent_map["赵工"], contact="136****3456", created_at=now - timedelta(days=1, hours=5)),
            Ticket(ticket_no="T2027", user_id=1, type="install", title="交流桩批量安装", description="小区 12 台全部通电验收", status="resolved", priority="normal", handler_id=agent_map["张工"], contact="135****7890", created_at=now - timedelta(days=2)),
            Ticket(ticket_no="T2026", user_id=1, type="after_sales", title="APP 无法启动", description="用户侧网络问题，已引导解决", status="closed", priority="low", handler_id=agent_map["客服"], contact="134****2345", created_at=now - timedelta(days=2, hours=4)),
        ]
        session.add_all(tickets)

 # ---- 8. 提示词 ----
        prompts = [
            Prompt(key="qa", version=3, name="知识问答系统提示词",
                   content="你是充电桩智能客服助手，请基于检索到的知识库内容回答用户问题。回答必须附带引用来源，若无相关内容则明确告知暂无信息。",
                   gray_percent=100, is_active=True, description="RAG 知识问答主提示词", created_at=now - timedelta(days=1)),
            Prompt(key="intent", version=2, name="意图识别提示词",
                   content="请判断用户问题的意图类别：产品咨询 / 安装评估 / 故障问答 / 订单查询 / 报价 / 转人工 / 其他，仅输出类别。",
                   gray_percent=100, is_active=True, description="意图分类提示词", created_at=now - timedelta(days=2)),
            Prompt(key="rewrite", version=1, name="查询改写提示词",
                   content="请将用户口语化问题改写为 3 个用于检索的规范查询，覆盖不同表达角度。",
                   gray_percent=50, is_active=True, description="查询改写（灰度 50%）", created_at=now - timedelta(days=3)),
        ]
        session.add_all(prompts)

 # ---- 9. Dashboard 统计快照 ----
        stats = [
            DashboardStat(stat_key="stat_cards", stat_value=[
                {"key": "session", "label": "今日会话", "value": 1286, "unit": "次", "icon": "ChatDotRound", "trend": "12.5%", "up": True},
                {"key": "resolve", "label": "问题解决率", "value": 92, "unit": "%", "icon": "CircleCheck", "trend": "3.2%", "up": True},
                {"key": "hit", "label": "RAG 命中率", "value": 87, "unit": "%", "icon": "Aim", "trend": "5.1%", "up": True},
                {"key": "agents", "label": "在线坐席", "value": 24, "unit": "人", "icon": "User", "trend": "2.0%", "up": False},
            ]),
            DashboardStat(stat_key="trend", stat_value={
                "days": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"],
                "sessions": [820, 932, 1001, 934, 1290, 1330, 1286],
            }),
            DashboardStat(stat_key="intent", stat_value=[
                {"name": "产品咨询", "value": 1048},
                {"name": "安装评估", "value": 735},
                {"name": "故障问答", "value": 580},
                {"name": "订单查询", "value": 484},
                {"name": "其他", "value": 300},
            ]),
            DashboardStat(stat_key="hit", stat_value={
                "months": ["1月", "2月", "3月", "4月", "5月", "6月"],
                "values": [72, 76, 80, 83, 85, 87],
            }),
            DashboardStat(stat_key="ticket", stat_value=[
                {"name": "待处理", "value": 45},
                {"name": "处理中", "value": 80},
                {"name": "已完成", "value": 120},
                {"name": "已取消", "value": 12},
            ]),
        ]
        session.add_all(stats)

        await session.commit()
        logger.info("种子数据插入完成：坐席{}名 / 会话{}条 / 文档{}份 / 报价{}单 / 工单{}条 / 提示词{}个",
                    len(agents), len(sessions), len(docs), len(quotes), len(tickets), len(prompts))

# ---- 知识库默认分类（左侧分类栏；与 CATEGORY_COLOR_MAP 配色对齐）----
DEFAULT_CATEGORIES = [
    ("故障问答", "#fa8c16"),
    ("产品选型咨询", "#00c48c"),
    ("安装规范问答", "#722ed1"),
    ("政策/计费规则", "#eb2f96"),
    ("未分类", "#8c8c8c"),
]

async def seed_categories() -> None:
    """初始化知识库默认分类（幂等：表为空时才插入，独立于 seed_all）。"""
    async with AsyncSessionLocal() as session:
        existing = await session.scalar(select(KnowledgeCategory).limit(1))
        if existing is not None:
            return
        for idx, (name, color) in enumerate(DEFAULT_CATEGORIES):
            session.add(KnowledgeCategory(name=name, color=color, sort=idx))
        await session.commit()
        logger.info("已初始化知识库默认分类：{} 个", len(DEFAULT_CATEGORIES))
