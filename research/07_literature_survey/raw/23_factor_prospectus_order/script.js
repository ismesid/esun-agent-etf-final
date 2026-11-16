export const meta = {
  name: 'factor-prospectus-order',
  description: 'Read-only trace of how factor screening, ETF theme and the prospectus depend on each other, then verify every quote',
  phases: [
    { title: 'Trace', detail: 'four independent read-only investigators' },
    { title: 'Verify', detail: 'check each quote and interpretation against the file' },
  ],
}

const ROOT = 'D:\\課業\\大三上\\資料探勘'
const SCRATCH = 'C:\\Users\\E2546\\AppData\\Local\\Temp\\claude\\d-------------\\40138401-ebd5-4a84-acd0-f53b77734851\\scratchpad'

const READ_HINTS = `
讀檔提示：
- .md / .csv 用 Read 工具。
- .pdf 用 Read 工具並指定 pages 參數（每次最多 20 頁）。
- .docx 沒有直接讀取工具：用 PowerShell 把檔案複製到 ${SCRATCH} 底下你自己新建的空資料夾，改名為 .zip，用 Expand-Archive 解開，再讀 word\\document.xml 並移除 XML 標籤（例如 regex 取出 <w:t> 內文，以 </w:p> 當換行）。輸出中文前先把 [Console]::OutputEncoding 與 $OutputEncoding 設成 UTF-8，避免亂碼。`

const COMMON = `你是只讀的調查員。不得修改、移動、刪除 ${ROOT} 底下任何檔案；暫存檔只能放在 ${SCRATCH} 底下你自己新建的空資料夾。回報用繁體中文。引文（quote）必須逐字取自原檔，不含行號前綴、不改寫；找不到就不要編造，改放進 notStated。不要提出時程或待辦建議，只回報原文說了什麼、沒說什麼。${READ_HINTS}`

const CLAIMS_SCHEMA = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    claims: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          file: { type: 'string' },
          location: { type: 'string' },
          quote: { type: 'string' },
          claim: { type: 'string' },
        },
        required: ['file', 'location', 'quote', 'claim'],
      },
    },
    orderings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          before: { type: 'string' },
          after: { type: 'string' },
          claimIndexes: { type: 'array', items: { type: 'integer' } },
          note: { type: 'string' },
        },
        required: ['before', 'after'],
      },
    },
    contradictions: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          description: { type: 'string' },
          claimIndexes: { type: 'array', items: { type: 'integer' } },
        },
        required: ['description'],
      },
    },
    notStated: { type: 'array', items: { type: 'string' } },
  },
  required: ['summary', 'claims'],
}

const EDITS_SCHEMA = {
  type: 'object',
  properties: {
    summary: { type: 'string' },
    edits: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          file: { type: 'string' },
          line: { type: 'integer' },
          current: { type: 'string' },
          problem: { type: 'string' },
          suggestion: { type: 'string' },
          severity: { type: 'string', enum: ['must', 'should', 'optional'] },
        },
        required: ['file', 'line', 'current', 'problem', 'suggestion', 'severity'],
      },
    },
  },
  required: ['summary', 'edits'],
}

const VERIFY_SCHEMA = {
  type: 'object',
  properties: {
    items: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          index: { type: 'integer' },
          verdict: { type: 'string', enum: ['verified', 'quote_not_found', 'over_interpreted', 'wrong_location'] },
          note: { type: 'string' },
          correctedQuote: { type: 'string' },
        },
        required: ['index', 'verdict'],
      },
    },
    overall: { type: 'string' },
  },
  required: ['items', 'overall'],
}

