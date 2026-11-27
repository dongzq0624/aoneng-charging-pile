"""报价单 PDF 生成（reportlab）。

字体：优先微软雅黑 msyh.ttc，回退 simhei.ttf（黑体）。
表格样式：蓝白配色，与前端详情抽屉一致。
"""
from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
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
_CN_FONT = "Helvetica"  # 兜底，注册失败时用，但会缺字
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
    return f"{cents / 100:.2f}"


def _num_to_chinese(amount: float) -> str:
    """人民币金额转中文大写（轻量版）。"""
    if not amount and amount != 0:
        return ""
    digits = ["零", "壹", "贰", "叁", "肆", "伍", "陆", "柒", "捌", "玖"]
    units = ["", "拾", "佰", "仟"]
    big_units = ["", "万", "亿", "兆"]
    yuan = int(amount)
    fen_total = round((amount - yuan) * 100)
    jiao = fen_total // 10
    fen = fen_total % 10

    if yuan == 0 and jiao == 0 and fen == 0:
        return "零元整"

    result = ""
    if yuan > 0:
        yuan_str = str(yuan)
        groups: list[str] = []
        for i in range(len(yuan_str), 0, -4):
            groups.insert(0, yuan_str[max(0, i - 4):i])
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
        result += "元"

    if jiao > 0 or fen > 0:
        if jiao > 0:
            result += digits[jiao] + "角"
        elif yuan > 0:
            result += "零"
        if fen > 0:
            result += digits[fen] + "分"
    else:
        result += "整"
    return result


# ---------- PDF 生成 ----------
def generate_quote_pdf(quote_view: dict) -> bytes:
    """quote_view 是后端 _quote_view 已标准化后的 dict。返回 PDF bytes。"""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm)
    styles = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=styles["Normal"],
                          fontName=_CN_FONT, fontSize=10, leading=14)
    h1 = ParagraphStyle("h1", parent=base, fontSize=18,
                        alignment=1, textColor=colors.HexColor("#0f172a"),
                        spaceAfter=4, fontName=_CN_FONT)
    h2 = ParagraphStyle("h2", parent=base, fontSize=11,
                        textColor=colors.HexColor("#0f172a"), fontName=_CN_FONT)
    h2_prod = ParagraphStyle("h2p", parent=h2,
                             textColor=colors.HexColor("#1e3a8a"), fontName=_CN_FONT)
    h2_acc = ParagraphStyle("h2a", parent=h2,
                            textColor=colors.HexColor("#c2410c"), fontName=_CN_FONT)
    h2_svc = ParagraphStyle("h2s", parent=h2,
                            textColor=colors.HexColor("#15803d"), fontName=_CN_FONT)
    meta = ParagraphStyle("meta", parent=base, fontSize=9.5,
                          textColor=colors.HexColor("#475569"), fontName=_CN_FONT)
    foot_s = ParagraphStyle("foot", parent=base, fontSize=9,
                            textColor=colors.HexColor("#94a3b8"), alignment=1, fontName=_CN_FONT)

    elements = []

    # === 标题 ===
    elements.append(Paragraph("奥能充电 产品报价单", h1))
    elements.append(Spacer(1, 3 * mm))
    elements.append(Paragraph(
        f"报价单号：<b>{quote_view['no']}</b>　客户：<b>{quote_view.get('customer','')}</b>　日期：{quote_view.get('created_at','')}",
        meta))
    elements.append(Spacer(1, 4 * mm))
    # 分割线
    elements.append(Table([[""]], colWidths=[180 * mm], rowHeights=[1.5],
                          style=TableStyle([
                              ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#111111")),
                              ("TOPPADDING", (0, 0), (-1, -1), 0),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                          ])))
    elements.append(Spacer(1, 3 * mm))

    # === 充电桩产品 ===
    skus = quote_view.get("skus", [])
    if skus:
        elements.append(Paragraph(f"<font color='#1e3a8a'>●</font> 充电桩产品（{len(skus)} 款）", h2_prod))
        elements.append(Spacer(1, 2.5 * mm))
        elements.append(_sku_table(skus, quote_view))
        elements.append(Spacer(1, 6 * mm))

    # === 配件 ===
    accs = quote_view.get("accessories", []) or quote_view.get("config_raw", {}).get("accessories", [])
    if accs:
        elements.append(Paragraph(f"<font color='#c2410c'>●</font> 配件 / 增值项（{len(accs)} 项）", h2_acc))
        elements.append(Spacer(1, 2.5 * mm))
        elements.append(_acc_svc_table(accs))
        elements.append(Spacer(1, 6 * mm))

    # === 服务 ===
    svcs = quote_view.get("services", []) or quote_view.get("config_raw", {}).get("services", [])
    if svcs:
        elements.append(Paragraph(f"<font color='#15803d'>●</font> 服务（{len(svcs)} 项）", h2_svc))
        elements.append(Spacer(1, 2.5 * mm))
        elements.append(_acc_svc_table(svcs))
        elements.append(Spacer(1, 3 * mm))

    # === 备注 ===
    if quote_view.get("remark"):
        elements.append(Paragraph(
            f"<b>备注：</b>{quote_view['remark']}",
            ParagraphStyle("remark", parent=base, fontSize=10,
                           backColor=colors.HexColor("#f1f5f9"),
                           leftIndent=6, rightIndent=6, spaceBefore=6, spaceAfter=6, fontName=_CN_FONT)))

    # === 页脚 ===
    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph("奥能充电 © 充电桩业务 · 本报价单经双方盖章后生效", foot_s))

    doc.build(elements)
    return buf.getvalue()


