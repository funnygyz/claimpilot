# -*- coding: utf-8 -*-
"""绘制 ClaimPilot 系统架构图（PNG）"""
import os
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1150
BG = "white"

FONT_DIR = r"C:\Windows\Fonts"
REG = os.path.join(FONT_DIR, "msyh.ttc")
BOLD = os.path.join(FONT_DIR, "msyhbd.ttc")
if not os.path.exists(REG):
    REG = os.path.join(FONT_DIR, "simhei.ttf")
if not os.path.exists(BOLD):
    BOLD = REG

def f(size, bold=False):
    return ImageFont.truetype(BOLD if bold else REG, size)

F_TITLE = f(34, True)
F_SUB = f(17)
F_LAYER = f(19, True)
F_BOX_T = f(17, True)
F_STEP_T = f(16, True)
F_BOX_S = f(13)
F_NOTE = f(15)
F_STRIP = f(16, True)
F_ITEM = f(14)

COLORS = {
    "access": ("#EAF2FE", "#3B74D8"),
    "orche": ("#FFF3E2", "#E08A00"),
    "cap": ("#E8F6EC", "#2E9E4F"),
    "data": ("#F4EAFD", "#8B33D6"),
    "gov": ("#FDECEA", "#D93025"),
}

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

def center_text(x, y, text, font, fill="#1F2937"):
    bbox = d.textbbox((0, 0), text, font=font)
    d.text((x - (bbox[2] - bbox[0]) / 2, y - (bbox[3] - bbox[1]) / 2 - bbox[1]), text, font=font, fill=fill)

def box(x, y, w, h, title, subs, kind, title_font=F_BOX_T, sub_font=F_BOX_S, radius=12):
    fill, border = COLORS[kind]
    d.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=fill, outline=border, width=2)
    ty = y + h * 0.32
    center_text(x + w / 2, ty, title, title_font)
    sy = y + h * 0.64
    total = len(subs)
    for i, s in enumerate(subs):
        center_text(x + w / 2, sy + i * 20 - (total - 1) * 10, s, sub_font, fill="#4B5563")

def arrow_down(x, y1, y2, color="#9AA3AE", width=3):
    d.line([x, y1, x, y2 - 12], fill=color, width=width)
    d.polygon([(x - 8, y2 - 14), (x + 8, y2 - 14), (x, y2)], fill=color)

def arrow_right(x1, x2, y, color="#9AA3AE", width=3, dashed=True):
    if dashed:
        xx = x1
        while xx < x2 - 12:
            d.line([xx, y, min(xx + 8, x2 - 12), y], fill=color, width=width)
            xx += 14
    else:
        d.line([x1, y, x2 - 12, y], fill=color, width=width)
    d.polygon([(x2 - 14, y - 8), (x2 - 14, y + 8), (x2, y)], fill=color)
d.text((70, 42), "ClaimPilot 系统架构", font=F_TITLE, fill="#111827")
d.text((70, 92), "跨境电商售后纠纷判定 Agent · LangGraph 编排 + 规则引擎算钱 + 混合检索 + 全链路评估", font=F_SUB, fill="#6B7280")
d.line([70, 128, W - 70, 128], fill="#E5E7EB", width=2)

LX, LW = 40, 130
CX0, CX1 = 200, 1490
GX0, GX1 = 1530, 1880

def layer_label(y, h, text, sub, kind):
    fill, border = COLORS[kind]
    d.rounded_rectangle([LX, y, LX + LW, y + h], radius=10, fill=fill, outline=border, width=2)
    center_text(LX + LW / 2, y + h / 2 - 12, text, F_LAYER, fill=border)
    center_text(LX + LW / 2, y + h / 2 + 16, sub, f(12), fill="#6B7280")
y1, h1 = 150, 96
layer_label(y1, h1, "接入层", "入口", "access")
bw = (CX1 - CX0 - 3 * 16) / 4
for i, (t, s) in enumerate([
    ("商家售后工作台", ["Vue 3 + Element Plus"]),
    ("工作台服务", ["Django 5 + DRF · 权限/聚合"]),
    ("平台 Webhook", ["Django 视图 · 幂等消费"]),
    ("MCP Client", ["ERP / 客服 SaaS 调用"]),
]):
    box(CX0 + i * (bw + 16), y1, bw, h1, t, s, "access")
y2, h2 = 292, 190
layer_label(y2, h2, "编排层", "LangGraph", "orche")
steps = [("① 工单解析", ["多语言/证据"]), ("② 时间线重建", ["纯代码"]), ("③ 规则检索", ["版本+过滤"]),
         ("④ 责任判定", ["规则引擎"]), ("⑤ 金额计算", ["分摊/运费"]), ("⑥ 处置话术", ["母语生成"]),
         ("⑦ 风险分流", ["人工审批"])]
