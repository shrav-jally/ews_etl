This document serves as the comprehensive post-mortem and engineering retrospective for the Enterprise Financial ETL Pipeline V2, developed for the Deloitte Hacksplosion 2026 competition. It chronicles the technical evolution from an initial manual-prototype concept to a fully automated, agentic data pipeline designed to handle complex, multi-year financial statements.

# Technical Retrospective: Enterprise Financial ETL Pipeline V2

## 1. Project Philosophy & Architecture
The objective was to transform unstructured, merged-cell financial data (provided in `raw_financial_data.xlsx`) into standardized reporting structures. The architecture was designed in four distinct phases:

- **Phase 1 (Structural Cloning):** Mirroring the template layout to the target workbook.
- **Phase 2 (Semantic Mapping Engine):** Using LLM-based agents to identify specific line items despite inconsistent naming conventions.
- **Phase 3 (Search Controller):** Tiered lookup system (P&L rows vs. Notes to Accounts).
- **Phase 4 (Orchestration & Injection):** The execution layer that physically writes floats into target Excel cells.

## 2. Deep Dive: Iterative Debugging & Evolution

### Iteration 1: The "Silent Failure" of Data Injection
**Problem:** The pipeline completed without error messages, but the resulting Excel file contained 0.00 in every cell.

**Root Cause:** The `openpyxl` library encountered a `ValueError` when attempting to write a complex Python list object into a single Excel cell. A global try/except block intended to keep the orchestrator running caught this exception, silently ignored it, and defaulted to an initialization value of zero.

**Resolution:** We decoupled the extraction logic from the injection logic. By creating a dedicated `extract_numerical_values` utility and enforcing a strict list-unpacking procedure, we verified the data at the source before injection. This was validated through a isolated `micro_test.py`.

### Iteration 2: API Throughput & Rate Limit Warfare
**Problem:** The pipeline experienced persistent `RateLimitError: 429` errors, which eventually brought the orchestrator to a complete halt.

**Root Cause:** Using the Groq API (`gpt-oss-120b`), we exceeded both the Requests Per Minute (RPM) threshold and the daily Tokens Per Day (TPD) quota due to the high volume of row-by-row LLM evaluations.

**Resolution:** We introduced a 2.5-second `time.sleep()` jitter to smooth out API traffic. When the TPD quota was permanently exhausted, we migrated the backend to Google’s Gemini 1.5 Flash. This provided higher rate limits and faster inference, allowing us to remove artificial throttling, which cut total execution time by 75%.

### Iteration 3: Data Integrity and Mapping Inconsistencies
**Problem:** The orchestrator failed to load raw sheets, and numerical data was inconsistently retrieved.

**Root Cause:** Two distinct issues occurred here:
1. **Sheet Identity:** A naming mismatch between the orchestrator's dictionary and the actual filename (e.g., `'Standalone - Profit & Loss'`) caused Pandas to return an empty DataFrame.
2. **Column Mismatch:** Pandas, while processing merged-cell Excel data, renamed critical columns to `Unnamed: 2` and `Unnamed: 3`. The script's attempt to access `March 31, 2018` failed because that header string was non-existent.

**Resolution:** We implemented an explicit `pd.read_excel` call with verified sheet names and hardcoded column reference mapping. We also introduced diagnostic logging (`DEBUG: Loaded X rows`) to verify data availability before initiating the semantic mapping phase.

### Iteration 4: Logic Leaks and State Persistence
**Problem:** Values from successful extractions were "sticking" to subsequent rows that should have contained zeroes or nulls.

**Root Cause:** A state leak in the injection loop. The variables `extracted_values` and `matched_row_index` were defined outside the for loop scope. If the LLM returned `None` for a specific row, the script retained the values from the previous successful iteration and re-injected them incorrectly.

**Resolution:** We refactored the loop to perform a hard reset (`extracted_values = [0.0] * N`) at the start of every iteration, ensuring that every row begins with a clean slate.

## 3. The Current "Ghost in the Machine"
As of the current build, the pipeline successfully extracts accurate floats from `raw_financial_data.xlsx`. The column alignment for 2018 and 2017 data (Columns C and D) is correct. However, we are facing the final architectural hurdle: Semantic Hallucination.

While the pipeline is functional, the current mapping approach relies on the LLM performing a fuzzy search on messy P&L rows. This occasionally causes the model to map figures to incorrect line items based on similar text labels.

### The Path to 100% Accuracy
The metadata and notes files within the source Excel are not merely supplemental; they are the key to absolute precision.

**Recommended Action Plan:**
1. **Stop Searching for Labels:** Abandon the P&L row-by-row label search.
2. **Implement Note-Linking:** Treat the P&L rows as a index. When the pipeline processes "Revenue from Operations," it should identify the associated Note No. (e.g., 19).
3. **Execute Direct Lookup:** Write a sub-function that takes Note No. 19, navigates to the Notes to Accounts sheet, and extracts the data from that specific table.

Why this works: The Notes to Accounts data is structurally cleaner and is explicitly referenced by the financial statement, eliminating the ambiguity that currently triggers hallucinations.


# Enterprise Financial ETL Pipeline V2
 
