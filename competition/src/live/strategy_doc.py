"""
ETF 投資策略說明文件 (初賽前 10/21–10/26 繳交; 官方格式三欄: 名稱 ≤20 字、主題 ≤50 字、理念 100–300 字)。
由 Agent (Claude) 依凍結策略規格產生 → 填入官方 Word 範本 → (若有 Microsoft Word) 另存 PDF。
輸出 runs/strategy_doc/<時間>/ : ETF_策略說明文件.docx (.pdf), content.json (三欄 + 模型 + token + 規格雜湊); runs/strategy_doc/latest.json
每日 D-Plan 的 Claude 敘述會讀 latest.json, 讓文字與宣告的主題/理念一致。
"""
from __future__ import annotations
import datetime as dt, hashlib, json, os, shutil
from . import llm as LLM, factors as FX

RV = LLM.RV
TEMPLATE = os.path.join(RV, "evidence", "official_1018", "ETF_strategy_doc_template_v1.docx")
OUT = os.path.join(RV, "runs", "strategy_doc")
TZ = dt.timezone(dt.timedelta(hours=8))


def spec():
    from .daily import CFG, AS_BUFFER, code_version
    from ..events import config as EC
    w = FX.frozen_weights(); ec = EC.load(); R, A, B = ec["restrictions"], ec["layer_A"], ec["layer_B"]
    return {
        "名稱 (已定, 原樣使用; 官方要求開頭為「主動」)": "主動台股四因子智選ETF",
        "理念欄必須涵蓋 (字數不夠時刪其他細節, 不刪這幾項)": [
            f"現金補足規則 (前日現金高於淨值 {CFG.cash_topup * 100:.0f}% 時補足低配)",
            f"AI 事件層的兩種限制 (暫緩買進、減碼/出場), 核准後延續 {R['days']} 個交易日不買回",
            f"減碼單次至多 {B['reduce_max_fraction']:.0%}, 出場不受此限 (寫法不可讓人誤以為出場也只賣一部分)",
            "暫緩或出場留下的空位由規則依排名遞補 (不是 AI 換股)",
            "第四個因子照寫「60日上漲減下跌天數比」(與每日 D-Plan 同名, 不可簡寫)",
            "AI 不決定權重與股數", "交易內容全部由程式依規則產生, 人員只負責執行程式與上傳 (不要宣稱完全沒有人參與)",
            "一句投資目標 (官方欄位說明要求): 以可解釋的因子傾斜, 追求優於市值加權基準的報酬; 不得承諾報酬"],
        "股票池": "主辦方官方 150 檔 (2026/7 底上市前 100 + 上櫃前 50) 中, 上市滿 120 交易日且當日未停牌者",
        "選股因子 (四因子, 方向皆為愈高愈好)": {
            "DY 現金殖利率": "高股利、價值面", "F_HOLD 外資持股比率": "資訊較佳的投資人持有程度",
            "REV_YOY_Z 月營收驚喜": "本月營收年增率相對自身過去 12 個月的標準化驚喜", "CNTD60 60 日上漲減下跌天數比": "價格趨勢延續"},
        "因子權重 (凍結, 依歷史 5 日資訊係數)": {k: round(v, 4) for k, v in w.items()},
        "組合建構": f"以受限市值加權為基準 (台積電 ≤25%、其他 ≤10%), 依綜合分數做 exp(λ·z) 傾斜 (λ={CFG.lam}), 持有 {CFG.n} 檔, "
                    f"已持有者排名在前 {CFG.n + CFG.buffer_extra} 名內續抱; 權重偏離 >{CFG.rebal_threshold * 100:.0f} 個百分點才交易; 目標現金約 {CFG.cash_target * 100:.0f}%; "
                    f"現金補足: 前日現金高於淨值 {CFG.cash_topup * 100:.0f}% 時, 把低於目標權重的持股補足",
        "AI 事件層 (2026-10-27 起參與決策; 只能限制, 不能換股)": [
            "AI 代理人每晚檢視公開資訊觀測站、證交所、櫃買中心的重大訊息與處置/注意清單及財經新聞, 交易日早上複核; 每個主張都要附逐字引文, 由程式核對出處、時點與權限",
            f"暫緩買進: 對 F4 當日要新買或加碼、或排名前 {ec['candidate_top_k']} 名的股票, 有可查證的實質負面事件時暫緩, 每日至多 {A['max_codes_per_trade_date']} 檔",
            f"減碼/出場: 只限現有持股, 且須公司或主管機關一手公告確認的嚴重事件; 單次減碼至多 {B['reduce_max_fraction']:.0%}, 每日事件賣出不超過淨值 {B['daily_event_sell_cap_nav']:.0%}",
            f"持久限制: 核准後由程式延續 {R['days']} 個交易日 (同時至多 {R['max_active']} 檔), 期間不買回、不加碼; 只有新的一手公告可提前解除",
            "AI 不決定任何權重、股數、比例或風控參數, 全部由規則引擎依官方公式計算; AI 研究失敗時沿用既有限制、其餘照 F4 規則",
            "加上限制後的方案若未通過合規檢查, 程式自動改用純四因子方案 (不由人選擇)"],
        "風險控管": ["事前現金預算以次日漲停價估買進成本, 並容忍一筆賣單無成交", f"持股 {CFG.n} 檔 (規則下限 20 檔前保留緩衝)",
                    "個股內部上限: 台積電 23.5%、其他 9%; 超過 24.5%/9.8% 觸發減碼", f"主動投資比率 (Active Share) 內部緩衝 {AS_BUFFER:.0%} (官方門檻 15%)",
                    "資料缺漏時不全現金、不換股, 只做合規修正"],
        "決策流程": "每日交易日前一晚以交易所、櫃買中心、公開資訊觀測站公開資料自動計算並由 AI 事件層審查, 交易日早上複核, 依官方公式產生委託; 交易內容全部由程式依規則產生, 人員只負責執行程式與上傳",
        "研究驗證摘要 (不得當作報酬承諾)": "2020–2024 歷史回放中, 每 24 個交易日從現金起始的賽季, 平均勝過同規則的市值加權可交易基準; 因子集合為事後選定, 歷史結果不保證未來",
        "code_version": code_version(),
    }


