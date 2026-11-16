"""Generate 建邊流程與審核點.drawio (style follows TZZ/骨架整理/架構圖)."""
import sys
from xml.sax.saxutils import escape

OUT = sys.argv[1]
FONT = "fontFamily=Microsoft JhengHei;fontColor=#1F2933;"
BOX = "rounded=1;arcSize=8;whiteSpace=wrap;html=1;strokeWidth=1.5;align=left;verticalAlign=top;spacing=10;fontSize=12;" + FONT
STY = {
    "done": BOX + "fillColor=#F0F0F0;strokeColor=#999999;",
    "son": BOX + "fillColor=#DAE8FC;strokeColor=#6C8EBF;",
    "rev": "shape=hexagon;perimeter=hexagonPerimeter2;size=0.04;whiteSpace=wrap;html=1;strokeWidth=2;align=left;verticalAlign=top;spacingLeft=22;spacingRight=16;spacingTop=10;fontSize=12;fillColor=#FFE6CC;strokeColor=#D79B00;" + FONT,
    "user": BOX + "fillColor=#F8CECC;strokeColor=#B85450;strokeWidth=2.5;",
    "later": BOX + "fillColor=#FFFFFF;strokeColor=#999999;dashed=1;dashPattern=6 4;",
    "note": BOX + "fillColor=#FFF9E6;strokeColor=#C9B458;",
    "lane": "text;html=1;align=left;verticalAlign=middle;whiteSpace=nowrap;fontSize=13;fontStyle=1;fontColor=#33475B;fontFamily=Microsoft JhengHei;",
}
EDGE = ("edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;strokeColor=#33475B;strokeWidth=1.6;endArrow=block;endFill=1;endSize=6;"
        "fontFamily=Microsoft JhengHei;fontSize=11;fontColor=#33475B;labelBackgroundColor=#FFFFFF;")

X = [40, 400, 770, 1130, 1490]
W = [320, 330, 320, 320, 290]
ROW = [132, 384, 646, 908]
H = [200, 210, 210, 230]


def b(title, *lines):
    return f'<b style="font-size:13px">{title}</b><br>' + "<br>".join(lines)


cells = []
title = ('<b style="font-size:20px">供應鏈圖譜建邊流程與審核點（v1：寬鬆收邊、用資料估權重）</b><br>'
         '<span style="font-size:11px;color:#757575">來源：TZZ/圖譜資料/建邊計畫.md　整理日期 2026-10-13　'
         'Claude（Opus）依使用者 10/13 方向整理，隊伍未確認；步驟 1–6 由 Sonnet 執行，每步後停在審核點<br><b>狀態（2026-10-13 晚）：步驟 1–4、6 完成並通過審核；步驟 5（S2 其餘 94 家）待使用者同意；回補歷史年報待決定</b></span>')
cells.append(("title", "text;html=1;align=left;verticalAlign=middle;whiteSpace=wrap;" + FONT, title, 40, 20, 1740, 56))

lanes = ["準備", "S1｜年報「主要原料供應狀況」→ 上游具名供應商（證據 B）",
         "S2｜EDGAR 10-K、20-F 全文 → 外國客戶與供應商（證據 B 或 C）", "整合與決策"]
for i, t in enumerate(lanes):
    cells.append((f"lane{i}", STY["lane"], t, 40, ROW[i] - 48, 900, 22))

