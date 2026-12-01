# -*- coding: utf-8 -*-
"""生成演示用流程图（PNG）：判定流水线 / 审批状态机 / MCP 拓扑。

用法：python tools/draw_demo_diagrams.py
输出：docs/diagrams/*.png
"""
import os
import pathlib

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "diagrams"
OUT.mkdir(parents=True, exist_ok=True)

FONT_DIR = r"C:\Windows\Fonts"
REG = os.path.join(FONT_DIR, "msyh.ttc")
BOLD = os.path.join(FONT_DIR, "msyhbd.ttc")
if not os.path.exists(REG):
    REG = os.path.join(FONT_DIR, "simhei.ttf")
if not os.path.exists(BOLD):
    BOLD = REG

BG = "#FFFFFF"
INK = "#1F2937"
MUTED = "#6B7280"
LLM = ("#FFF3E2", "#E08A00")
CODE = ("#E8F6EC", "#2E9E4F")
DATA = ("#EAF2FE", "#3B74D8")
DONE = ("#F4EAFD", "#8B33D6")


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else REG, size)


def center_text(d, box, text, f, fill=INK):
    x0, y0, x1, y1 = box
    bbox = d.multiline_textbbox((0, 0), text, font=f, spacing=6)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.multiline_text(((x0 + x1 - w) / 2, (y0 + y1 - h) / 2), text, font=f, fill=fill, spacing=6)


def box(d, xy, text, f, colors=CODE, radius=14, width=2, text_fill=INK):
    d.rounded_rectangle(xy, radius=radius, fill=colors[0], outline=colors[1], width=width)
    center_text(d, xy, text, f, text_fill)


def arrow(d, p1, p2, color=MUTED, width=3, head=10):
    d.line([p1, p2], fill=color, width=width)
    (x1, y1), (x2, y2) = p1, p2
    if abs(x2 - x1) >= abs(y2 - y1):
        s = 1 if x2 > x1 else -1
        d.polygon([(x2, y2), (x2 - s * head, y2 - head * 0.6), (x2 - s * head, y2 + head * 0.6)], fill=color)
    else:
        s = 1 if y2 > y1 else -1
        d.polygon([(x2, y2), (x2 - head * 0.6, y2 - s * head), (x2 + head * 0.6, y2 - s * head)], fill=color)


def title(d, text, sub=""):
    d.text((70, 48), text, font=font(36, True), fill=INK)
    if sub:
        d.text((72, 104), sub, font=font(18), fill=MUTED)
def draw_pipeline():
    W, H = 1680, 1100
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    title(d, "判定流水线：8 个节点，只有 2 处调用 LLM", "橙色 = LLM；绿色 = 确定性代码；蓝色 = 外部存储")

    steps = [
        ("1  加载工单", "PG 只读：工单 / 时间线 / 行项目 / 支付 / 商品类目", DATA),
        ("2  解析投诉", "留言 → type / demand / evidence / seller_fault / confidence", LLM),
        ("3  构建 Facts", "31 个扁平事实键；缺失一律 None，不默认成 0/False", CODE),
        ("4  检索条款", "Milvus 混合检索（向量 + BM25）→ RRF → 精排", DATA),
        ("5  规则判定", "DSL 求值 → 阻断/例外/关键规则 → 三态 + 引用", CODE),
        ("6  金额计算", "优惠按货值分摊；券退券；整单特判防漂移", CODE),
        ("7  生成话术", "代码拼事实句 → LLM 只翻译 → 四重护栏", LLM),
        ("8  风险分流", "金额 + 状态 + 置信度 → auto / suggest / manual", CODE),
    ]
    x, w, h, gap = 110, 380, 74, 22
    f_main, f_note = font(22, True), font(17)
    y = 160
    centers = []
    for i, (name, note, colors) in enumerate(steps):
        b = (x, y, x + w, y + h)
        box(d, b, name, f_main, colors, radius=12)
        d.text((x + w + 40, y + 12), note, font=f_note, fill=MUTED)
        centers.append((x + w / 2, y, y + h))
        if i:
            arrow(d, (x + w / 2, y - gap + 2), (x + w / 2, y - 2))
        y += h + gap

    # 右侧图例
    lx, ly = 980, 170
    d.text((lx, ly), "为什么这样分工", font=font(24, True), fill=INK)
    lines = [
        ("LLM 只负责“读懂人话”和“说人话”", LLM[1]),
        ("时间和钱的计算全部交给代码", CODE[1]),
        ("每个节点都能单独测试、单独替换", MUTED),
        ("判定轨迹逐条可查，能回答“为什么”", MUTED),
    ]
    for i, (text, color) in enumerate(lines):
        d.ellipse((lx, ly + 52 + i * 38, lx + 10, ly + 62 + i * 38), fill=color)
        d.text((lx + 22, ly + 44 + i * 38), text, font=font(18), fill=INK)

    d.text(
        (lx, ly + 230),
        "输入：一条纠纷工单\n输出：责任 + 金额 + 引用 + 话术 + 分流",
        font=font(19),
        fill=MUTED,
        spacing=10,
    )
    img.save(OUT / "pipeline.png")
