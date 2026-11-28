# Tasks

## 1. 專案骨架

- [x] 1.1 建立 `mcp_server/` 套件與 `requirements.txt`（`mcp`、`pytest`），驗證：`python -c "import mcp_server"` 成功
- [x] 1.2 建立示範資料 `foods.csv`（約 20 筆，全部 `verified=false`）與 `portions.csv`，驗證：載入測試確認欄位完整且每筆都有來源類別

## 2. Domain 層（純函式）

- [x] 2.1 實作 `search_food`（相似度 × 來源權重、在地優先、`needs_clarification`），驗證：「滷肉飯」明確查詢與「麵」模糊查詢兩個 scenario 測試通過
- [x] 2.2 實作 `convert_portion` 與 `calc_nutrition`（點估計 + 區間、份量假設），驗證：「低信心區間較寬」「顯示份量假設」「負的份量」scenario 測試通過
- [x] 2.3 實作 `calc_tdee`（Mifflin-St Jeor × 活動係數），驗證：30 歲男性 175 cm / 70 kg 的 BMR = 1648.75 測試通過
- [x] 2.4 實作 `safety_check`（R1–R3），驗證：「極端節食語句」「當日未結算」「結算後偏低」「要求 800 kcal」scenario 測試通過
- [x] 2.5 實作數字抽取（小數、千分位、區間），驗證：單元測試涵蓋 `520–690`、`1,648.75`、`0.8` 等格式

## 3. MCP 層

- [x] 3.1 以 FastMCP 包裝六個工具並配發 `call_id`、登錄 ledger，驗證：「熱量結果附來源」「重複計算」scenario 測試通過
- [x] 3.2 實作 `verify_numbers`，驗證：「草稿含有編造的數字」「草稿數字皆可追溯」scenario 測試通過
- [x] 3.3 以真實 MCP client（stdio）做整合測試，驗證：「列出工具」「呼叫未公開的工具」「離線計算」scenario 測試通過
- [x] 3.4 撰寫 MCP host 設定範例與 README 使用說明，驗證：README 中的啟動指令可照做執行

## 4. 論文支撐資料

- [x] 4.1 產生 scenario → 測試追溯表與測試結果摘要，驗證：`pytest` 全數通過，追溯表涵蓋本 change 所有 scenario
- [x] 4.2 量測 stdio 工具呼叫延遲（100 次 `calc_nutrition`，中位數與 p95），驗證：輸出 `paper/data/latency.json`

## Workflow follow-up

- 全部任務完成後執行 `openspec archive add-mcp-tool-server -y`，將 `mcp-tool-server` 合併進 `openspec/specs/`。
- Archive 後執行 `openspec validate --specs --strict` 確認主規格有效。