const TASKS = [
  {
    key: 'dependency-statements',
    schema: CLAIMS_SCHEMA,
    prompt: `${COMMON}

研究問題：ETF 主題、因子篩選、「主要因子」、ETF 說明書（ETF 投資策略說明文件）、「凍結」這幾件事，原文規定或暗示的先後與依賴關係是什麼？

請完整讀以下兩個檔案（不要只讀片段）：
- ${ROOT}\\交接文件.md
- ${ROOT}\\架構設計草案_v0.md

用 claims 逐字引用並附章節位置，逐項回答：
1. 「主要因子」（與「輔助特徵」）是在哪一步、依據什麼被決定？進不進說明書的判準是什麼？
2. 說明書要揭露哪些與因子有關的內容？繳交期間是什麼時候？
3. 因子篩選的各關（IC 檢定、去冗餘、窗內穩定性、樣本外與可投資、凍結）在原文預計是說明書繳交之前還是之後完成？有沒有明寫？
4. 「凍結」（漏斗第 7 關）與說明書的關係：誰要配合誰？
5. 主題定案與選因子的先後（例如交接文件 §9）。
6. D-Plan 推論與說明書主要因子的對應要求。
7. 設計 §5 時程表與漏斗各關、說明書繳交日的對應：原文有沒有排出來？

orderings 用「X 必須早於 Y」的形式列出原文支持的先後關係；contradictions 列出原文彼此衝突、循環依賴或在時間上做不到的地方（附 claims 索引，從 0 起算）；notStated 列出原文沒回答的問題。若原文的說法和你的預期不同，照實回報。`,
  },
  {
    key: 'official-requirements',
    schema: CLAIMS_SCHEMA,
    prompt: `${COMMON}

研究問題：官方文件對「ETF 說明書裡的主要選股因子」要求到多具體？說明書與之後交易的一致性怎麼規定？

請讀：
- ${ROOT}\\競賽繳交\\玉山挑戰賽_ETF投資策略說明文件_範例文件_v1.pdf
- ${ROOT}\\競賽繳交\\玉山挑戰賽_ETF投資策略說明文件_參賽隊伍繳交格式_v1.docx
- ${ROOT}\\競賽繳交\\D-Plan_撰寫指南.md（尤其 ④ 與自我檢查）
- ${ROOT}\\AI CUP 2026玉山人工智慧公開挑戰賽_比賽辦法.pdf（找出所有與說明書、投資主題、選股因子、一致性、偏離、取消資格、修改或重新繳交有關的條文；超過 20 頁就分批讀）

用 claims 逐字引用：
1. 說明書各欄位名稱與限制；是否有獨立的「選股因子」欄位，或只在理念內要求提及？
2. 範例文件中所有提到因子、選股條件、篩選標準的句子（逐字），並在 claim 欄判斷呈現層級：具體因子（有公式或門檻）、因子家族（例如「營收成長動能」）、或其他。
3. 辦法與撰寫指南對「交易與說明書一致」的要求、偏離的處置、檢查方式。
4. 說明書的繳交時間，能否在賽期中修改或重新繳交（找不到就放 notStated）。

orderings、contradictions 沒有內容就給空陣列。不要推論官方沒寫的事。`,
  },
  {
    key: 'team-meeting-docs',
    schema: CLAIMS_SCHEMA,
    prompt: `${COMMON}

研究問題：隊伍自己的開會文件怎麼描述「因子表 → 因子篩選（IC、分組回測等）→ 主題說明／ETF 說明書」的先後？

請讀 ${ROOT} 頂層的：
- 第一次開會構想_20261006_凃智中.pdf（同名 docx 內容相近，擇一完整讀，另一份只在 PDF 有疑義時核對）
- 第二次開會構想_20261011_凃智中.docx
另外在 ${ROOT} 頂層（不含 research 子資料夾）與 ${ROOT}\\骨架整理 下搜尋「主題說明」「說明書」「投資策略說明」這幾個詞，記錄出現在哪些檔案與位置。

用 claims 逐字引用：
1. 隊伍文件裡因子表、IC、分組回測、篩選這些步驟的描述，以及它們和「主題」「說明書」的先後。
2. 「主題說明」這個詞在哪些檔案出現、指的是什麼。
3. 隊伍文件和 ${ROOT}\\架構設計草案_v0.md 的漏斗在先後上有沒有出入（只回報有出入的地方，附雙方引文）。
已知情況：第二次開會構想 docx 的標題仍寫「第一次開會提案」，不用回報。`,
  },
  {
    key: 'skeleton-blast-radius',
    schema: EDITS_SCHEMA,
    prompt: `${COMMON}

背景：${ROOT}\\骨架整理 是兩份原文（交接文件.md、架構設計草案_v0.md）的整理版，共 28 個 md 檔：00_overview.md、glossary.md、status.md、open_questions.md，以及 modules\\M1…M8 各資料夾的 summary.md、detail.md、interface.md。

要檢查的新模型（尚未確認，請當成待檢查的假設，不要當成事實）：
 ① M7 先提供「主題範圍／主題候選池」給 M3，決定因子檢定用的選股池；
 ② M3 的因子篩選漏斗跑完後，把「篩選後的主要因子（3–5 個）」交給 M7 寫進說明書；
 ③ 說明書鎖定後，M3 凍結（漏斗第 7 關）時，因子清單必須與說明書一致。
也就是：主要因子是 M3 的輸出、M7 的輸入，不是 M7 決定後交給 M3。

任務：完整讀完 28 個檔案，找出所有與「主要因子由誰決定、流向哪裡、M3 與 M7 的先後」有關，且在新模型下需要修改或會變得自相矛盾的句子、表格列與 mermaid 邊。間接影響的也要列（例如 glossary 的定義、M5 對 M7 的依賴描述、M3 detail 漏斗表第 2 與第 7 關、M7 summary 的「上游決策」說法）。每一筆給：檔名（相對於骨架整理）、行號、目前原文、問題、建議改寫。severity：must＝不改會與新模型直接矛盾；should＝不改會誤導；optional＝可改可不改。`,
  },
]

function verifyPrompt(task, report) {
  return `${COMMON}

另一位調查員針對下列任務交出報告。你的工作是逐筆核對，不是重做調查。
任務：${task.key}
報告（JSON）：
${JSON.stringify(report, null, 1)}

對 claims（或 edits）的每一筆，index 從 0 起算，依序：
- 開啟 file 指定的檔案，確認 quote（edits 則是 current）逐字存在（容許空白、全形半形、markdown 符號的差異），位置（章節或行號）大致正確；
- 確認 claim（edits 則是 problem）的詮釋沒有超出引文能支持的範圍；
- verdict 只能是 verified / quote_not_found / over_interpreted / wrong_location；不是 verified 的在 note 說明，盡量給 correctedQuote。
最後 overall 用一段話說明這份報告整體可不可靠；若 orderings、contradictions、notStated 裡有你認為站不住腳的項目，一併指出。`
}

log('Trace: 4 investigators, each followed by a quote verifier')
const results = await pipeline(
  TASKS,
  t => agent(t.prompt, { label: `trace:${t.key}`, phase: 'Trace', schema: t.schema }),
  (report, t) => report
    ? agent(verifyPrompt(t, report), { label: `verify:${t.key}`, phase: 'Verify', schema: VERIFY_SCHEMA })
        .then(v => ({ key: t.key, report, verdicts: v }))
    : null
)

const ok = results.filter(Boolean)
log(`${ok.length}/${TASKS.length} investigations completed`)
return ok
