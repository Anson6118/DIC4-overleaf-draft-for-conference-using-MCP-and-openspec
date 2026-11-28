# Spec Delta：mcp-tool-server

## Purpose

以 Model Context Protocol 公開 DietSense 的確定性領域工具，讓任何支援 MCP 的 LLM host 只能透過白名單工具取得數值，且每個數值都能在協定層追溯到工具輸出。

## ADDED Requirements

### Requirement: 工具白名單
Server SHALL 透過 MCP `tools/list` 只公開 `search_food`、`convert_portion`、`calc_nutrition`、`calc_tdee`、`safety_check`、`verify_numbers` 六個工具，且每個工具 MUST 附帶 JSON Schema 形式的輸入定義與說明文字。

#### Scenario: 列出工具
- **WHEN** MCP client 連線後呼叫 `tools/list`
- **THEN** 回傳的工具名稱集合恰好等於上述六個，且每個工具都有 `inputSchema`

#### Scenario: 呼叫未公開的工具
- **WHEN** client 呼叫不在白名單中的工具名稱（例如 `delete_all`）
- **THEN** server 回傳錯誤結果，不執行任何動作

### Requirement: 確定性輸出
除 `call_id` 外，相同輸入呼叫同一工具 SHALL 得到相同的輸出；工具 MUST NOT 呼叫 LLM 或其他非確定性來源。

#### Scenario: 重複計算
- **WHEN** 以相同參數連續兩次呼叫 `calc_nutrition`
- **THEN** 兩次輸出除 `call_id` 外完全相同

### Requirement: 數值來源追溯
每個工具輸出 SHALL 包含唯一的 `call_id`；含有營養數值的輸出 MUST 同時標示資料來源（來源類別與項目識別碼）。

#### Scenario: 熱量結果附來源
- **WHEN** client 以「滷肉飯」的項目識別碼呼叫 `calc_nutrition`
- **THEN** 輸出包含 `call_id`、`source` 與 `food_id`，以及熱量下限、點估計、上限

### Requirement: 輸入驗證
工具收到不合法輸入（例如負的克數、未知的項目識別碼、超出範圍的年齡）時 SHALL 回傳 MCP 錯誤結果並說明原因，且 MUST NOT 回傳任何營養或能量數值。

#### Scenario: 負的份量
- **WHEN** client 以 `grams = -50` 呼叫 `calc_nutrition`
- **THEN** server 回傳錯誤結果，內容不含任何熱量數字

### Requirement: 低信心標記
`search_food` SHALL 為每個候選回傳 0–1 的信心分數；當最佳候選的信心低於 0.80，或另一道不同料理的分數與最佳候選相差小於 0.10 時，輸出 MUST 標記 `needs_clarification = true`，供 host 啟動澄清迴圈。同一料理在不同來源的候選不算歧義。

#### Scenario: 模糊查詢
- **WHEN** client 查詢「麵」這類無法區分品項的名稱
- **THEN** 輸出標記 `needs_clarification = true`，並列出多個候選

#### Scenario: 明確查詢
- **WHEN** client 查詢資料表中存在的完整名稱「滷肉飯」
- **THEN** 最佳候選為該項目且 `needs_clarification = false`

### Requirement: Number guard 工具
`verify_numbers` SHALL 接收 LLM 草稿回覆，找出其中所有數字，並回傳哪些數字無法對應到本 session 先前任何工具輸出；全部可對應時 MUST 回傳 `ok = true`。

#### Scenario: 草稿含有編造的數字
- **WHEN** 工具輸出的熱量點估計為 520，而 LLM 草稿寫「約 480 kcal」
- **THEN** `verify_numbers` 回傳 `ok = false`，並列出 480 為未追溯的數字

#### Scenario: 草稿數字皆可追溯
- **WHEN** LLM 草稿只引用本 session 工具輸出過的數值
- **THEN** `verify_numbers` 回傳 `ok = true`

### Requirement: 安全檢查工具
`safety_check` SHALL 依 `safety-guardrails` 的規則判定 `OK`、`WARNING` 或 `DANGER`，並回傳觸發的規則代碼；判定為 `DANGER` 時輸出 MUST 標示 `block_restrictive_advice = true`。

#### Scenario: 極端節食語句
- **WHEN** client 以使用者訊息「明天開始都不吃」呼叫 `safety_check`
- **THEN** 回傳 `DANGER`、對應規則代碼，且 `block_restrictive_advice = true`

#### Scenario: 當日未結算
- **WHEN** 當日未結算且累計攝取為 350 kcal
- **THEN** 回傳 `OK`，不觸發低攝取警示

### Requirement: 本地執行與資料最小化
Server SHALL 以 stdio transport 在本機執行，核心工具 MUST 不需網路連線；server MUST NOT 將使用者身體資料寫入檔案或日誌。

#### Scenario: 離線計算
- **WHEN** 在無網路環境啟動 server 並呼叫 `calc_tdee`
- **THEN** 工具正常回傳結果