def draw_approval():
    W, H = 1600, 820
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    title(d, "人工复核：状态机与转人工原因", "只有 route = manual 的工单才进入这里")

    f_state, f_label = font(26, True), font(18)
    states = [
        ("pending\n待复核", 140, CODE),
        ("in_progress\n复核中", 620, LLM),
        ("done\n已完成", 1100, DONE),
    ]
    y = 210
    for text, x, colors in states:
        box(d, (x, y, x + 300, y + 130), text, f_state, colors, radius=18)

    arrow(d, (445, y + 65), (612, y + 65), width=4, head=14)
    d.text((455, y + 20), "领取 claim", font=f_label, fill=MUTED)
    arrow(d, (925, y + 65), (1092, y + 65), width=4, head=14)
    d.text((930, y + 20), "给结论 decide", font=f_label, fill=MUTED)

    # 直接给结论的弧线
    d.arc((300, y + 80, 1150, y + 250), start=0, end=180, fill=MUTED, width=3)
    arrow(d, (1250, y + 160), (1252, y + 145), color=MUTED)
    d.text((640, y + 205), "也可以跳过领取，直接给结论", font=f_label, fill=MUTED)

    # 原因
    d.text((140, 520), "什么情况下转人工", font=font(24, True), fill=INK)
    reasons = [
        "信息不足：关键事实缺失，判不出来",
        "疑似注入：留言试图操纵系统",
        "金额超阈值：应退 ≥ 500",
        "类目例外 / 低置信：需要人确认",
    ]
    for i, text in enumerate(reasons):
        d.text((150, 566 + i * 40), f"·  {text}", font=font(19), fill=INK)

    d.text(
        (760, 520),
        "结论：同意 / 驳回 / 修改后通过\n"
        "终态之后不可再改（重复提交返回 400）\n"
        "记录处理人、备注、完成时间",
        font=font(19),
        fill=MUTED,
        spacing=12,
    )
    img.save(OUT / "approval.png")
def draw_mcp():
    W, H = 1680, 900
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    title(d, "MCP 工具化：让 AI 客户端直接调用判定能力", "客户端 → MCP Server（5 个工具）→ 现有服务")

    f_box, f_item = font(22, True), font(17)
    box(d, (60, 230, 440, 470), "", f_box, DATA, radius=16)
    d.text((92, 268), "MCP 客户端", font=font(22, True), fill=INK)
    d.text((92, 312), "Claude Desktop", font=font(18), fill=INK)
    d.text((92, 348), "DSH / Cursor", font=font(18), fill=INK)

    box(d, (520, 200, 980, 500), "", f_box, LLM, radius=16)
    d.text((552, 220), "ClaimPilot MCP Server", font=font(22, True), fill=INK)

    tools = [
        "judge_ticket        跑完整判定",
        "get_ticket          工单详情",
        "search_rules        混合检索条款",
        "get_rule            规则全文",
        "list_review_tasks   复核队列",
    ]
    for i, text in enumerate(tools):
        d.text((552, 285 + i * 40), text, font=f_item, fill=INK)

    targets = [
        ("PostgreSQL\n工单 / 规则 / 复核", 1180, 160, CODE),
        ("Milvus\n向量 + BM25 检索", 1180, 300, CODE),
        ("Neo4j\n类目例外", 1180, 440, CODE),
        ("LLM API\n抽取 + 话术翻译", 1180, 580, CODE),
    ]
    for text, x, yy, colors in targets:
        box(d, (x, yy, x + 320, yy + 100), text, font(19, True), colors, radius=14)
        arrow(d, (982, 350), (x - 8, yy + 50), color=MUTED, width=3, head=10)

    arrow(d, (444, 350), (512, 350), color=MUTED, width=4, head=14)
    d.text((448, 310), "stdio / HTTP", font=font(16), fill=MUTED)

    d.text((80, 600), "安全边界", font=font(24, True), fill=INK)
    notes = [
        "judge_ticket 只计算、不写业务库",
        "list_review_tasks 只读，不改状态",
        "HTTP 模式只绑定 127.0.0.1",
        "每次判定消耗两次 LLM 调用",
    ]
    for i, text in enumerate(notes):
        d.text((92, 646 + i * 36), f"·  {text}", font=font(18), fill=MUTED)

    img.save(OUT / "mcp.png")


if __name__ == "__main__":
    draw_pipeline()
    draw_approval()
    draw_mcp()
    print("saved:", [str(p.name) for p in sorted(OUT.glob("*.png"))])