boxes = {
    "B0": ("done", 0, 0, b("步驟 0｜已完成（Opus）",
            "• 下載 104 家 FY2025 年報（doc.twse.com.tw）",
            "• 成功 95 份；9 份被 TWSE 限流（查詢過量）",
            "• 2330 pilot：§18 客戶、供應商全是代號",
            "• 掃 86 份 §18 的 10% 表：具名 0 份",
            "→ 改為寬鬆收邊、用資料估權重")),
    "B1": ("done", 0, 1, b("步驟 1｜準備（Sonnet）",
            "• 年報搬到 raw/annual_reports/FY2025/（不進 git），manifest 補 sha256",
            "• 補抓缺的 9 份：curl、間隔 ≥7 秒，遇「查詢過量」等 150 秒",
            "• 名稱字典 ref/name_dict.csv：全部上市櫃（證交所、櫃買 OpenAPI）",
            "• nodes.csv 種入池內 104 家（T0）",
            "<b>【完成】104/104 份（19 家用修訂本）；字典 1,988 列；nodes 104 列</b>")),
    "R1": ("rev", 0, 2, b("R1｜Opus 審",
            "• 104 家都在 nodes.csv",
            "• 字典 ≥1,800 列",
            "• 仍缺的年報列出原因",
            "通過 → 步驟 2；不通過 → 退回步驟 1",
            "<b>【通過】</b>")),
    "B2": ("done", 1, 0, b("步驟 2｜S1 pilot 10 家（Sonnet）",
            "• 腳本切出「主要原料供應狀況」段落，存 raw/sections/",
            "• 逐段讀出供應商，名稱照原文寫入 disclosures",
            "• source_type＝annual_report_raw_material",
            "• 名稱比對字典，比不到就留空",
            "<b>【完成】10 家 88 列</b>")),
    "R2": ("rev", 1, 1, b("R2｜Opus 審（最嚴）",
            "• 抽 3 家逐字對照 PDF",
            "• <b>任何一個編造的名稱＝不通過</b>",
            "• 漏抽 ≤10%；記錄名稱解析率",
            "通過 → 步驟 3；不通過 → 改指示、退回步驟 2",
            "<b>【通過】廣達、力成、宜鼎：編造 0、漏抽 0</b>")),
    "B3": ("done", 1, 2, b("步驟 3｜S1 全量（Sonnet）",
            "• 其餘約 85 家，做法同步驟 2",
            "• 段落存 raw/sections/〈代號〉_raw_material.txt",
            "• 找不到段落、讀不出名稱的公司列清單與原因",
            "• 統計每家筆數、未解析比例",
            "<b>【完成】兩個 Sonnet 平行；S1 共 397 列（具名 276），30 家有具名供應商</b>")),
    "R3": ("rev", 1, 3, b("R3｜Opus 審",
            "• 隨機抽 10 列對照原文",
            "• 每家筆數分布、未解析比例合理",
            "通過 → 步驟 4；不通過 → 退回步驟 3",
            "<b>【通過】抽 12 筆，角色都正確</b>")),
    "B4": ("done", 2, 0, b("步驟 4｜S2 pilot 10 家（Sonnet）",
            "• EDGAR 全文搜尋 10-K、20-F（2025-06 起）",
            "• 取名稱前後各約 300 字",
            "• 判斷對方是客戶、供應商、競爭者、訴訟或同名異物",
            "• 只有供需寫入 disclosures；User-Agent 不放 email",
            "<b>【完成】曾因 SEC 要聯絡 email 暫停，使用者同意後恢復（email 只存本機）；166 份文件、99 列入揭露；新增池內 → 外國客戶的下游邊 69 條</b>")),
    "R4": ("rev", 2, 1, b("R4｜Opus 審",
            "• 抽 20 個片段複核",
            "• 方向正確率 ≥90%",
            "• 競爭者、訴訟、同名異物不得入邊",
            "通過 → 步驟 5；不通過 → 退回步驟 4",
            "<b>【通過】抽 20 筆，方向 20/20 正確</b>")),
    "B5": ("later", 2, 2, b("步驟 5｜S2 全量（Sonnet）",
            "• 其餘池內公司，做法同步驟 4",
            "• 英文名與別名表存 ref/；片段與分類存 raw/edgar/",
            "• 被 SEC 擋（403）就停下回報，不自找替代",
            "• 統計各公司命中數、入邊數",
            "<b>【待同意】試跑 10 家約 40 萬 token</b>")),
    "R5": ("rev", 2, 3, b("R5｜Opus 審",
            "• 抽 15 個片段複核",
            "• 統計合理",
            "通過 → 步驟 6；不通過 → 退回步驟 5")),
    "B6": ("done", 3, 0, b("步驟 6｜建邊與稀疏度（Sonnet）",
            "• 腳本由 disclosures 產生 edges.csv（relation、evidence_level）",
            "• 稀疏度報告：幾家有 1 跳鄰居、幾家有池內 1 跳或 2 跳鄰居",
            "• 各來源、證據強度分布；節點數 T0、T1、T2",
            "<b>【完成】實際在 R3 後先做（只用 S1）：274 條邊、312 節點；47/104 家有邊、38 家有池內鄰居</b>")),
    "R6": ("rev", 3, 1, b("R6｜Opus 審",
            "• 用另一段程式重算主要數字",
            "• 一致才通過",
            "通過 → U1；不通過 → 退回步驟 6",
            "<b>【通過】獨立重算全部一致</b>")),
    "U1": ("user", 3, 2, b("U1｜使用者決定（一定停下來）",
            "① 歷史年報回補到哪一年（D12）",
            "② 要不要做 S3 持股邊",
            "③ 要不要手動下載 Apple 清單",
            "④ 節點值（月營收驚喜、殘差報酬）由誰準備",
            "⑤ SEC User-Agent 放聯絡 email（已決：用使用者 email，只存本機）")),
}
for cid, (k, r, c, v) in boxes.items():
    cells.append((cid, STY[k], v, X[c], ROW[r], W[c], H[r]))

