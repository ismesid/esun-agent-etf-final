"""產生錄影用講稿 SCRIPT.md：英文講稿取自 notes.json（build_deck.js 產生），中文與頁名取自 SLIDES.md。
改講稿後：node build_deck.js → 同步 SLIDES.md → python make_script.py
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
notes = json.load(open(HERE / "notes.json", encoding="utf-8"))
slides = (HERE.parent / "SLIDES.md").read_text(encoding="utf-8")

zh, title = {}, {}
for part in re.split(r"(?m)^(?=## \d+\. )", slides):
    m = re.match(r"## (\d+)\. (.*)", part)
    if not m:
        continue
    k = int(m.group(1))
    title[k] = m.group(2).strip()
    z = re.search(r"(?m)^\*\*講稿\*\*[^：]*：(.*)$", part)
    zh[k] = z.group(1).strip() if z else ""

# 故事段落（第幾頁開始）與每頁口頭一定要講到的數字
ACTS = {1: "開場", 3: "背景：我們做了什麼", 6: "轉折：拋出兩個問題", 7: "問題一：為什麼落後前段？",
        12: "問題二：AI 有沒有幫上忙？", 20: "收束：回答兩個問題", 22: "結尾"}
KEY = {
    3: "271 → 4 個因子；10/27 上線",
    5: "17 次送件；41/44 筆委託在前兩天；11/17 第 201 / 388 名",
    6: "E0 −12%；我們多輸 0.5 點；388 隊全部賠錢",
    8: "5 個大跌日；前 50 名跌大盤的約 40%，我們 90%",
    9: "前 50 名每天約 30% 換人",
    10: "幾檔電子股 ≈ −2 點；台積電無關",
    11: "前 22 名只持有 10 檔；等權 −10.3% vs 我們 −12.5%",
    13: "40 張卡；改了 0 筆委託",
    16: "說漲 − 說跌 = +0.15%/天，在隨機範圍內（90% 區間 −0.40～+0.68）",
    17: "完美擇時天花板 ≈ 5 點",
    18: "AI 2/9 vs 永遠猜跌 5/9（同 9 天）；現金 +0.4 點，其中 11/16 一天 +0.64",
    19: "回測 +3.6% vs 規則 +6.0%（輸在換手）；比賽期只有 9 天",
}

OPT = "(Optional, skip if short on time.)"
words = lambda t: len(t.split())
must = sum(words(n) for n in notes if not n.startswith("("))
sec = round(must / 145 * 60)
opt = sum(words(n.replace(OPT, "")) for n in notes if n.startswith(OPT))

out = ["# 錄影講稿（Progress 2）", "",
       f"> 由 `deck/make_script.py` 從 `deck/notes.json` 與 `SLIDES.md` 產生，不要手改；改講稿請改 `deck/build_deck.js`。",
       f"> **必唸 {must} 字**（每分鐘 145 字約 {sec // 60} 分 {sec % 60} 秒，加換頁約 {(sec + 20) // 60} 分 {(sec + 20) % 60} 秒）；"
       f"**可選 {opt} 字**（標 ⏭ 的頁，時間不夠就不唸，畫面停 2～3 秒）。錄完實測不超過 4 分鐘。",
       "> 故事線：第 6 頁拋出兩個問題 → 第 7～11 頁回答「為什麼落後前段」→ 第 12～19 頁回答「AI 有沒有幫上忙」→ 第 20 頁回頭收束。",
       "> 每頁「關鍵數字」口頭一定要講到；標「推測」的內容口頭也要說是推測。", ""]
for i, n in enumerate(notes, 1):
    if i in ACTS:
        out += [f"## {ACTS[i]}", ""]
    optional = n.startswith(OPT)
    en = n.replace(OPT, "").strip()
    head = f"### {i}. {title.get(i, '')}" + ("　⏭ 可選" if optional else "")
    out += [head, ""]
    if n.startswith("(") and not optional:
        out += ["（不唸，畫面停 2～3 秒）", ""]
        continue
    out += [f"> {en}", "", f"中文：{zh.get(i, '')}", ""]
    if i in KEY:
        out += [f"**關鍵數字**：{KEY[i]}", ""]
    out += [f"<sub>{words(en)} 字</sub>", ""]

(HERE.parent / "SCRIPT.md").write_text("\n".join(out), encoding="utf-8")
print("SCRIPT.md", must, "must,", opt, "optional")
