"""报价单 PDF 生成（reportlab）。

与前端 Drawer 视觉严格一致：大标题 + 三栏 meta + 蓝色分隔线 + 深色边框表格 + tfoot 合计行。
"""
from __future__ import annotations

import io
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ---------- 注册中文字体 ----------
_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"/System/Library/Fonts/PingFang.ttc",
    r"/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]
_CN_FONT = "Helvetica"
for _p in _FONT_CANDIDATES:
    try:
        if Path(_p).exists():
            pdfmetrics.registerFont(TTFont("CN", _p))
            _CN_FONT = "CN"
            break
    except Exception:
        continue

# ---------- 辅助 ----------
def _fmt_yuan(cents: int | float) -> str:
    return f"{int(cents) / 100:.2f}"

def _num_to_chinese(amount: float) -> str:
    """人民币金额转中文大写。"""
    if not amount and amount != 0:
        return ""
    digits = ["零", "壹", "贰", "叁", "肆", "伍", "陆", "柒", "捌", "玖"]
    units = ["", "拾", "佰", "仟"]
    big_units = ["", "万", "亿"]
    yuan = int(amount)

    if yuan == 0:
        return "零元整"

    yuan_str = str(yuan)
    groups: list[str] = []
    for i in range(len(yuan_str), 0, -4):
        groups.insert(0, yuan_str[max(0, i - 4):i])

    result = ""
    for gi, g in enumerate(groups):
        group_str = ""
        padded = g.zfill(4)
        for i in range(4):
            d = int(padded[i])
            if d == 0:
                if group_str and not group_str.endswith("零"):
                    group_str += "零"
            else:
                group_str += digits[d] + units[3 - i]
        group_str = group_str.rstrip("零")
        if group_str:
            group_str += big_units[len(groups) - 1 - gi]
            result += group_str
        elif result and not result.endswith("零") and gi < len(groups) - 1:
            result += "零"
    result += "元整"
    return result

# ---------- PDF 生成 ----------
def generate_quote_pdf(quote_view: dict) -> bytes:
    """quote_view 已由 quote_agent 补齐：no / customer / created_at / product_total / skus[*].unit。"""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
    )

    # ── 样式定义（严格对齐前端 Drawer）──
    styles = getSampleStyleSheet()
    _base = ParagraphStyle("base", parent=styles["Normal"],
                          fontName=_CN_FONT, fontSize=10.5, leading=15)

    # 大标题 — 26pt, 深蓝, 居中
    h_title = ParagraphStyle("title", parent=_base,
                             fontSize=22, leading=28, spaceAfter=0,
                             fontName=_CN_FONT,
                             alignment=TA_CENTER,
                             textColor=colors.HexColor("#1e3a8a"))

    # Meta 三栏样式
    meta_left = ParagraphStyle("metaL", parent=_base, fontSize=10.5,
                               alignment=TA_LEFT, textColor=colors.HexColor("#0f172a"))
    meta_center = ParagraphStyle("metaC", parent=_base, fontSize=10.5,
                                 alignment=TA_CENTER, textColor=colors.HexColor("#0f172a"))
    meta_right = ParagraphStyle("metaR", parent=_base, fontSize=10.5,
                                alignment=TA_RIGHT, textColor=colors.HexColor("#0f172a"))

    # 章节标题
    h_sec = ParagraphStyle("sec", parent=_base, fontSize=12,
                           fontName=_CN_FONT, textColor=colors.HexColor("#0f172a"),
                           spaceAfter=6)
    h_cnt = ParagraphStyle("cnt", parent=_base, fontSize=10,
                           textColor=colors.HexColor("#94a3b8"), fontName=_CN_FONT)

    elements = []

    # 1. 大标题
    elements.append(Paragraph("奥能充电 产品报价单", h_title))
    elements.append(Spacer(1, 4 * mm))

    # 2. Meta 三栏（左 / 中 / 右，合并成一个 Table 实现完美对齐）
    no_bold = f"<b>{quote_view.get('no', '')}</b>"
    cust = quote_view.get("customer") or "未填写"
    cust_bold = f"<b>{cust}</b>"
    date_str = quote_view.get("created_at", "")
    meta_row = [
        Paragraph(f"报价单号：{no_bold}", meta_left),
        Paragraph(f"客户：{cust_bold}", meta_center),
        Paragraph(f"日期：{date_str}", meta_right),
    ]
    meta_tbl = Table([meta_row], colWidths=[54 * mm, 72 * mm, 54 * mm])
    meta_tbl.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    elements.append(meta_tbl)
    elements.append(Spacer(1, 3.5 * mm))

    # 3. 蓝色分隔线
    elements.append(Table([[""]], colWidths=[180 * mm], rowHeights=[2.2],
                          style=TableStyle([
                              ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1e40af")),
                              ("TOPPADDING", (0, 0), (-1, -1), 0),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                          ])))
    elements.append(Spacer(1, 4 * mm))

    # 4. 充电桩产品表格
    skus = quote_view.get("skus", [])
    if skus:
        # 章节标题：蓝色实心方块（一个 3×3 Table 实现）+ 黑粗体 + 灰数量
        dot_tbl = Table([[""]], colWidths=[4 * mm], rowHeights=[4 * mm])
        dot_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1e40af")),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ]))
        sec_row = [
            dot_tbl,
            Paragraph(f"<b>充电桩产品</b>", h_sec),
            Paragraph(f"（{len(skus)} 款）", h_cnt),
        ]
        sec_tbl = Table([sec_row], colWidths=[5 * mm, 65 * mm, 110 * mm])
        sec_tbl.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (1, 0), (1, 0), 2),
            ("LEFTPADDING", (2, 0), (2, 0), 4),
        ]))
        elements.append(sec_tbl)
        elements.append(Spacer(1, 1.5 * mm))

        elements.append(_sku_table(skus, quote_view))

    doc.build(elements)
    return buf.getvalue()