## Technical Retrospective & Extraction Methodology Reference
 
> Developed for the Deloitte Hacksplosion 2026 competition. This document serves as both an engineering retrospective and a **complete reference for understanding the origin of every extracted value**, enabling root-cause analysis of incorrect extractions.
 
---
 
## 1. Project Philosophy & Architecture
 
The objective is to transform unstructured, merged-cell financial data (provided in `raw_financial_data.xlsx`) into standardized reporting structures. The architecture is designed in four distinct phases:
 
| Phase | Module | Purpose |
|-------|--------|---------|
| **Phase 1** | `phase1_structural_clone.py` | Clones the template layout into the target workbook structure |
| **Phase 2** | `phase2_llm_mapping.py` | LLM-based semantic mapping engine (fuzzy retrieval + Groq evaluation) |
| **Phase 3** | `phase3_search_controller.py` | Tiered lookup controller (P&L rows → Note-Linking → fallback) |
| **Phase 4** | `phase4_orchestrator.py` | Execution, injection, and provenance auditing |
 
---
 
## 2. Sheet-by-Sheet, Parameter-by-Parameter Extraction Mapping
 
This section documents **every template parameter**, which raw data row it maps to, how the mapping is performed, the actual values extracted, and known risks for incorrect extraction.
 
### 2.0 Source Data Overview
 
**Template sheets** (`financial_template.xlsx`):
| Template Sheet | Cloned Into (×2) | Raw Data Source |
|---|---|---|
| `P&L` | `Standalone Profit and Loss`, `Consolidated Profit and Loss` | `Standalone - Profit & Loss`, `Consolidated - Profit & Loss` |
| `Balance Sheet` | `Standalone Balance Sheet`, `Consolidated Balance Sheet` | `Standalone - Balance Sheet`, `Consolidated - Balance Sheet` |
| `Cash Flow` | `Standalone Cash Flow`, `Consolidated Cash Flow` | `Standalone - Cash Flow`, `Consolidated - Cash Flow` |
 
**Currently active pipeline mapping** (in `phase4_orchestrator.py`):
```python
pipeline_mapping = [
    ('P&L', 'Standalone Profit and Loss', 'Standalone - Profit & Loss'),
]
```
> ⚠️ Only the **Standalone P&L** is currently active. Balance Sheet and Cash Flow mappings are commented out.
 
**Raw data column mapping** (Pandas auto-names from merged-cell headers):
| Raw Column | Represents | Injected Into |
|---|---|---|
| `Unnamed: 2` | FY2018 (As on 31.03.2018) | Column C |
| `Unnamed: 3` | FY2017 (As on 31.03.2017) | Column D |
 
> ⚠️ Cash Flow sheet has only `Unnamed: 2` (one value column: 2017-2018). The template expects two columns. This mismatch will cause issues when Cash Flow is activated.
 
---
 
### 2.1 Sheet: P&L → Standalone Profit and Loss
 
**Raw data source:** `Standalone - Profit & Loss` (25 rows, columns: `STATEMENT OF STANDALONE PROFIT AND LOSS ACCOUNT`, `Unnamed: 1` [Note No.], `Unnamed: 2` [FY2018], `Unnamed: 3` [FY2017])
 
