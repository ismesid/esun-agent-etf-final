"""產生四人分工甘特圖（draw.io）。用法：python gantt.py <輸出資料夾>"""
import math
import sys
from pathlib import Path
from xml.sax.saxutils import escape

FONT = "Microsoft JhengHei"
DAYS = ["10/12", "10/13", "10/14", "10/15", "10/16", "10/17", "10/18", "10/19",
        "10/20", "10/21", "10/22", "10/23", "10/24", "10/25", "10/26", "10/27"]
WEEK = ["一", "二", "三", "四", "五", "六", "日", "一", "二", "三", "四", "五", "六", "日", "一", "二"]
WEEKEND = {5, 6, 12, 13}
HOLIDAY = {14}

COL = {
    "A": ("#DAE8FC", "#6C8EBF"),
    "B": ("#E1D5E7", "#9673A6"),
    "C": ("#D5E8D4", "#82B366"),
    "D": ("#FFE6CC", "#D79B00"),
    "T": ("#FFF2CC", "#D6B656"),   # 全隊
    "AI": ("#ECEFF1", "#78909C"),
    "X": ("#FFFFFF", "#455A64"),   # 混合來源
    "R": ("#FCE4EC", "#C2185B"),   # 要記得（PDF 沒寫）
}
DASH = lambda ck: "dashed=1;dashPattern=6 3;" if ck == "R" else ""

EVENTS = {2: "美國 CPI", 3: "台積電法說", 7: "報名截止<br>（狀態待確認）",
          9: "說明書<br>繳交窗開", 14: "休市<br>說明書截止", 15: "初賽首日"}
KEYLINES = [  # (day, label, color, width, dashed)
    (12, "★ 10/24 系統定版", "#D32F2F", 2.5, False),
    (15, "首日 08:55", "#2E7D32", 2, False),
]


def tw(s, fs):
    """估文字寬度（px）：中文約 1 個字高，ASCII 約 0.55。"""
    w = 0.0
    for ch in s:
        w += fs if ord(ch) > 0x2E7F else fs * 0.56
    return w


class Doc:
    def __init__(self):
        self.cells = []
        self.n = 2
        self.warn = []

    def _id(self):
        self.n += 1
        return f"c{self.n}"

    def box(self, x, y, w, h, value, style):
        self.cells.append(
            f'<mxCell id="{self._id()}" value="{escape(value, {chr(34): "&quot;"})}" style="{style}" '
            f'vertex="1" parent="1"><mxGeometry x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" as="geometry"/></mxCell>')

    def line(self, x1, y1, x2, y2, color, width=1, dashed=False):
        st = f"endArrow=none;html=1;strokeColor={color};strokeWidth={width};" + ("dashed=1;" if dashed else "")
        self.cells.append(
            f'<mxCell id="{self._id()}" style="{st}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
            f'<mxPoint x="{x1:.1f}" y="{y1:.1f}" as="sourcePoint"/><mxPoint x="{x2:.1f}" y="{y2:.1f}" as="targetPoint"/>'
            f'</mxGeometry></mxCell>')

    def xml(self, name, w, h):
        body = "".join(self.cells)
        return (f'<mxfile host="gantt.py"><diagram name="{escape(name)}" id="g1"><mxGraphModel dx="{w}" dy="{h}" grid="0" '
                f'gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
                f'pageWidth="{w}" pageHeight="{h}" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
                f'{body}</root></mxGraphModel></diagram></mxfile>')


def txt(fs, color="#1F2933", bold=False, align="left", valign="middle", extra=""):
    return (f"text;html=1;whiteSpace=wrap;align={align};verticalAlign={valign};fontFamily={FONT};"
            f"fontSize={fs};fontColor={color};{'fontStyle=1;' if bold else ''}spacing=2;{extra}")