n = len(steps)
gap = 10
bw2 = (CX1 - CX0 - (n - 1) * gap) / n
bx = CX0
for i, (t, s) in enumerate(steps):
    box(bx, y2, bw2, 112, t, s, "orche", title_font=F_STEP_T)
    if i < n - 1:
        arrow_right(bx + bw2, bx + bw2 + gap, y2 + 56, color="#E08A00", width=3)
    bx += bw2 + gap
d.rounded_rectangle([CX0, y2 + 126, CX1, y2 + 126 + 50], radius=8, fill="#FFFFFF", outline="#E08A00", width=2)
center_text((CX0 + CX1) / 2, y2 + 151,
            "StateGraph 状态机 · Checkpointer 工单续跑（中断可恢复）· 7 步中仅 2 步调用 LLM，其余为纯代码",
            F_NOTE, fill="#8A5800")
y3, h3 = 528, 130
layer_label(y3, h3, "能力层", "核心服务", "cap")
caps = [("规则检索", ["稠密 + BM25", "RRF + Rerank"]),
        ("规则引擎", ["SLA / 窗口", "优惠分摊"]),
        ("纠纷图谱", ["Neo4j 多跳", "类目例外"]),
        ("MCP 工具层", ["FastMCP", "订单/物流/退款"]),
        ("卖家策略记忆", ["Mem0", "店铺个性化"])]
bw3 = (CX1 - CX0 - 4 * 16) / 5
for i, (t, s) in enumerate(caps):
    box(CX0 + i * (bw3 + 16), y3, bw3, h3, t, s, "cap")
y4, h4 = 706, 110
layer_label(y4, h4, "数据层", "存储", "data")
datas = [("Milvus 3.x", ["规则条款向量"]), ("PostgreSQL", ["工单/时间线/审计"]),
         ("Neo4j", ["类目规则依赖"]), ("Redis", ["缓存/限流/队列"]), ("对象存储", ["买家凭证图片"])]
bw4 = (CX1 - CX0 - 4 * 16) / 5
for i, (t, s) in enumerate(datas):
    box(CX0 + i * (bw4 + 16), y4, bw4, h4, t, s, "data")
cx = (CX0 + CX1) / 2
arrow_down(cx, y1 + h1 + 4, y2 - 6, width=4)
arrow_down(cx, y2 + h2 + 4, y3 - 6, width=4)
arrow_down(cx, y3 + h3 + 4, y4 - 6, width=4)
arrow_right(CX1 + 2, GX0 - 4, y2 + 40, dashed=True)
arrow_right(CX1 + 2, GX0 - 4, y3 + 40, dashed=True)
gy0, gy1 = 150, y4 + h4
d.rounded_rectangle([GX0, gy0, GX1, gy1], radius=14, fill="#FFF8F7", outline=COLORS["gov"][1], width=3)
center_text((GX0 + GX1) / 2, gy0 + 34, "质量与治理", F_STRIP, fill=COLORS["gov"][1])
d.line([GX0 + 24, gy0 + 60, GX1 - 24, gy0 + 60], fill="#F3C3BE", width=2)

items = [
    ("Langfuse", ["全链路 Trace", "Prompt 版本", "复核回流"]),
    ("Ragas", ["判定说明忠实度", "引用准确率", "300 条标注集"]),
    ("CI 门禁", ["指标下降即阻断", "GitHub Actions"]),
    ("安全治理", ["指令隔离/注入检测", "工具白名单·金额不可改", "PII 脱敏·审计留痕"]),
    ("可观测", ["p95 延迟 · 单均成本", "大促队列削峰"]),
]
iy = gy0 + 82
for title, subs in items:
    d.text((GX0 + 26, iy), title, font=f(16, True), fill="#7A1F18")
    iy += 26
    for s in subs:
        d.text((GX0 + 28, iy), "· " + s, font=F_ITEM, fill="#5B6572")
        iy += 21
    iy += 14
d.line([70, 862, W - 70, 862], fill="#E5E7EB", width=2)
notes = [
    ("离线规则库", "抓取平台规则 → 去重 → 解析转 MD → 按条款号切分 → LLM 抽取条件/例外 → 人工抽检 → PG/Milvus/Neo4j 入库 → 版本 superseded"),
    ("在线判定", "工单解析 → 时间线重建 → 规则检索 → 责任判定 → 金额计算 → 处置话术 → 风险分流（高额强制人工）"),
    ("质量闭环", "300 条人工裁定 → 抽取/判定/金额/生成四层指标 → CI 门禁 → 复核回流成评估集"),
]
ny = 884
for k, v in notes:
    d.rounded_rectangle([70, ny - 6, 186, ny + 26], radius=6, fill="#F3F4F6")
    d.text((84, ny), k, font=f(15, True), fill="#374151")
    d.text((204, ny), v, font=f(14), fill="#4B5563")
    ny += 56

OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "ClaimPilot-架构图.png",
)
img = img.crop((0, 0, W, 1052))
img.save(OUT, "PNG")
print("saved", img.size, OUT)
