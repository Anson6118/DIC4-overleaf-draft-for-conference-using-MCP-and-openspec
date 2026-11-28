# energy-balance-analysis Specification

## Purpose

依能量平衡模型，將每日攝取與個人化能量需求比較，產生缺口分析、巨量營養素比例與長期趨勢，讓紀錄轉化為可行動的資訊。

## Requirements

### Requirement: 個人資料與 BMR / TDEE 估算
系統 SHALL 依使用者的年齡、性別、身高、體重，以 Mifflin-St Jeor 公式估算 BMR，乘上活動係數得到 TDEE，並 MUST 在介面上註明此為估計值及其公式。

#### Scenario: 計算 TDEE
- **WHEN** 使用者為男性、30 歲、175 cm、70 kg、活動係數 1.375
- **THEN** 系統顯示 BMR 1648.75 kcal、TDEE 約 2267 kcal，並註明公式名稱

#### Scenario: 個人資料不完整
- **WHEN** 使用者尚未提供身高或體重
- **THEN** 系統只顯示攝取總量，不計算缺口，並提示補齊資料可啟用個人化分析

### Requirement: 每日缺口分析
系統 SHALL 計算當日攝取（點估計與區間）和目標熱量的差值，並以「尚可攝取」或「已超過」表述。

#### Scenario: 晚餐前查詢
- **WHEN** 使用者目標 1800 kcal，當日已記錄 1250 kcal 後詢問「今天還能吃多少？」
- **THEN** 系統回覆尚可攝取約 550 kcal，並附上依記錄區間推得的範圍

### Requirement: 巨量營養素比例
系統 SHALL 計算當日蛋白質、碳水、脂肪的熱量占比，並標示是否落在 AMDR 範圍（碳水 45–65%、蛋白質 10–35%、脂肪 20–35%）。

#### Scenario: 脂肪占比超標
- **WHEN** 當日脂肪熱量占比為 42%
- **THEN** 分析結果標示脂肪高於建議範圍，並以圓餅圖呈現三大營養素占比

### Requirement: 趨勢視覺化
系統 SHALL 提供至少 7 天的每日攝取與目標對照折線圖；未記錄的日子 MUST 顯示為缺值，不可視為 0 kcal。

#### Scenario: 中間有未記錄日
- **WHEN** 使用者過去 7 天中有 2 天未記錄
- **THEN** 趨勢圖在這 2 天顯示缺值，平均值只以有記錄的 5 天計算