def fill_docx(content, path):
    import docx
    shutil.copy(TEMPLATE, path)
    d = docx.Document(path)
    t = d.tables[0]
    for row, key in zip(t.rows, ("name", "theme", "philosophy")):
        row.cells[1].text = content[key]
    d.save(path)


def to_pdf(docx_path):
    """用 Microsoft Word 另存 PDF (Windows, 需安裝 Word 與 pywin32); 不可用 → None"""
    try:
        import win32com.client  # type: ignore
        word = win32com.client.Dispatch("Word.Application"); word.Visible = False
        doc = word.Documents.Open(os.path.abspath(docx_path)); pdf = os.path.abspath(docx_path[:-5] + ".pdf")
        doc.SaveAs(pdf, FileFormat=17); doc.Close(); word.Quit()
        return pdf
    except Exception:  # noqa: BLE001
        return None


def generate():
    s = spec(); sh = hashlib.sha256(json.dumps(s, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    content, meta = LLM.strategy_document(s)
    ts = dt.datetime.now(TZ).strftime("%Y%m%d_%H%M%S"); d = os.path.join(OUT, ts); os.makedirs(d, exist_ok=True)
    dx = os.path.join(d, "ETF_策略說明文件.docx"); fill_docx(content, dx); pdf = to_pdf(dx)
    rec = dict(content, generated_at=dt.datetime.now(TZ).isoformat(timespec="seconds"), spec_sha256=sh, spec=s, llm=meta,
               docx=os.path.relpath(dx, RV), pdf=os.path.relpath(pdf, RV) if pdf else None)
    json.dump(rec, open(os.path.join(d, "content.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(rec, open(os.path.join(OUT, "latest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {k: rec[k] for k in ("name", "theme", "philosophy", "docx", "pdf")} | {"lengths": meta.get("lengths"), "model": meta.get("model")}