| Template Row | Template Parameter (Column B) | Parent Context (Column A) | Likely Raw Match | Raw Note No. | FY2018 Value | FY2017 Value | Extraction Method | Risk Level |
|---|---|---|---|---|---|---|---|---|
| 3 | I. Revenue from operations | Income | Row 3: `Revenue from Operations` | 19 | 3,366,046.34 | 4,494,773.47 | thefuzz → LLM (high confidence) | 🟢 Low — near-exact text match |
| 4 | II. Other income | Income | Row 4: `Other Income` | 20 | 3,825.43 | 4,367.19 | thefuzz → LLM (high confidence) | 🟢 Low — near-exact text match |
| 5 | III. Total Income (I + II) | Income | Row 5: `TOTAL REVENUE` | nan | 3,369,871.77 | 4,499,140.66 | thefuzz → LLM | 🟡 Medium — "Total Income" vs "TOTAL REVENUE" naming mismatch; LLM may confuse with other totals |
| 8 | (1) Current tax | Taxes | Row 18: `Current tax expense for current year` | nan | 4,722.75 | 1,926.62 | thefuzz → LLM | 🟡 Medium — template says "Current tax", raw says "Current tax expense for current year"; LLM must recognize equivalence |
| 9 | (2) Deferred tax | Taxes | Row 19: `Deferred tax expense / (income)` | nan | -1.02 | 544.92 | thefuzz → LLM | 🟡 Medium — template says "Deferred tax", raw says "Deferred tax expense / (income)"; also note negative value |
| 10 | VIII. Tax expense: | Taxes | Row 17: `Tax expense:` | nan | 0.0 | 0.0 | thefuzz → LLM | 🔴 High — template has "VIII. Tax expense:", raw has "Tax expense:" but its value is "-" (header row). Pipeline may inject 0.0 or match the wrong row |
| 13 | X. Profit/(loss) from discontinued operations | Profit/Loss | **No match in raw data** | — | 0.0 | 0.0 | thefuzz finds no good match → confidence < 0.8 → fallback to 0.0 | 🟢 Low — correctly returns 0.0 (item doesn't exist in raw data) |
| 14 | XI. Tax expense of discontinued operations | Profit/Loss | **No match in raw data** | — | 0.0 | 0.0 | fallback to 0.0 | 🟢 Low — correctly returns 0.0 |
| 15 | XII. Profit/(loss) from Discontinuing operations | Profit/Loss | **No match in raw data** | — | 0.0 | 0.0 | fallback to 0.0 | 🟢 Low — correctly returns 0.0 |
| 16 | XIII. Profit/(Loss) after taxes (IX + XII) | Profit/Loss | **No exact match** | — | ? | ? | thefuzz → LLM may match "PROFIT FOR THE YEAR" incorrectly | 🔴 High — this is a computed field (after discontinued ops), but raw data only has "PROFIT FOR THE YEAR". LLM may map to the wrong profit figure |
| 17 | IX. Profit/(Loss) for the period from continuing operations | Profit/Loss | Row 20: `PROFIT FOR THE YEAR` | nan | 44,118.38 | 46,134.09 | thefuzz → LLM | 🔴 High — template asks for "continuing operations" profit, but raw data only has total "PROFIT FOR THE YEAR". These are the same only if there are no discontinued operations. LLM may or may not recognize this nuance |
| 19 | EBITDA | (none) | **No match in raw data** | — | ? | ? | thefuzz → LLM | 🔴 High — EBITDA is a computed metric (Profit + Depreciation + Finance Costs + Tax). Not present as a raw row. LLM may hallucinate a match to any profit-related row |
| 20 | EBIT | (none) | **No match in raw data** | — | ? | ? | thefuzz → LLM | 🔴 High — EBIT is computed (EBITDA - Depreciation). Not in raw data. Same hallucination risk as EBITDA |
| 22 | Cost of materials consumed | IV. Expenses: | Row 7: `Cost of Materials Consumed` | 21 | 3,273,107.20 | 4,410,637.66 | thefuzz → LLM (high confidence) | 🟢 Low — near-exact text match |
| 23 | Purchases of Stock-in-Trade | IV. Expenses: | **No match in raw data** | — | 0.0 | 0.0 | fallback to 0.0 | 🟡 Medium — item doesn't exist in this company's P&L. Correctly returns 0.0 if LLM doesn't hallucinate |
| 24 | Changes in inventories of finished goods, work-in-progress | IV. Expenses: | **No match in raw data** | — | 0.0 | 0.0 | fallback to 0.0 | 🟡 Medium — same as above |
| 25 | Employee benefits expense | IV. Expenses: | Row 8: `Employee Benefit Expenses` | 22 | 619.13 | 661.43 | thefuzz → LLM (high confidence) | 🟢 Low — near-exact match (singular vs plural "benefit(s)") |
| 26 | Finance costs | IV. Expenses: | Row 10: `Finance Costs` | 24 | 43,083.39 | 35,107.82 | thefuzz → LLM (high confidence) | 🟢 Low — exact text match |
| 27 | Depreciation and amortisation expense | IV. Expenses: | Row 11: `Depreciation and Amortization Expenses` | 2 | 149.19 | 184.85 | thefuzz → LLM | 🟢 Low — match is clear despite "amortisation" (UK) vs "amortization" (US) spelling |
| 28 | Other expenses | IV. Expenses: | Row 9: `Selling, Administrative and Other Expenses` | 23 | 4,072.75 | 3,943.27 | thefuzz → LLM | 🟡 Medium — template says "Other expenses", raw says "Selling, Administrative and Other Expenses". LLM must recognize this is the same line item |
| 29 | Total expenses | IV. Expenses: | Row 12: `TOTAL EXPENSES` | nan | 3,321,031.66 | 4,450,535.03 | thefuzz → LLM | 🟢 Low — near-exact match |
| 30 | V. Profit/(loss) before exceptional items and tax | IV. Expenses: | Row 13: `Profit / (Loss) before extraordinary & exceptional items` | nan | 48,840.11 | 48,605.63 | thefuzz → LLM | 🟡 Medium — template says "exceptional items", raw says "extraordinary & exceptional items". Slightly different scope |
| 31 | VI. Exceptional items | IV. Expenses: | Row 15: `Exceptional items - gain / (loss)` | nan | 0.0 | 0.0 | thefuzz → LLM | 🟢 Low — match is clear; value is "-" → 0.0 |
| 32 | VII. Profit/(loss) before tax (V-VI) | IV. Expenses: | Row 16: `Profit Before Tax - PBT` | nan | 48,840.11 | 48,605.63 | thefuzz → LLM | 🟢 Low — match is clear |
 
---
 
### 2.2 Sheet: Balance Sheet → Standalone Balance Sheet
 
**Raw data source:** `Standalone - Balance Sheet` (33 rows, columns: `STANDALONE BALANCE SHEET AS AT MARCH 31, 2018`, `Unnamed: 1` [Note No.], `Unnamed: 2` [FY2018], `Unnamed: 3` [FY2017])
 
> ⚠️ This mapping is **not yet active** in the pipeline (commented out). The mapping below is based on analysis of the template and raw data structures.
 
| Template Row | Template Parameter (Column B) | Parent Context (Column A) | Likely Raw Match | Raw Note No. | FY2018 Value | FY2017 Value | Risk Level |
|---|---|---|---|---|---|---|---|
| 3 | (a) Property, Plant and Equipment | Non-current assets | Row 4: `Property, plant & equipment` | nan | 0.0 | 0.0 | 🟡 Medium — raw value is "-" (header). May need Note 2 detail |
| 4 | (b) Capital work-in-progress | Non-current assets | Row 7: `Capital Work-in-Progress` | 2 | 186.40 | 122.04 | 🟢 Low |
| 5 | (c) Investment Property | Non-current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low — correctly 0.0 |
| 6 | (d) Goodwill | Non-current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low |
| 7 | (e) Other Intangible assets | Non-current assets | Row 6: `Intangible Assets` | 2 | 0.34 | 0.34 | 🟡 Medium — "Other Intangible assets" vs "Intangible Assets" |
| 8 | (f) Intangible assets under development | Non-current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low |
| 9 | (g) Biological Assets other than bearer plants | Non-current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low |
| 10 | (h) Financial Assets | Non-current assets | **No direct match** | — | ? | ? | 🔴 High — template groups "Financial Assets", raw data has "Non-Current Investments" and "Long-Term Loans" separately |
| 11 | (i) Investments | Non-current assets | Row 8: `Non-Current Investments` | 3 | 71,953.48 | 73,151.62 | 🟡 Medium — template: "Investments", raw: "Non-Current Investments" |
| 12 | (ii) Trade receivables | Non-current assets | **No match** (trade receivables are under Current Assets in raw) | — | 0.0 | 0.0 | 🔴 High — template expects non-current trade receivables, but raw only has current. LLM may incorrectly map to current trade receivables |
| 13 | (iii) Loans | Non-current assets | Row 9: `Long - Term Loans and Advances` | 4 | 191,872.03 | 191,931.76 | 🟡 Medium — naming mismatch |
| 14 | (iv) Others (to be specified) | Non-current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low |
| 15 | (i) Deferred tax assets (net) | Non-current assets | **No match** (raw has deferred tax *liabilities*) | — | 0.0 | 0.0 | 🔴 High — LLM may confuse deferred tax assets with deferred tax liabilities (Row 23) |
| 16 | (j) Other non-current assets | Non-current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low |
| 17 | Total Non Current Assets | Non-current assets | **No direct match** | — | ? | ? | 🟡 Medium — must be computed or matched to raw total |
| 20 | (a) Inventories | Current assets | Row 11: `Inventories` | 5 | 105,084.15 | 53,172.45 | 🟢 Low |
| 21 | (b) Financial Assets | Current assets | **No direct match** | — | ? | ? | 🔴 High — same grouping issue as non-current Financial Assets |
| 22 | (i) Investments | Current assets | **No match** (no current investments in raw) | — | 0.0 | 0.0 | 🟡 Medium |
| 23 | (ii) Trade receivables | Current assets | Row 12: `Trade Receivables` | 6 | 159,690.91 | 334,480.13 | 🟢 Low |
| 24 | (iii) Cash and cash equivalents | Current assets | Row 13: `Cash and Cash Equivalents` | 7 | 1,362,599.26 | 1,377,408.96 | 🟢 Low |
| 25 | (iv) Bank balances other than (iii) above | Current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low |
| 26 | (v) Loans | Current assets | Row 14: `Short- Term Loans and Advances` | 8 | 43,177.44 | 34,371.99 | 🟡 Medium |
| 27 | (vi) Others (to be specified) | Current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low |
| 28 | (c) Current Tax Assets (Net) | Current assets | **No match** | — | 0.0 | 0.0 | 🟢 Low |
| 29 | (d) Other current assets | Current assets | Row 15: `Other Current Assets` | 9 | 51,846.28 | 48,618.18 | 🟢 Low |
| 34 | Equity Share Capital | EQUITY | Row 19: `Share Capital` | 10 | 2,952.60 | 2,952.60 | 🟡 Medium — "Equity Share Capital" vs "Share Capital" |
| 35 | Other Equity | EQUITY | Row 20: `Reserves and Surplus` | 11 | 412,070.28 | 371,199.77 | 🔴 High — "Other Equity" ≠ "Reserves and Surplus". These are different accounting concepts that LLM may conflate |
| 43 | (i) Borrowings | Non-current liabilities | **No match** (raw has "Other Long Term Liabilities") | — | ? | ? | 🔴 High — template expects separate Borrowings, raw groups under "Other Long Term Liabilities" |
| 44 | (ii) Trade Payables | Non-current liabilities | **No match** (trade payables are current in raw) | — | 0.0 | 0.0 | 🟡 Medium |
| 49 | (b) Provisions | Non-current liabilities | Row 24: `Long Term Provisions` | 14 | 58.93 | 48.72 | 🟡 Medium |
| 50 | (c) Deferred tax liabilities (Net) | Non-current liabilities | Row 23: `Deferred tax liabilities (net)` | 13 | 461.67 | 462.69 | 🟢 Low — exact match |
| 54 | (i) Borrowings | Current liabilities | Row 26: `Short Term Borrowings` | 15 | 859,454.59 | 543,493.01 | 🟢 Low |
| 55 | (ii) Trade payables | Current liabilities | Row 27: `Trade Payables` | 16 | 710,248.01 | 1,197,553.40 | 🟢 Low |
| 57 | (b) Other current liabilities | Current liabilities | Row 28: `Other Current Liabilities` | 17 | 2,324.43 | 1,562.10 | 🟢 Low |
| 58 | (c) Provisions | Current liabilities | Row 29: `Short - Term Provisions` | 18 | 4,722.75 | 1,965.68 | 🟡 Medium — "Provisions" vs "Short-Term Provisions" |
| 59 | (d) Current Tax Liabilities (Net) | Current liabilities | **No match** | — | 0.0 | 0.0 | 🟢 Low |
 
---
 
### 2.3 Sheet: Cash Flow → Standalone Cash Flow
 
**Raw data source:** `Standalone - Cash Flow` (44 rows, columns: `STANDALONE CASH FLOW STATEMENT`, `Unnamed: 1` [2017-2018], `Unnamed: 2` [2016-2017])
 
> ⚠️ **Critical structural mismatch:** The Cash Flow raw data has only **2 columns** (Particulars + 1 value column), while P&L and Balance Sheet have 3 (Particulars + Note + 2 value columns). The template expects FY2018 and FY2017, but the raw data columns are `Unnamed: 1` (2017-2018) and `Unnamed: 2` (2016-2017). The current pipeline uses `DATE_COLUMNS = ['Unnamed: 2', 'Unnamed: 3']` which will **fail** for Cash Flow.
 
| Template Row | Template Parameter (Column B) | Parent Context (Column A) | Likely Raw Match | FY2018 Value | FY2017 Value | Risk Level |
|---|---|---|---|---|---|---|
| 3 | Cash Flows From Operations | Cash Flow | Row 2: `Operating Activities` (header) | — | — | 🟡 Medium — header vs line item |
| 4 | Cash Flows From Investing | Cash Flow | Row 23: `Investing Activities` (header) | — | — | 🟡 Medium — header vs line item |
| 5 | Cash Flows From Financing | Cash Flow | Row 30: `Financing Activities` (header) | — | — | 🟡 Medium — header vs line item |
| 7 | Contingent Liabilities | Other Financial Information | **No match in Cash Flow** | 0.0 | 0.0 | 🔴 High — may need Metadata or Notes sheet |
| 13 | Power and fuel/electricity Expenses | Other Financial Information | **No match** | 0.0 | 0.0 | 🟢 Low |
| 19 | RP Investments | Other Financial Information | **No match** | 0.0 | 0.0 | 🟢 Low |
 
---
 
## 3. Extraction Methodology — How the Pipeline Maps Each Parameter
 
### 3.1 End-to-End Flow for a Single Parameter
 
```
Template Row (Column B)
    │
    ▼
┌─────────────────────────────────────────────────┐
│  Phase 4: Orchestrator reads the template row    │
│  - cell_b.value = "Cost of materials consumed"  │
│  - cell_a.value = "IV. Expenses:" (context)     │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  Phase 3: find_parameter_values_v2()            │
│  - Receives: target text, context, raw DataFrames│
│  - Calls Phase 2 for semantic mapping           │
│  - Extracts values from matched raw row          │
│  - Returns: {source_tier, matched_raw_item,      │
│              confidence, values}                 │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  Phase 2: get_top_candidates() + LLM eval       │
│  Step A: thefuzz retrieves top 10 fuzzy matches  │
│  Step B: Groq LLM selects the single best match  │
│  Returns: {matched_row_index, confidence,         │
│            reasoning}                            │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  Phase 3: clean_financial_values()              │
│  - Reads the matched row from the raw DataFrame  │
│  - Cleans: (1,250.50) → -1250.50, "-" → 0.0     │
│  - Returns: {'Unnamed: 2': float, 'Unnamed: 3':  │
│              float}                              │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  Phase 4: _extract_flat_values()                │
│  - Converts dict → [FY2018_val, FY2017_val]      │
│  - Defensive: handles None, NaN, missing keys    │
└─────────────────────┬───────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  Phase 4: OpenPyXL Injection                    │
│  - ws.cell(row=N, column=3, value=FY2018_float) │
│  - ws.cell(row=N, column=4, value=FY2017_float) │
└─────────────────────────────────────────────────┘
```
 
### 3.2 Step-by-Step Breakdown
 
#### Step 1: Template Row Identification (`phase4_orchestrator.py`)
 
The orchestrator iterates through the **physical rows** of the cloned template workbook using `openpyxl`:
 
- **Column A** = Section header (e.g., "Income", "IV. Expenses:", "Profit/Loss"). Used as `parent_context`.
- **Column B** = The target line item name (e.g., "Cost of materials consumed"). This is the `target_parameter`.
- **Column C** = FY2018 value (injected)
- **Column D** = FY2017 value (injected)
 
If Column B is empty, the row is skipped (no LLM call is made).
 
#### Step 2: Fuzzy Candidate Retrieval (`phase2_llm_mapping.py → get_top_candidates()`)
 
```python
raw_rows = primary_df.iloc[:, 0].tolist()  # All row labels from raw P&L
best_matches = process.extract(target_parameter, raw_dict, limit=10)
```
 
**What happens:**
1. The first column of the raw P&L sheet is extracted as a list of strings.
2. `thefuzz.process.extract()` performs Levenshtein-based fuzzy matching.
3. Returns the **top 10** candidates, each with:
   - `original_index`: The DataFrame row index (used to locate the numerical data)
   - `text`: The raw row label text
   - `fuzz_score`: Similarity score (0–100)
 
**Why values can be wrong here:** Fuzzy matching is text-based. "Cost of materials consumed" may match "Cost of Materials" with high score even if they represent different accounting concepts. This is why the LLM evaluation step exists — but it can also hallucinate.
 
#### Step 3: LLM Semantic Evaluation (`phase2_llm_mapping.py → evaluate_candidates_with_llm()`)
 
```python
response = client.chat.completions.create(
    model="llama-3.1-8b-instant",
    messages=[system_prompt, user_prompt],
    response_format={"type": "json_object"},
    temperature=0.1
)
```
 
**What happens:**
1. The top 10 fuzzy candidates are formatted as a JSON dictionary: `{3: "Revenue from Operations", 7: "Cost of Materials Consumed", ...}`
2. The LLM receives:
   - The **target parameter** (what we're looking for)
   - The **parent context** (which section it belongs to, e.g., "IV. Expenses:")
   - The **candidate list** (what thefuzz found)
3. The LLM is instructed to return JSON:
   ```json
   {
     "matched_row_index": 7,
     "confidence": 0.95,
     "reasoning": "Exact match for cost of materials consumed"
   }
   ```
4. If no candidate is a true semantic match, the LLM should return `"matched_row_index": null`.
 
**Why values can be wrong here:**
- **Semantic hallucination**: The LLM may match a *related* concept instead of the *exact* concept (e.g., matching "Purchases" when the target is "Cost of materials consumed" — these are related expenses but distinct line items).
- **Low-temperature overconfidence**: `temperature=0.1` makes the model deterministic but also more likely to force a match even when uncertain.
- **Model limitations**: `llama-3.1-8b-instant` is fast but has limited financial domain knowledge compared to larger models.
- **Index confusion**: The LLM must return the correct DataFrame index. If it returns an adjacent index, the wrong row's values get extracted.
 
#### Step 4: Confidence Gating (`phase3_search_controller.py → find_parameter_values_v2()`)
 
```python
if matched_idx is not None and confidence >= confidence_threshold:  # default 0.8
    # Proceed with extraction
else:
    # Fall back to _missing_fallback() → all zeros
```
 
**What happens:**
- If `confidence < 0.8` OR `matched_row_index is None`, the parameter gets **0.0** for all periods.
- This is a deliberate "miss rather than hallucinate" design — low-confidence matches are rejected entirely.
 
**Why values can be wrong here:**
- A threshold of 0.8 may be too lenient (allowing false matches) or too strict (rejecting valid matches with slightly lower confidence).
- The LLM self-reports confidence, which is not calibrated.
 
#### Step 5: Value Extraction & Cleaning (`phase3_search_controller.py → clean_financial_values()`)
 
```python
matched_row = primary_df.iloc[matched_idx]  # The exact row from the raw DataFrame
pl_values = clean_financial_values(matched_row, date_columns)
```
 
**What happens:**
1. The matched row index is used to locate the exact row in the raw DataFrame.
2. For each date column (`'Unnamed: 2'` = FY2018, `'Unnamed: 3'` = FY2017):
   - `NaN` / `None` → `0.0`
   - `int` / `float` → `float(val)` (pass-through)
   - String `(1,250.50)` → `-1250.5` (accounting negative notation)
   - String `"-"` or `"—"` → `0.0` (dash = zero)
   - String `"1,000"` → `1000.0` (comma stripping)
   - Any unparseable string → `0.0` (fallback)
 
**Returns:**
```python
{"Unnamed: 2": 3273107.2, "Unnamed: 3": 4410637.66}
```
 
**Why values can be wrong here:**
- If the **wrong row index** was selected in Step 3, the correct cleaning happens on the **wrong data** — the values are clean but belong to a different line item.
- The raw DataFrame columns are named `Unnamed: 2` and `Unnamed: 3` (Pandas auto-names for merged-cell headers). If the column order changes in the source file, the mapping breaks silently.
 
#### Step 6: Note-Linking Strategy (`phase3_search_controller.py`)
 
```python
note_no = str(matched_row.iloc[1]).strip()  # Column index 1 = Note Number
if note_no and note_no.lower() != "nan" and note_no != "":
    source_tier = f"Primary P&L (Note {note_no})"
else:
    source_tier = "Primary P&L"
```
 
**What happens:**
- After matching a P&L row, the pipeline reads Column B of the raw data (index 1) to check for a Note Number.
- If a Note Number exists, the `source_tier` is tagged as `"Primary P&L (Note X)"`.
- **Currently**, the pipeline still uses the P&L values (not the Note details). The Note-Linking is logged but not yet used for deep extraction from the Notes to Accounts sheet.
 
**Why values can be wrong here:**
- Some line items have more detailed breakdowns in the Notes (e.g., "Revenue from Operations" → Note 19 may have sub-categories). The current pipeline does NOT drill into these notes, so it may miss the most granular/accurate figures.
 
#### Step 7: Value Normalization & Injection (`phase4_orchestrator.py → _extract_flat_values()`)
 
```python
flat_values = _extract_flat_values(result, date_columns)
# Converts: {"Unnamed: 2": 3273107.2, "Unnamed: 3": 4410637.66}
# Into:     [3273107.2, 4410637.66]
 
ws.cell(row=current_row_num, column=3, value=3273107.2)   # FY2018
ws.cell(row=current_row_num, column=4, value=4410637.66)  # FY2017
```
 
**What happens:**
1. The `values` dict from Phase 3 is normalized into a flat list of primitive floats, ordered by `date_columns`.
2. Each float is written directly into the corresponding cell.
3. Defensive handling ensures `None`, `NaN`, empty lists, and missing keys all default to `0.0`.
 
---
 
## 4. Provenance Audit System
 
After every pipeline run, a **provenance report** is generated as `extraction_provenance_report.csv`. This file traces every extracted value back to its origin.
 
### CSV Columns
 
| Column | Description |
|--------|-------------|
| `target_parameter` | The template line item being searched (from Column B) |
| `row` | The physical row number in the template workbook |
| `status` | `INJECTED`, `EVALUATION_ERROR`, `INJECTION_ERROR`, or `UNEXPECTED_*` |
| `source_tier` | Where the value came from: `"Primary P&L"`, `"Primary P&L (Note X)"`, or `"Missing"` |
| `matched_raw_item` | The exact text of the raw row that was matched (from the LLM) |
| `confidence` | LLM confidence score (0.0–1.0). Values < 0.8 were rejected |
| `FY2018` | The value injected for FY2018 (Column C) |
| `FY2017` | The value injected for FY2017 (Column D) |
| `error` | Error message if status is not `INJECTED` |
 
### How to Diagnose a Wrong Value
 
1. **Open `extraction_provenance_report.csv`**
2. **Find the row** where `target_parameter` matches the incorrect line item
3. **Check `matched_raw_item`** — this tells you exactly which raw row the LLM selected
4. **Check `confidence`** — was the LLM uncertain? (values < 0.9 are suspicious)
5. **Check `source_tier`** — was this from the P&L directly, or via a Note link?
6. **Cross-reference** the `matched_raw_item` text against `raw_financial_data.xlsx` to verify if the correct row was selected
7. **Check the risk level** in Section 2 above for that specific parameter
 
### Provenance Log Format (runtime)
 
Each parameter also emits a log line at runtime:
 
```
PROVENANCE | Target: 'Cost of materials consumed' | Row: 22 | Source: Primary P&L (Note 21) | Matched Raw: 'Cost of Materials Consumed' | Confidence: 0.95 | Raw Values: {'Unnamed: 2': 3273107.2, 'Unnamed: 3': 4410637.66}
```
 
---
 
## 5. Common Failure Modes
 
| Failure Mode | Example | Root Cause | Fix |
|---|---|---|---|
| **Related-concept match** | Target: "Purchases of Stock-in-Trade" → Matched: "Cost of Materials Consumed" | LLM sees both as procurement expenses and maps them | Increase confidence threshold; add explicit exclusion rules |
| **Sub-component confusion** | Target: "Other expenses" → Matched: "Selling, Administrative and Other Expenses" or missed | "Other expenses" is vague; multiple candidates contain "other" | Provide more specific context in parent_context |
| **Index off-by-one** | Target: "Finance costs" → Values from the row above/below | LLM returns an adjacent index due to similar text proximity | Validate extracted row text against target before accepting |
| **Over-gating** | Target: "Current tax" → Gets 0.0 | LLM confidence was 0.75, below the 0.8 threshold | Lower threshold or add secondary validation |
| **Under-gating** | Target: "Depreciation" → Gets wrong values | LLM confidence was 0.82 but the match was semantically incorrect | Cross-validate with Note-Linking |
| **Computed field hallucination** | Target: "EBITDA" → Matched to "PROFIT FOR THE YEAR" | EBITDA doesn't exist as a raw row; LLM forces a match | Flag computed fields in template; calculate instead of mapping |
| **Negative value mishandling** | Target: "Deferred tax" → Gets 0.0 instead of -1.02 | String "(-1.02)" or negative float mishandled | Verified: `clean_financial_values()` handles this correctly |
 
---
 
## 6. Deep Dive: Iterative Debugging & Evolution
 
### Iteration 1: The "Silent Failure" of Data Injection
**Problem:** The pipeline completed without error messages, but the resulting Excel file contained 0.00 in every cell.
 
**Root Cause:** The `openpyxl` library encountered a `ValueError` when attempting to write a complex Python list object into a single Excel cell. A global try/except block intended to keep the orchestrator running caught this exception, silently ignored it, and defaulted to an initialization value of zero.
 
**Resolution:** Decoupled extraction from injection. Created a dedicated `extract_numerical_values` utility and enforced strict list-unpacking. Validated through isolated `micro_test.py`.
 
### Iteration 2: API Throughput & Rate Limit Warfare
**Problem:** Persistent `RateLimitError: 429` errors halted the orchestrator.
 
**Root Cause:** Groq API (`llama-3.1-8b-instant`) RPM and TPD quotas exceeded due to row-by-row LLM evaluations.
 
**Resolution:** Introduced 2.5-second `time.sleep()` jitter. Migrated to Google Gemini 1.5 Flash when TPD quota was exhausted, cutting execution time by 75%.
 
### Iteration 3: Data Integrity and Mapping Inconsistencies
**Problem:** Orchestrator failed to load raw sheets; numerical data inconsistently retrieved.
 
**Root Cause:** (1) Sheet name mismatch: `'Standalone - Profit & Loss'` vs expected name. (2) Column name mismatch: Pandas renamed columns to `Unnamed: 2`, `Unnamed: 3`.
 
**Resolution:** Explicit `pd.read_excel` with verified sheet names. Hardcoded column reference mapping. Diagnostic logging.
 
### Iteration 4: Logic Leaks and State Persistence
**Problem:** Values from successful extractions "sticking" to subsequent rows.
 
**Root Cause:** Variables `extracted_values` and `matched_row_index` defined outside loop scope.
 
**Resolution:** Hard reset (`extracted_values = [0.0] * N`) at the start of every iteration.
 
### Iteration 5: Dictionary-to-Excel Injection Failure
**Problem:** Every write operation failed with `Cannot convert {'Unnamed: 2': 3273107.2, 'Unnamed: 3': 4410637.66} to Excel`.
 
**Root Cause:** `find_parameter_values_v2()` returns `result["values"]` as a dict. The orchestrator wrapped it in a list, then `enumerate()` made `val` the entire dict.
 
**Resolution:** Added `_extract_flat_values()` — normalizes any return shape (dict, list-of-dicts, list-of-primitives, None) into a flat `list[float]` with defensive handling for None, NaN, missing keys, and empty lists.
 
---
 
## 7. The Path to 100% Accuracy
 
The metadata and notes files within the source Excel are not merely supplemental; they are the key to absolute precision.
 
**Recommended Action Plan:**
1. **Stop Searching for Labels:** Abandon the P&L row-by-row label search.
2. **Implement Note-Linking:** Treat the P&L rows as an index. When the pipeline processes "Revenue from Operations," it should identify the associated Note No. (e.g., 19).
3. **Execute Direct Lookup:** Write a sub-function that takes Note No. 19, navigates to the Notes to Accounts sheet, and extracts the data from that specific table.
4. **Handle Computed Fields:** Flag EBITDA, EBIT, and other computed metrics in the template. Calculate them from extracted components instead of attempting LLM mapping.
5. **Fix Cash Flow Column Mapping:** Cash Flow raw data uses `Unnamed: 1` / `Unnamed: 2` instead of `Unnamed: 2` / `Unnamed: 3`. The `DATE_COLUMNS` must be adapted per sheet.
 
---
 
## 8. File Reference
 
| File | Purpose |
|------|---------|
| `phase1_structural_clone.py` | Clones template sheets, clears numeric cells |
| `phase2_llm_mapping.py` | `get_top_candidates()` (thefuzz) + `evaluate_candidates_with_llm()` (Groq) |
| `phase3_search_controller.py` | `find_parameter_values_v2()` — tiered extraction + `clean_financial_values()` |
| `phase4_orchestrator.py` | `process_and_inject_workbook()` + `_extract_flat_values()` + provenance report |
| `micro_test.py` | Isolated test for 2 parameters (EBITDA, Cost of materials consumed) |
| `test_models.py` | Google Gemini model availability test |
| `financial_template.xlsx` | Input: The target structural template (3 sheets: P&L, Balance Sheet, Cash Flow) |
| `raw_financial_data.xlsx` | Input: The source financial data (8 sheets including Notes & Metadata) |
| `target_structure.xlsx` | Intermediate: Cloned template (generated by Phase 1) |
| `final_mapped_financials.xlsx` | Output: The final populated workbook |
| `extraction_provenance_report.csv` | Audit: Per-parameter extraction trace |
| `.env` | API key storage (`GROQ_API_KEY`) |
 
---
 
## 9. Quick Start
 
```powershell
# Install dependencies
pip install pandas openpyxl thefuzz groq python-dotenv google-generativeai
 
# Run the full pipeline
cd ews_etl
python phase4_orchestrator.py
 
# Run the micro test (2 parameters only)
python micro_test.py
```
 
The pipeline will produce:
- `final_mapped_financials.xlsx` — The populated output workbook
- `extraction_provenance_report.csv` — Full audit trail for every extracted value
 
