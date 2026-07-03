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