def place_milestones(ms, x_of, xmin, xmax, fs=10.5):
    """ms: [(day, label, colorkey, side|None)] → [(row, day, label, colorkey, side, w)]"""
    rows = []  # 每列已佔用區間
    out = []
    for day, label, ck, side in sorted(ms, key=lambda m: m[0]):
        cx = x_of(day)
        w = tw(label.replace("<br>", ""), fs) * 1.12 + 14  # 粗體比估計寬
        cand = []
        for s in ([side] if side else ["R", "L"]):
            lo, hi = (cx - 9, cx + 12 + w) if s == "R" else (cx - 12 - w, cx + 9)
            if lo >= xmin and hi <= xmax:
                cand.append((s, lo, hi))
        if not cand:
            raise SystemExit(f"里程碑放不下：{label}")
        placed = False
        for r, occ in enumerate(rows):
            for s, lo, hi in cand:
                if all(hi + 6 <= a or lo - 6 >= b for a, b in occ):
                    occ.append((lo, hi)); out.append((r, day, label, ck, s, w)); placed = True
                    break
            if placed:
                break
        if not placed:
            s, lo, hi = cand[0]
            rows.append([(lo, hi)]); out.append((len(rows) - 1, day, label, ck, s, w))
    return out, len(rows)


def bar_fits(doc, w, h, name, detail, fs_n, fs_d, where):
    lines = math.ceil(tw(name, fs_n) / max(w - 10, 1)) if name else 0
    hgt = lines * fs_n * 1.3
    if detail:
        hgt += math.ceil(tw(detail, fs_d) / max(w - 10, 1)) * fs_d * 1.3
    if hgt > h - 4:
        doc.warn.append(f"[{where}] 文字可能塞不下：{name}｜{detail}（需 {hgt:.0f}px，有 {h - 4}px）")


