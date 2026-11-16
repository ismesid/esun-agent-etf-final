# AI Agent 主動式 ETF：玉山人工智慧公開挑戰賽 2026

資料探勘課程期末專案。參加 AI CUP 2026 玉山人工智慧公開挑戰賽「Agent 基金經理人」題目，隊伍 `TEAM_11586`。

在官方指定的 150 檔台股中，建立一個每天自動產生投資決策（D-Plan）的系統。比賽期間（2026-10-26 ～ 11-27）每個交易日都自動送件。

## 系統一句話

**F4 四因子規則決定買賣，AI（Claude）只能在嚴格權限內否決或減碼，並負責撰寫說明。**

```
官方資料 → F4 四因子打分（殖利率、外資持股比率、月營收驚喜、60 日上漲天數比例）
        → 規則引擎產生委託
        → 事件層：Claude 讀新聞與公告，只能「暫緩買進」或「建議減碼／出場」，由程式驗證後套用
        → Claude 撰寫 D-Plan 的判斷文字（不能改任何數字）
        → 自檢 → 自動送件
```

## 從哪裡讀起

| 想知道 | 看這裡 |
|---|---|
| 誰做了什麼 | [docs/team.md](docs/team.md) |
| 比賽規則與官方格式 | [docs/competition_rules/](docs/competition_rules/) |
| 正式系統怎麼運作、怎麼跑 | [competition/README.md](competition/README.md)、[docs/system/系統交付文件_20261020.md](docs/system/系統交付文件_20261020.md) |
| AI 的權限與所有 prompt | [competition/src/events/research.py](competition/src/events/research.py)（事件研究）、[competition/src/live/llm.py](competition/src/live/llm.py)（文字層） |
| 比賽前做過哪些研究 | [research/README.md](research/README.md) |
| 早期版本 | [prototypes/README.md](prototypes/README.md) |
| 比賽結果與送出的文件 | [results/README.md](results/README.md) |
| 賽後分析 | [analysis/README.md](analysis/README.md) |
| 每個檔案從舊 repo 哪裡來 | [docs/SOURCES.md](docs/SOURCES.md) |

## 資料夾

```
competition/   比賽正式版系統，可直接執行（原 remediation_v1 ＋ 排程與送件腳本 ops/）
research/      比賽前的研究，凍結不再修改
prototypes/    團隊分工前的早期版本
results/       比賽實際結果與送出的文件
analysis/      賽後分析，照固定流程新增
docs/          規則、系統文件、交接、設計筆記、會議紀錄、報告
data/          原始資料，只放本機、不進 git（說明見 data/README.md）
```

## 開發紀錄

完整的開發歷史保留在舊 repo [TyrannosaurusR/DataMiningFinalProject2026](https://github.com/TyrannosaurusR/DataMiningFinalProject2026)：

| 分支 | 內容 |
|---|---|
| `system-skeleton` | 比賽上線版，以及各組的研究、早期版本 |
| `main` | text_mining、remediation_v1 初版 |
| `linda/model-experiments-p9-p12` | 模型實驗 P9–P12 |
| `codex/joyce-mvp-snapshot` | 早期原型 |

本 repo 從舊 repo 複製內容並重新分類，不包含舊 repo 的 git 歷史。
