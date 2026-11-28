# Proposal：以 MCP Server 提供 DietSense 確定性領域工具

## Why

DIC3 的設計（D2）規定 LLM 只能呼叫白名單工具，但工具介面綁在單一 LLM 供應商的 function-calling 格式上，換模型就得重寫 schema，也無法用同一套工具做跨模型的比較實驗。Model Context Protocol (MCP) 是開放的 LLM–工具介面標準，把工具寫成一個 MCP server，就能讓任何支援 MCP 的 host（Claude Desktop、Claude Code、IDE agent、自寫 client）以同一份 schema 使用，也讓「每個數字都可追溯到工具輸出」可以在協定層驗證。期末論文需要一個可實際執行的原型來支撐架構主張，因此現在就要把工具層實作出來。

## What Changes

- 新增一個本地 MCP server（stdio transport），只公開 6 個白名單工具：`search_food`、`convert_portion`、`calc_nutrition`、`calc_tdee`、`safety_check`、`verify_numbers`。
- 每個工具輸出的數值都附 `call_id` 與資料來源，供 number guard 追溯。
- 新增 `verify_numbers`：檢查 LLM 草稿回覆中的每個數字是否出現在本 session 的工具輸出中（number guard 的協定層實作）。
- `safety_check` 以純規則實作 `safety-guardrails` 的低熱量目標、當日結算判定與極端節食語句攔截，供 host 在 LLM 產生回覆前後各呼叫一次。
- 附一份小型示範食物表（demo seed，數值為近似值、標示 `verified: false`），讓原型可離線執行；正式資料匯入沿用 DIC3 tasks 1.1–1.2。
- 以自動化測試覆蓋本 change 與既有 spec 中可由工具層驗證的 scenario，結果寫進 IEEE 論文的 preliminary verification。
- **Out of scope**：LLM host / 對話 UI 本身、意圖分類與澄清迴圈的 LLM prompt、飲食紀錄持久化（`update_log` / `get_daily_log`）、遠端 HTTP transport 與驗證授權、正式營養資料庫匯入、使用者研究。

## Capabilities

### New Capabilities
- `mcp-tool-server`：以 MCP 協定公開 DietSense 確定性工具的介面契約，包含工具白名單、輸入驗證、數值來源追溯、number guard 與安全檢查的呼叫介面。

### Modified Capabilities
（無：`nutrition-estimation`、`energy-balance-analysis`、`safety-guardrails` 的需求不變，本 change 只提供其工具層實作與測試。）

## Impact

- 新增 `mcp_server/`（Python 套件）與 `tests/`。
- 新依賴：`mcp`（官方 Python SDK）、`pytest`。
- 既有 spec：`nutrition-estimation`（區間、在地優先、份量假設）、`energy-balance-analysis`（BMR）、`safety-guardrails`（1,200 kcal 規則、當日結算、極端節食語句）的部分 scenario 會由本 change 的測試覆蓋。
- 文件：`paper/` 的 IEEE 會議論文 System Design 與 Preliminary Verification 章節以本 change 為依據。
