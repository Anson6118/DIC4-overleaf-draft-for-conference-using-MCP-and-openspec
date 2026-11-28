# DIC4 — Overleaf Draft for IEEE Conference using MCP and OpenSpec

> **DietSense**: A Spec-Driven, MCP-Based Conversational Agent for Auditable Dietary Assessment of Taiwanese Cuisine
> 核心原則：**LLM 負責理解與協調，領域工具（MCP server）負責計算，規則庫負責安全。**

延續 [DIC3](https://github.com/Anson6118/DIC3-Project-Proposal-Refactor-using-Openspec)（以 OpenSpec 重構的 DietSense 提案），DIC4 把提案寫成 **IEEE 會議論文 Overleaf 草稿**。論文主張的 MCP 工具層有實際可執行的原型，開發流程全程使用 **OpenSpec**。

## 作業要求對照

| # | 要求 | 完成位置 |
|---|---|---|
| 1 | Overleaf draft for IEEE conference | [`paper/main.tex`](paper/main.tex)（IEEEtran conference）＋ [`paper/refs.bib`](paper/refs.bib)；上傳用壓縮檔 [`dietsense-overleaf.zip`](dietsense-overleaf.zip) |
| 2 | OpenSpec on GitHub | [`openspec/`](openspec/)：6 個主規格 ＋ 已 archive 的 change `add-mcp-tool-server` |
| — | using MCP | [`mcp_server/`](mcp_server/)：以官方 MCP Python SDK 實作的 DietSense 工具伺服器（6 個白名單工具） |

## 論文結構（`paper/main.tex`）

| Section | 內容 | 數據來源 |
|---|---|---|
| Abstract / I. Introduction | 問題、缺口、4 項貢獻 | DIC3 `myplan/02-introduction.md`（已查核引用） |
| II. Related Work | LLM 營養估算、Tool-augmented agents 與 **MCP**、**Spec-driven development**、領域知識 | `refs.bib`（24 筆） |
| III. System Design | 三層架構（Fig. 1, TikZ）、MCP 工具表、信心與區間公式、**number guard**（Algorithm 1）、安全規則 | `openspec/specs/mcp-tool-server` |
| IV. Spec-Driven Development | OpenSpec workflow（Fig. 2）、scenario → test 追溯、實作中修訂 spec 的案例 | `openspec/changes/archive/*add-mcp-tool-server` |
| V. Preliminary Verification | Conformance（Table II）、實際 tool trace（Table III）、stdio 延遲（Table IV） | `paper/data/*.json`（由測試與腳本產生） |
| VI. Evaluation Plan | 500 筆語料、baselines、消融、20 人 × 7 天使用者研究 | 所有預期值以上標 **T** 標示為 Target |
| VII–VIII | 限制與結論 | — |

**誠實標示原則**：論文只報告實際跑出的結果（測試通過數、scenario 覆蓋率、延遲）。示範食物表的數值為近似值（`verified=false`），因此**不報告準確度**；所有預期成效都以 Target 標示。

### 上傳到 Overleaf

1. Overleaf → **New Project → Upload Project** → 選 `dietsense-overleaf.zip`
2. Compiler 用預設的 **pdfLaTeX**；`main.tex` 為主檔，BibTeX 會自動跑
3. 繳交前要補的地方：作者姓名與學校（`\author{...}`）、Acknowledgment 裡的 GitHub 網址、`hpa_tw_obesity` 引用的最新調查數字

## OpenSpec

```text
openspec/
├── config.yaml                         # 專案 context 與 artifact 規則
├── specs/                              # 主規格（6 capabilities, 33 requirements, 42 scenarios）
│   ├── meal-logging/                   # ← DIC3 匯入
│   ├── nutrition-estimation/           # ← DIC3 匯入
│   ├── energy-balance-analysis/        # ← DIC3 匯入
│   ├── dietary-recommendation/         # ← DIC3 匯入
│   ├── safety-guardrails/              # ← DIC3 匯入
│   └── mcp-tool-server/                # ← 本次 change archive 後產生
└── changes/archive/
    └── <date>-add-mcp-tool-server/     # proposal → specs → design → tasks（全部完成）
```

Workflow：`openspec new change` → proposal / delta spec / design / tasks → `openspec validate --strict` → 實作與測試 → `openspec archive`。實作時一個 scenario 測試失敗（「麵」沒有觸發澄清），我們先修 spec（加入歧義規則）、重新驗證，再改程式，這就是論文 §IV 的案例。

```bash
openspec list --specs
openspec show mcp-tool-server --type spec
openspec validate --specs --strict
```

## MCP Server

| Tool | 功能 |
|---|---|
| `search_food` | 多來源檢索（在地優先），回傳信心分數與 `needs_clarification` |
| `convert_portion` | 口語份量 → 克數，回傳採用的假設 |
| `calc_nutrition` | 熱量下限 / 點估計 / 上限、巨量營養素、資料來源 |
| `calc_tdee` | Mifflin-St Jeor BMR × 活動係數 |
| `safety_check` | OK / WARNING / DANGER（低熱量目標、極端節食語句、當日結算後偏低） |
| `verify_numbers` | Number guard：找出草稿回覆中沒有出現在工具輸出的數字 |

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m mcp_server          # 以 stdio 啟動（給 MCP host 用）
.\.venv\Scripts\python -m pytest              # 40 個測試；同時產生 paper/data/traceability.json
.\.venv\Scripts\python scripts\bench_latency.py 100   # 產生 paper/data/latency.json
$env:PYTHONPATH="."; .\.venv\Scripts\python scripts\demo_trace.py   # 論文 Table III 的實際 trace
```

接上 MCP host：專案根目錄的 [`.mcp.json`](.mcp.json) 可直接給 Claude Code 使用；Claude Desktop 則把同樣的 `command` / `args` 加到 `claude_desktop_config.json` 的 `mcpServers`（`command` 填 venv 中 python 的絕對路徑）。

> ⚠️ `mcp_server/data/foods.csv` 是**示範資料**（21 筆，近似值，全部 `verified=false`），用來讓原型離線可跑，不是經驗證的營養資料庫。正式匯入食藥署資料庫為後續工作（DIC3 tasks 1.1–1.2）。

## 目錄

```text
DIC4/
├── README.md
├── 要求.txt
├── paper/                 # IEEE 會議論文（Overleaf 專案內容）
│   ├── main.tex
│   ├── refs.bib
│   └── data/              # 測試與腳本產生的原始數據
├── dietsense-overleaf.zip # 直接上傳 Overleaf
├── mcp_server/            # MCP server（domain.py 純函式、server.py MCP 綁定、data/）
├── tests/                 # pytest，含 @scenario 標記與追溯表產生器
├── scripts/               # 延遲量測、demo trace
├── openspec/              # 規格
└── .mcp.json              # MCP host 設定範例
```