cells.append(("SIDE", STY["note"], b("本輪不建邊的來源",
    "• S3 轉投資、關係人交易（持股邊，證據 A）：等 U1 決定",
    "• S4 §18 的 10% 表：全是代號，不建邊；2330 已抽的 18 列保留",
    "• S5 櫃買產業價值鏈：只補節點 layer；同鏈不算邊（沒有歷史、會混入主題共同波動）",
    "• S6 Apple 供應商清單：腳本被擋（403），要手動下載"), X[3], ROW[0], W[3] + 40 + W[4], H[0]))
cells.append(("P7", STY["later"], b("步驟 7 以後｜權重估計（本輪不做）",
    "• 分組：證據強度 × 關係 × 客戶相對大小（最多約 6 組）",
    "• 交接文件 §3.3：P3 反應函數、P4 群組斜率、P5 收縮",
    "• §3.4 比較：無圖、等權、估計權重、權重打亂、邊打亂",
    "• 贏不過等權就用等權；邊打亂後效果不變 → 圖特徵整個丟掉"), X[3], ROW[3], W[3] + 40 + W[4], H[3]))

# legend
LX, LY = X[4], ROW[1]
cells.append(("LG", STY["lane"], "圖例", LX, LY, 200, 22))
leg = [("done", "已完成"), ("son", "Sonnet 執行"), ("rev", "Opus 審核點（R）"), ("user", "使用者決定（U）"), ("later", "本輪不做")]
for i, (k, t) in enumerate(leg):
    st = STY[k].replace("verticalAlign=top", "verticalAlign=middle").replace("align=left", "align=center")
    cells.append((f"lg{i}", st, t, LX, LY + 30 + i * 40, 200, 30))

edges = [("B0", "B1", None, []), ("B1", "R1", None, []),
         ("R1", "B2", "依序", [(X[2] + W[2] / 2, ROW[1] - 14), (X[0] + W[0] / 2, ROW[1] - 14)]),
         ("B2", "R2", None, []), ("R2", "B3", None, []), ("B3", "R3", None, []),
         ("R3", "B4", "S1 完成後做 S2", [(X[3] + W[3] / 2, ROW[2] - 14), (X[0] + W[0] / 2, ROW[2] - 14)]),
         ("B4", "R4", None, []), ("R4", "B5", None, []), ("B5", "R5", None, []),
         ("R5", "B6", None, [(X[3] + W[3] / 2, ROW[3] - 14), (X[0] + W[0] / 2, ROW[3] - 14)]),
         ("B6", "R6", None, []), ("R6", "U1", None, []), ("U1", "P7", None, [])]

out = ['<mxfile host="app.diagrams.net" agent="claude-code" version="24.0.0">',
       '  <diagram id="建邊流程與審核點" name="建邊流程與審核點">',
       '    <mxGraphModel dx="1400" dy="900" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" '
       'page="1" pageScale="1" pageWidth="1820" pageHeight="1170" math="0" shadow="0">',
       '      <root>', '        <mxCell id="0"/>', '        <mxCell id="1" parent="0"/>']
for cid, st, v, x, y, w, h in cells:
    out.append(f'        <mxCell id="{cid}" value="{escape(v, {chr(34): "&quot;"})}" style="{st}" vertex="1" parent="1">'
               f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
for i, (s, t, lab, pts) in enumerate(edges):
    st = EDGE
    if t == "P7":
        st += "dashed=1;dashPattern=6 4;"
    if pts:
        st += "exitX=0.5;exitY=1;exitDx=0;exitDy=0;entryX=0.5;entryY=0;entryDx=0;entryDy=0;"
    else:
        st += "exitX=1;exitY=0.5;exitDx=0;exitDy=0;entryX=0;entryY=0.5;entryDx=0;entryDy=0;"
    pts_xml = "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in pts)
    geo = (f'<mxGeometry relative="1" as="geometry"><Array as="points">{pts_xml}</Array></mxGeometry>' if pts
           else '<mxGeometry relative="1" as="geometry"/>')
    val = escape(lab or "", {chr(34): "&quot;"})
    out.append(f'        <mxCell id="e{i}" value="{val}" style="{st}" edge="1" parent="1" source="{s}" target="{t}">{geo}</mxCell>')
out += ['      </root>', '    </mxGraphModel>', '  </diagram>', '</mxfile>']
open(OUT, "w", encoding="utf-8").write("\n".join(out) + "\n")
print("cells", len(cells), "edges", len(edges))