# ---------- 表格构造 ----------
def _sku_table(skus: list, quote_view: dict) -> Table:
    """充电桩产品 9 列表格 + 合计行。"""
    total_cents = int(quote_view.get("amount_detail", {}).get("product_total", 0))
    cn_total = _num_to_chinese(total_cents / 100)

    header = ["#", "设备名称", "规格型号", "单位", "数量", "单价（元）", "总价（元）", "备注"]
    data = [header]
    for i, s in enumerate(skus):
        name = s.get("name", "")
        price = s.get("price", 0)
        qty = s.get("qty", 1)
        subtotal = s.get("subtotal", price * qty)
        data.append([
            str(i + 1),
            Paragraph(name, ParagraphStyle("sk", fontName=_CN_FONT, fontSize=9, leading=12)),
            Paragraph(f"<font name={_CN_FONT}>{s.get('sku','')}</font>", ParagraphStyle("mono", fontName=_CN_FONT, fontSize=9)),
            s.get("unit", "套"),
            str(qty),
            _fmt_yuan(price),
            _fmt_yuan(subtotal),
            s.get("remark", "") or "",
        ])
    # 合计行（前 5 列 → 中文大写，后 3 列 → 金额）
    data.append([
        Paragraph(f"<b>合同含税价总金额人民币（大写）：{cn_total}</b>",
                  ParagraphStyle("grandl", fontName=_CN_FONT, fontSize=10, textColor=colors.HexColor("#0f172a"))),
        "", "", "",
        Paragraph(f"<b>¥{_fmt_yuan(total_cents)}</b>",
                  ParagraphStyle("grandv", fontName=_CN_FONT, fontSize=11, textColor=colors.HexColor("#0f172a"))),
        "", "",
    ])

    col_widths = [8 * mm, 52 * mm, 34 * mm, 10 * mm, 10 * mm, 20 * mm, 22 * mm, 16 * mm]
    t = Table(data, colWidths=col_widths, repeatRows=1)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), _CN_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -2), 0.4, colors.HexColor("#111111")),
        ("FONTWEIGHT", (0, 0), (-1, 0), "bold"),
        ("ALIGN", (5, 1), (6, -2), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        # 合计行
        ("SPAN", (0, -1), (4, -1)),
        ("SPAN", (5, -1), (7, -1)),
        ("TOPPADDING", (0, -1), (-1, -1), 7),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
        ("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.HexColor("#111111")),
        ("ALIGN", (5, -1), (7, -1), "RIGHT"),
    ]
    t.setStyle(TableStyle(style))
    return t


def _acc_svc_table(items: list) -> Table:
    """配件 / 服务 3 列表格 + 合计行。"""
    total_cents = sum(int(it.get("price", 0)) for it in items)
    cn_total = _num_to_chinese(total_cents / 100)

    data = [["#", "名称", "费用（元）"]]
    for i, it in enumerate(items):
        price = int(it.get("price", 0))
        data.append([
            str(i + 1),
            Paragraph(f"▸ {it.get('name','')}", ParagraphStyle("nm", fontName=_CN_FONT, fontSize=9)),
            _fmt_yuan(price) if price > 0 else "--",
        ])
    data.append([
        Paragraph(f"<b>合同含税价总金额人民币（大写）：{cn_total}</b>",
                  ParagraphStyle("grandl2", fontName=_CN_FONT, fontSize=10)),
        "",
        Paragraph(f"<b>¥{_fmt_yuan(total_cents)}</b>",
                  ParagraphStyle("grandv2", fontName=_CN_FONT, fontSize=11)),
    ])
    t = Table(data, colWidths=[8 * mm, 140 * mm, 24 * mm], repeatRows=1)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), _CN_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -2), 0.4, colors.HexColor("#111111")),
        ("FONTWEIGHT", (0, 0), (-1, 0), "bold"),
        ("ALIGN", (2, 1), (2, -2), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        # 合计行
        ("SPAN", (0, -1), (1, -1)),
        ("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.HexColor("#111111")),
    ]
    t.setStyle(TableStyle(style))
    return t
