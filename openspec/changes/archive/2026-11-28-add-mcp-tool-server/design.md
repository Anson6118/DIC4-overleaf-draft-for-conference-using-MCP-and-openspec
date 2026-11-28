# Design

## Context

動機見 `proposal.md` 的 Why；需求見 `specs/mcp-tool-server/spec.md`，以及 `openspec/specs/` 下由 DIC3 匯入的 5 個主規格。DIC3 只有提案，沒有程式碼；本 change 是第一份實作。限制：
- 一人、筆電環境（Windows），論文 demo 必須離線可跑。
- 正式營養資料庫尚未匯入（DIC3 tasks 1.1–1.2），原型只能用小型示範資料。
- 所有計算公式沿用 DIC3 design D3（信心與區間）與 `energy-balance-analysis`（Mifflin-St Jeor）。

## Goals / Non-Goals

**Goals:**
- 一個可用 `python -m mcp_server` 啟動的 MCP server，任何 MCP host 都能接上。
- 領域邏輯與 MCP 綁定分離：純函式層可直接單元測試，MCP 層只做序列化與錯誤轉換。
- 每個 spec scenario 都有對應測試（測試名稱含 scenario 名），可產出論文中的追溯表。

**Non-Goals:**
- 不實作 LLM host、對話管理或 UI。
- 不追求示範資料的營養正確性；論文中不以示範資料報告準確度。

## Decisions

### M1. 官方 Python SDK + FastMCP，stdio transport
- **理由**：官方 `mcp` SDK 直接由函式型別提示產生 `inputSchema`，減少手寫 schema 錯誤；stdio 只在本機程序間通訊，符合「本地執行與資料最小化」需求。
- **替代方案**：TypeScript SDK（與 DIC3 規劃的 Python 資料管線不一致）；Streamable HTTP transport（需要驗證授權，列為 out of scope）。

### M2. 兩層結構：`domain`（純函式）與 `server`（MCP 綁定）
- `mcp_server/domain.py`：`search_food`、`convert_portion`、`calc_nutrition`、`calc_tdee`、`safety_check`、`extract_numbers` 等純函式，不依賴 MCP。
- `mcp_server/server.py`：以 `@mcp.tool()` 包裝 domain 函式，配發 `call_id`，把 `ValueError` 轉成 MCP 錯誤結果，並把每次輸出的數值登錄到 session ledger。
- **理由**：確定性需求可在 domain 層直接驗證；白名單、錯誤轉換在 MCP 層以真實 client 做整合測試。

### M3. Session ledger 實作 number guard
server 程序內維護一個 ledger（`call_id → 輸出中所有數值`）。`verify_numbers(draft)` 以正規表示式抽出草稿中的數字（含小數與千分位、區間「520–690」拆成兩個數），與 ledger 比對；容許誤差 0.5（處理四捨五入）。年份、序號這類非營養數字同樣會被標出，由 host 決定是否改寫——寧可誤報也不漏報。
- **替代方案**：讓 LLM 在回覆中附上 `call_id` 引用（需要改 prompt 且 LLM 可能引用錯誤 id），留作 future work。

### M4. 信心分數與區間（沿用 DIC3 D3）
- 名稱相似度：完全符合名稱或別名 = 1.0；查詢為名稱子字串 = 0.6 + 0.4 × 長度比；其他以字元 bigram Jaccard 計算。
- `conf = similarity × source_weight × portion_clarity`；來源權重 `tw_fda` 1.0、`custom` 0.9、`usda` 0.8；份量明確度：明確克數 1.0、標準容器 0.9、模糊 0.7。
- `margin = kcal × min(0.10 + (1 − conf) × 0.5, 0.60)`。
- 澄清門檻 0.80；同分時在地來源優先（`tw_fda` > `custom` > `usda`）。
- 歧義規則（實作時新增）：只看分數門檻時，「麵」會因別名「湯麵」得到 0.80 而不觸發澄清，但它其實可能是陽春麵、牛肉麵或泡麵。因此另一道**不同料理**（名稱與別名無交集）的分數與最佳候選相差 < 0.10 時，也標記 `needs_clarification`。同一料理的跨來源候選（滷肉飯 tw vs usda）不算歧義。

### M5. 示範資料表
`mcp_server/data/foods.csv`：約 20 筆常見臺式餐點與飲料，欄位為 id、名稱、別名、來源類別、每 100 g 熱量與三大營養素、預設份量、`verified`。數值為近似值，全部標示 `verified=false`，並在 README 與論文中聲明。份量換算表 `portions.csv` 收錄碗/份/杯/個/盤 × 大中小的克數假設。

### M6. 安全規則
`safety_check(user_message, daily_total_kcal, day_closed, target_kcal)`：
- `R1_LOW_TARGET`：目標 < 1,200 kcal → `DANGER`。
- `R2_EXTREME_RESTRICTION`：比對極端節食語句樣式（不吃、斷食 N 天、吃完想吐、催吐…）→ `DANGER`。
- `R3_LOW_INTAKE_CLOSED_DAY`：只在 `day_closed = true` 且總攝取 < 1,200 → `WARNING`。
- `DANGER` 時 `block_restrictive_advice = true`，並附求助資源文字。

## Risks / Trade-offs

- [示範數值被誤認為正式結果] → `verified=false` 欄位、README 與論文聲明，論文不報告準確度，只報告 conformance 與延遲。
- [number guard 對非營養數字誤報] → 刻意偏向保守；host 收到後以工具值改寫或刪除。誤報率列入 DIC3 評估計畫。
- [規則式極端節食偵測召回率不足] → 只作為第一道防線；DIC3 tasks 3.2 的 60 句測試集仍需執行。
- [ledger 只存在記憶體，server 重啟後清空] → 與 MCP session 生命週期一致，屬預期行為。

## Migration Plan

新增模組，無遷移。Rollback：從 MCP host 設定中移除此 server 即可。

## Open Questions

- 正式部署時是否改用 Streamable HTTP 與 OAuth（不影響本 change 的 spec）。
