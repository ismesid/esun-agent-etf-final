"""AI CUP 2026｜Step 2：清理新聞與篩選事件候選

執行：python clean_news.py
進階：python clean_news.py --input data/raw/news.csv --out-dir data/processed

本程式僅做規則式『事件候選』分類，不做情緒或投資決策。
"""

import argparse
import re
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pandas as pd


# 只判斷是否「可能提到」該事件，不等於事件真實發生。
EVENT_PATTERNS = [
    ("revenue", r"營收|年增|月增|季增|業績|營業收入"),
    ("earnings", r"財報|每股盈餘|EPS|毛利率|營益率|淨利|獲利|盈餘|虧損|財測"),
    ("orders", r"訂單|接單|簽約|合約|標案|大單"),
    ("capacity", r"擴產|產能|建廠|新廠|資本支出|設備投資|增產"),
    ("corporate_action", r"配息|股利|股息|除權|除息|庫藏股|減資|增資|併購|收購"),
    ("policy_risk", r"關稅|出口管制|禁令|裁罰|訴訟|遭調查|制裁"),
]
PRICE_PATTERN = re.compile(
    r"股價|漲停|跌停|收盤|開盤|盤中|大盤|台股|台積電跌|台積電漲|"
    r"跳水|站上|跌破|買超|賣超|行情|走勢|點數|指數|外資|法人"
)


def normalize_text(value):
    if pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    # 移除常見不顯示控制符，保留中文、英文和正常標點。
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_url(value):
    url = normalize_text(value)
    if not url:
        return ""
    try:
        parts = urlsplit(url)
        # 移除常見追蹤參數，不移除文章必要的查詢參數。
        params = [
            (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not (k.lower().startswith("utm_") or k.lower() in {"fbclid", "gclid"})
        ]
        path = parts.path.rstrip("/") or "/"
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path,
                           urlencode(params), ""))
    except ValueError:
        return url


def classify_event(row):
    # 優先看標題，描述文字只當輔助；分類是候選，不保證新聞具價值。
    content = f"{row['title']} {row['description']}"
    for label, pattern in EVENT_PATTERNS:
        if re.search(pattern, content, flags=re.IGNORECASE):
            return label
    if PRICE_PATTERN.search(content):
        return "market_price"
    return "other"


def main():
    parser = argparse.ArgumentParser(description="清理新聞 CSV 並篩選事件候選")
    parser.add_argument("--input", default="data/raw/news.csv")
    parser.add_argument("--out-dir", default="data/processed")
    args = parser.parse_args()

    source = Path(args.input)
    if not source.is_file():
        raise SystemExit(f"找不到輸入檔：{source}。請確認目前在 esun_text_mining 專案資料夾。")

    df = pd.read_csv(source, dtype={"stock_id": "string"}, encoding="utf-8-sig")
    required = {"stock_id", "title", "url", "published_at_source"}
    missing = required - set(df.columns)
    if missing:
        raise SystemExit(f"CSV 缺少必要欄位：{', '.join(sorted(missing))}")
    for col in ("description", "source", "retrieved_at_taipei"):
        if col not in df.columns:
            df[col] = ""

    before = len(df)
    for col in ("stock_id", "title", "description", "source", "url", "published_at_source"):
        df[col] = df[col].map(normalize_text)
    # 不保留空白標題或空白股票代號的資料。
    df = df[(df["title"] != "") & (df["stock_id"] != "")].copy()
    after_required = len(df)

    df["normalized_url"] = df["url"].map(normalize_url)
    df["title_key"] = df["title"].str.casefold().str.replace(r"[\s\W_]+", "", regex=True)
    df["source_date"] = df["published_at_source"].str[:10]

    # 重複 URL 要依股票區分：一則新聞可能同時和兩檔股票有關。
    with_url = df["normalized_url"] != ""
    duplicated_url = with_url & df.duplicated(["stock_id", "normalized_url"], keep="first")
    df = df.loc[~duplicated_url].copy()
    after_url = len(df)
    # 同檔股票、同一天、同標題視為重複（跨股票新聞仍保留）。
    df = df.drop_duplicates(subset=["stock_id", "source_date", "title_key"], keep="first").copy()
    after_title = len(df)

    df["event_type"] = df.apply(classify_event, axis=1)
    df["is_event_candidate"] = ~df["event_type"].isin(["market_price", "other"])
    # 注意：原始時間不一定含時區。未驗證前不可當作可交易訊號時間。
    df["time_zone_verified"] = False

    df = df.sort_values(["stock_id", "published_at_source", "title"], kind="stable")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_path = out_dir / "clean_news.csv"
    event_path = out_dir / "event_candidates.csv"
    # 不必把只供清理用的鍵值欄位交給其他組員。
    public_df = df.drop(columns=["normalized_url", "title_key", "source_date"])
    public_df.to_csv(clean_path, index=False, encoding="utf-8-sig")
    public_df.loc[public_df["is_event_candidate"]].to_csv(event_path, index=False, encoding="utf-8-sig")

    print("\n=== Step 2 新聞清理報告 ===")
    print(f"原始筆數：{before}")
    print(f"移除空白標題/代號：{before - after_required}")
    print(f"移除同股票重複網址：{after_required - after_url}")
    print(f"移除同股票同日重複標題：{after_url - after_title}")
    print(f"清理後筆數：{len(public_df)}")
    print(f"重大事件候選筆數：{int(public_df['is_event_candidate'].sum())}")
    print("\n事件類型統計：")
    print(public_df["event_type"].value_counts().to_string())
    print(f"\n已儲存：{clean_path}")
    print(f"已儲存：{event_path}")
    print("提醒：關鍵字分類僅供人工檢查與後續 AI 處理，尚非利多/利空判定。")


if __name__ == "__main__":
    main()
