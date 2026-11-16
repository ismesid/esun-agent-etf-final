"""
事件層跨日記憶 (MEMORY.md): 每次研究前由程式從持久限制與送件紀錄產生, 放進研究提示詞; AI 只讀不寫。
只含程式欄位 (代號、種類、日期、事件 ID、來源編號、發布者、發布時間、額度); 不放文件標題、引文、網址或 AI 的解讀文字
(錯誤會跨日累積, 新聞內容也可能夾帶指令)。同樣的輸入 → 同樣的位元組。
"""
from __future__ import annotations

KIND = {"NO_ADD": "暫緩買進 (不得新增/加碼)", "CAP": "減碼上限 (不得加碼)", "EXIT": "出場 (不得買回)"}


def render(trade_date, active, recent, quota, *, cfg, a_cap):
    """active: 生效中限制 (restrict.fold); recent: 近 5 個交易日 [(交易日, delta)]; quota: 今日額度帳本"""
    L = [f"# 事件層記憶 (程式產生, 唯讀) — 交易日 {trade_date}", "", "## 生效中的持久限制 (程式自動延續到到期日)", ""]
    if active:
        L += ["| 代號 | 種類 | 設定日 | 到期日 | 事件 ID | 一手/新聞來源 (source_id, 發布者, 發布時間) |", "|---|---|---|---|---|---|"]
        for r in sorted(active, key=lambda r: r["ticker"]):
            src = "; ".join(f"{f['source_id']}, {f['publisher']}, {f.get('published_at') or '時間不明'}" for f in r.get("facts", [])[:3]) or "—"
            L.append(f"| {r['ticker']} | {r['kind']} {KIND[r['kind']]} | {r['set_on']} | {r['expires_on']} | {r.get('event_id') or '—'} | {src} |")
    else:
        L.append("(無)")
    L += ["", "## 近 5 個交易日的事件層動作 (已送出的方案)", ""]
    rows = []
    for d, x in sorted(recent)[-5:]:
        acts = [f"新增 {r['kind']} {r['ticker']} (事件 {r.get('event_id') or '—'}{'' if r.get('persist', True) else ', 只當天'})" for r in sorted(x.get("new", []), key=lambda r: r["ticker"])]
        acts += [f"解除 {t}" for t in sorted(x.get("lifted", []))]
        rows.append(f"- {d}: " + ("; ".join(acts) if acts else "無"))
    L += rows or ["(無)"]
    used = sorted(quota.get("A_codes", []))
    L += ["", "## 今日額度", "", f"- 第一層 A 已用 {len(used)}/{a_cap} 檔" + (f" ({', '.join(used)})" if used else ""),
          f"- 同時生效限制 {len(active)}/{cfg['max_active']} 檔; 限制期限 {cfg['days']} 個交易日", "",
          "## 規則", "",
          "- 上表的限制由程式自動延續 (部分出場會在每日額度內繼續賣); 不要對同一事件重複提出 layer_A 或 layer_B。",
          "- 要解除限制: 在 lift 提出該代號, 並附一張 proposed_action=LIFT 的論點卡, 引用窗口內、時間已知的一手文件。",
          "- 只有在「不同事件」時才能升級: NO_ADD 可升級為 REDUCE 或 EXIT_REVIEW, CAP 可升級為 EXIT_REVIEW。", ""]
    return "\n".join(L)