def build(spec, outdir):
    doc = Doc()
    M, LW, DW = 30, spec["lw"], spec["dw"]
    X1 = M + LW
    XEND = X1 + DW * len(DAYS)
    W = XEND + M
    x_of = lambda d: X1 + d * DW + DW / 2

    # 標題
    doc.box(M, 16, W - 2 * M, 30, spec["title"], txt(20, bold=True))
    doc.box(M, 46, W - 2 * M, 20, spec["sub"], txt(11, "#607D8B"))
    doc.box(M, 66, W - 2 * M, 22, spec["one"], txt(11.5, spec.get("one_color", "#1F2933"), bold=True))

    y = 98
    HDR, EVH, KLH = 40, 40, 26
    head_top = y
    # 表頭左欄
    doc.box(M, y, LW, HDR + EVH + KLH, spec["left_head"],
            "rounded=0;whiteSpace=wrap;html=1;fillColor=#FAFAFA;strokeColor=#B0BEC5;" + f"fontFamily={FONT};fontSize=11;fontColor=#455A64;align=center;")

    # 預先算各區塊高度
    sections = spec["sections"]
    layout = []
    cy = y + HDR + EVH + KLH + 26  # 26 = 前測列
    for sec in sections:
        rows_h = [r.get("h", spec["rh"]) for r in sec.get("rows", [])]
        placed, nms = place_milestones(sec.get("ms", []), x_of, X1 + 2, XEND - 2) if sec.get("ms") else ([], 0)
        msh = 30
        total = sum(rows_h) + nms * msh
        if not rows_h and total < 56:  # 只有里程碑的區塊，左欄兩行字要放得下
            msh = 56 / nms
            total = 56
        layout.append((sec, cy, rows_h, placed, nms, msh, total))
        cy += total + 8
    lanes_bottom = cy - 8

    # 背景：週末、休市
    for d in range(len(DAYS)):
        if d in WEEKEND or d in HOLIDAY:
            fill = "#FDECEA" if d in HOLIDAY else "#F3F4F6"
            doc.box(X1 + d * DW, head_top, DW, lanes_bottom - head_top, "",
                    f"rounded=0;whiteSpace=wrap;html=1;fillColor={fill};strokeColor=none;")
    # 日期表頭
    for d, (ds, wk) in enumerate(zip(DAYS, WEEK)):
        fill = "#FDECEA" if d in HOLIDAY else ("#ECEFF1" if d in WEEKEND else "#FFFFFF")
        doc.box(X1 + d * DW, y, DW, HDR, f"<b>{ds}</b><br><span style=\"font-size:10px;color:#607D8B\">週{wk}</span>",
                f"rounded=0;whiteSpace=wrap;html=1;fillColor={fill};strokeColor=#B0BEC5;fontFamily={FONT};fontSize=12;align=center;")
    # 事件列
    for d in range(len(DAYS)):
        doc.box(X1 + d * DW, y + HDR, DW, EVH, EVENTS.get(d, ""),
                f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor=#CFD8DC;fontFamily={FONT};fontSize=10;fontColor=#AD1457;align=center;")
    pt_y = y + HDR + EVH + KLH
    # 日期格線
    for d in range(len(DAYS) + 1):
        doc.line(X1 + d * DW, head_top + HDR + EVH, X1 + d * DW, lanes_bottom, "#E0E0E0", 1)
    # 關卡線（標籤在 KLH 列）
    for d, lab, color, wd, dashed in KEYLINES:
        cx = x_of(d)
        doc.line(cx, y + HDR + EVH + KLH - 2, cx, lanes_bottom, color, wd, dashed)
        lw = tw(lab, 10.5) + 12
        doc.box(cx - lw / 2, y + HDR + EVH + 2, lw, KLH - 6, lab,
                f"rounded=1;arcSize=30;whiteSpace=wrap;html=1;fillColor=#FFFFFF;strokeColor={color};fontFamily={FONT};"
                f"fontSize=10.5;fontColor={color};fontStyle=1;align=center;")
    # 前測帶（畫在線之後，蓋住線）
    doc.box(M, pt_y, LW, 22, "前測期間（要記得）", txt(10.5, "#C2185B", align="center"))
    doc.box(X1, pt_y + 3, DW * 12, 16, "前測 10/12–10/23：LLM 與新聞特徵唯一能驗證的時段（歷史回測有前視偏誤）",
            f"rounded=1;arcSize=40;whiteSpace=wrap;html=1;fillColor=#FCE4EC;strokeColor=#C2185B;dashed=1;fontFamily={FONT};fontSize=10;fontColor=#37474F;")

    # 區塊
    for sec, sy, rows_h, placed, nms, msh, total in layout:
        fill, stroke = COL[sec["c"]]
        doc.line(M, sy - 4, XEND, sy - 4, "#B0BEC5", 1)
        if sec.get("label"):
            doc.box(M, sy, LW - 6, total, sec["label"],
                    f"rounded=1;arcSize=6;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};fontFamily={FONT};"
                    f"fontSize=12;fontColor=#1F2933;align=center;verticalAlign=middle;{DASH(sec['c'])}")
        ry = sy
        for row, rh in zip(sec.get("rows", []), rows_h):
            if row.get("label"):
                doc.box(M, ry + 2, LW - 6, rh - 4, row["label"],
                        f"rounded=1;arcSize=8;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};fontFamily={FONT};"
                        f"fontSize=11;fontColor=#1F2933;align=left;verticalAlign=middle;spacingLeft=6;spacingRight=4;")
            spans = sorted((b[0], b[1]) for b in row["bars"])
            for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
                if s2 <= e1:
                    raise SystemExit(f"[{spec['file']}] 同一列橫條重疊：{row['bars']}")
            for b in row["bars"]:
                s, e, name, detail = b[0], b[1], b[2], (b[3] if len(b) > 3 else "")
                ck = b[4] if len(b) > 4 else sec["c"]
                bf, bs = COL[ck]
                bx, bw = X1 + s * DW + 3, (e - s + 1) * DW - 6
                bh = rh - 10
                fs_n, fs_d = spec["bar_fs"]
                bar_fits(doc, bw, bh, name, detail, fs_n, fs_d, spec["file"])
                val = f"<b>{escape(name)}</b>" + (f"<br><span style=\"font-size:{fs_d}px;color:#455A64\">{escape(detail)}</span>" if detail else "")
                doc.box(bx, ry + 5, bw, bh, val,
                        f"rounded=1;arcSize=14;whiteSpace=wrap;html=1;fillColor={bf};strokeColor={bs};strokeWidth=1.3;{DASH(ck)}"
                        f"fontFamily={FONT};fontSize={fs_n};fontColor=#1F2933;align=center;verticalAlign=middle;spacing=3;")
            ry += rh
        if nms:
            if sec.get("ms_label"):
                doc.box(M, ry, LW - 6, nms * msh, sec["ms_label"], txt(10.5, "#455A64", align="right", extra="spacingRight=8;"))
            for r, day, label, ck, side, w in placed:
                mf, ms_ = COL[ck]
                cx, cyy = x_of(day), ry + r * msh + msh / 2
                doc.box(cx - 9, cyy - 9, 18, 18, "", f"rhombus;whiteSpace=wrap;html=1;fillColor={ms_};strokeColor={ms_};")
                lx = cx + 12 if side == "R" else cx - 12 - w
                doc.box(lx, cyy - 11, w, 22, label, txt(10.5, "#1F2933", bold=True, align="left" if side == "R" else "right",
                                                         extra="labelBackgroundColor=#FFFFFF;whiteSpace=nowrap;"))

    # 圖例與附註
    yb = lanes_bottom + 14
    legend = [("因子篩選", "A"), ("模型擬合", "B"), ("圖探勘", "C"), ("文字探勘", "D"), ("全隊決定", "T"), ("AI 做的", "AI"),
              ("要記得（PDF 沒寫）", "R")]
    lx = M
    for lab, ck in legend:
        f, s = COL[ck]
        doc.box(lx, yb, 26, 16, "", f"rounded=1;whiteSpace=wrap;html=1;fillColor={f};strokeColor={s};{DASH(ck)}")
        doc.box(lx + 30, yb - 2, tw(lab, 11) + 10, 20, lab, txt(11))
        lx += 30 + tw(lab, 11) + 26
    doc.box(lx, yb, 16, 16, "", "rhombus;whiteSpace=wrap;html=1;fillColor=#455A64;strokeColor=#455A64;")
    doc.box(lx + 20, yb - 2, 260, 20, "交接或里程碑（顏色＝誰交出）", txt(11))
    lx += 290
    doc.box(lx, yb - 2, 420, 20, "灰底＝週末（照排）；紅底＝休市", txt(11, "#455A64"))
    yb += 30
    nb, gap = len(spec["boxes"]), 14
    bw = (W - 2 * M - gap * (nb - 1)) / nb
    heights = []
    for k, (title, items, f, s) in enumerate(spec["boxes"]):
        lines = sum(math.ceil(tw("・" + i, 11.5) / (bw - 30)) for i in items)
        bh = 38 + lines * 16.5
        heights.append(bh)
        html = f"<b style=\"font-size:13px\">{title}</b><br>" + "<br>".join("・" + escape(i) for i in items)
        doc.box(M + k * (bw + gap), yb, bw, bh, html,
                f"rounded=1;arcSize=4;whiteSpace=wrap;html=1;fillColor={f};strokeColor={s};fontFamily={FONT};fontSize=11;"
                f"fontColor=#1F2933;align=left;verticalAlign=top;spacing=10;spacingTop=6;")
    H = yb + max(heights) + 34
    doc.box(M, H - 26, W - 2 * M, 18, spec["src"], txt(10, "#78909C"))

    out = Path(outdir) / f"{spec['file']}.drawio"
    out.write_text(doc.xml(spec["file"], int(W), int(H)), encoding="utf-8")
    for w in doc.warn:
        print("WARN", w)
    print("wrote", out.name, int(W), "x", int(H))


if __name__ == "__main__":
    import specs
    for sp in specs.ALL:
        build(sp, sys.argv[1])
    print("done")
