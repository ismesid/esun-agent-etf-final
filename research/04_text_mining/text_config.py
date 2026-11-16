# -*- coding: utf-8 -*-
"""文字探勘：所有可調參數集中於此（＝預先登記的特徵設定）。

規則：改任何一個數字都算一次新的嘗試，請在 README 的 N_trials 紀錄加一行。
不要看完事件研究結果再回頭挑參數，否則 G[type] 會被過度擬合。
"""

# ---------- 時間對齊 ----------
# 新聞來源時間 (FinMind date 欄位) 的時區。
# 10/16 verify_timestamps.py 抽 40 篇、比對成功 29 篇：FinMind − 原文 中位數 −8.0 小時（27 篇落在 −8）
# → FinMind 存的是 UTC。若誤當台北時間，所有新聞會被當成早 8 小時發布（前視偏誤）。
SOURCE_TZ = "UTC"
# Agent 每天實際執行並讀新聞的時間；必須早於 08:55 繳交截止，留緩衝。
AGENT_RUN_TIME = "08:30"
# 來源時間（換時區前）剛好是 00:00:00 時，常代表「只有日期、沒有時間」，保守視為當天收盤後才可得。
MIDNIGHT_MEANS_DATE_ONLY = True
# 歷史期間的交易日一律由價格檔推得（有成交才算交易日）。
# 下列清單只用於「價格檔還沒有的未來日期」（初賽期間每天早上）。週末自動排除。
# 10/9（國慶補假）、10/26 休市：已於 10/14 確認。
HOLIDAYS = ["2026-10-09", "2026-10-26"]

# ---------- 事件分群（新穎性） ----------
TITLE_SIMILARITY = 0.72      # 同股票同類型、標題相似度 ≥ 此值視為同一事件
CLUSTER_WINDOW_DAYS = 3      # 只在此交易日數內合併；超過視為新事件

# ---------- 分數 e ----------
STATUS_WEIGHT = {"actual": 1.0, "forecast": 0.5, "mixed": 0.6, "uncertain": 0.7}
NUMERIC_CONFLICT_WEIGHT = 0.5   # 原文數字方向與 LLM 情緒相反時打折
YOY_SCALE = 30.0                # 規則分數 e_rule = tanh(YoY% / YOY_SCALE)
EXCLUDED_TYPES = {"market_price", "other"}

# ---------- 事件研究 ----------
TAUS = [1, 3, 5, 10]       # 只當診斷；主要結果只看 TAU_MAIN
TAU_MAIN = 5               # 預先登記：持有 5 個交易日
PLACEBO_DRAWS = 200        # 每次安慰劑抽樣次數
PLACEBO_EXCLUDE_DAYS = 5   # 安慰劑日期需離該股任何真事件 ±5 交易日
MIN_EVENTS_PER_TYPE = 20   # 少於此數的類型 G 直接設 0
SHRINK_TO = "zero"         # 階層收縮中心："zero"（保守）或 "pooled"（全類型平均）
RANDOM_SEED = 20261014

# ---------- 每日因子 ----------
DECAY = "linear"           # 事件效果在 TAU_MAIN 天內線性遞減到 0