# ---------- 表格构造（严格对齐前端 Drawer 视觉）----------
def _sku_table(skus: list, quote_view: dict) -> Table:
    """8 列表格 + tfoot 合计行（SPAN 5 / SPAN 3，边界与列对齐）。"""
    total_cents = int(quote_view.get("product_total", 0))
    cn_total = _num_to_chinese(total_cents)

    header = ["#", "产品名称", "产品型号", "单位", "数量", "单价（元）", "总价（元）", "备注"]
    data: list[list] = [header]

    for i, s in enumerate(skus):
        data.append([
            str(i + 1),
            Paragraph(
                f"<b>{s.get('name', '')}</b>",
                ParagraphStyle("nm", parent=_CN_P, fontSize=10.5,
                               leading=14, alignment=TA_LEFT, fontName=_CN_FONT),
            ),
            Paragraph(
                f"<font color='#1e40af'><b>{s.get('sku', '')}</b></font>",
                ParagraphStyle("sk", parent=_CN_P, fontSize=10,
                               leading=13, fontName=_CN_FONT),
            ),
            s.get("unit", "台"),
            str(s.get("qty", 1)),
            _fmt_yuan(s.get("price", 0)),
            _fmt_yuan(s.get("subtotal", s.get("price", 0) * s.get("qty", 1))),
            s.get("remark", "") or "",
        ])

    # 合计行（前 5 列合并，后 3 列合并 —— 与前端 tfoot colspan="5"/"3" 对齐）
    data.append([
        Paragraph(
            f"<b>合同含税总金额人民币（大写）：{cn_total}</b>",
            ParagraphStyle("grandl", parent=_CN_P, fontSize=11,
                           leading=15, fontName=_CN_FONT,
                           textColor=colors.HexColor("#0f172a")),
        ),
        "", "", "", "",  # 第 0-4 列合并成一个单元格（但 reportlab SPAN 是 merge，所以放内容在第 0 格就行）
        Paragraph(
            f"<b>¥{_fmt_yuan(total_cents)}</b>",
            ParagraphStyle("grandv", parent=_CN_P, fontSize=13,
                           leading=16, fontName=_CN_FONT,
                           textColor=colors.HexColor("#0f172a"),
                           alignment=TA_RIGHT),
        ),
        "", "",           # 第 5-7 列合并，内容在第 5 格
    ])

    # 列宽比例（对齐前端 Drawer，加 2mm padding × 2 × 8cols = 32mm，总 colWidths≈146mm）
    col_widths = [6 * mm, 42 * mm, 26 * mm, 9 * mm, 9 * mm, 20 * mm, 24 * mm, 10 * mm]

    t = Table(data, colWidths=col_widths, repeatRows=1)

    style_cmds: list = [
        ("FONTNAME", (0, 0), (-1, -1), _CN_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 10.5),
        ("GRID", (0, 0), (-1, -2), 0.5, colors.HexColor("#334155")),
        # 表头
        ("BACKGROUND", (0, 0), (-1, 0), colors.white),
        ("FONTWEIGHT", (0, 0), (-1, 0), "bold"),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, 0), 10.5),
        ("TOPPADDING", (0, 0), (-1, 0), 5),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 5),
        # 单元格内边距（2mm 每侧 —— 紧凑但不贴边）
        ("LEFTPADDING", (0, 0), (-1, -1), 2 * mm),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2 * mm),
        ("TOPPADDING", (0, 1), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
        # 数据对齐
        ("ALIGN", (0, 1), (0, -2), "CENTER"),
        ("ALIGN", (3, 1), (4, -2), "CENTER"),
        ("ALIGN", (5, 1), (6, -2), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        # ── 合计行 ──
        ("SPAN", (0, -1), (4, -1)),
        ("SPAN", (5, -1), (7, -1)),
        ("FONTWEIGHT", (0, -1), (-1, -1), "bold"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.white),
        ("ALIGN", (5, -1), (7, -1), "RIGHT"),
        ("TOPPADDING", (0, -1), (-1, -1), 7),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
        ("LINEABOVE", (0, -1), (-1, -1), 0.5, colors.HexColor("#334155")),
    ]
    t.setStyle(TableStyle(style_cmds))
    return t

# ---------- 基础样式（给 inline Paragraph 用）----------
_CN_P = ParagraphStyle("cn", fontName=_CN_FONT, fontSize=10.5, leading=14,
                       textColor=colors.HexColor("#0f172a"))
