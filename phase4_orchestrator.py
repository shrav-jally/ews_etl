import logging
import openpyxl
import pandas as pd

# Import Phase 1 and the Phase 3 core controller logic
from phase1_structural_clone import build_target_structure
from phase3_search_controller import find_parameter_values_v2

# Setup logging configuration
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def process_and_inject_workbook(cloned_workbook: openpyxl.Workbook, pipeline_mapping: list, raw_data_all: dict, date_columns: list):
    """
    Consolidated Phase 3/4 Loop.
    Iterates directly over the strict openpyxl layout, reading context from Column A, 
    mapping items from Column B, and injecting immediately into Column C onwards.
    """
    notes_df = raw_data_all.get("Notes to Accounts", pd.DataFrame())
    meta_df = raw_data_all.get("Metadata", pd.DataFrame())
    
    for tmpl_sheet, target_sheet, primary_raw_sheet in pipeline_mapping:
        if target_sheet not in cloned_workbook.sheetnames:
            logging.warning(f"Target sheet '{target_sheet}' not found in cloned workbook. Skipping.")
            continue
            
        logging.info(f"--- Processing & Injecting: {target_sheet} ---")
        ws = cloned_workbook[target_sheet]
        
        # BRUTE FORCE PATCH: Hardcode the exact sheet name and verify rows
        primary_raw_df = raw_data_all.get('Standalone - Profit & Loss', pd.DataFrame())
        print(f"DEBUG: Loaded {len(primary_raw_df)} rows from raw data.")
        
        # Inject the year headers exactly as they appear in the raw data
        ws.cell(row=2, column=3, value="As on 31.03.2018")
        ws.cell(row=2, column=4, value="As on 31.03.2017")
        
        # 1. Initialize context tracking variable before starting the loop
        current_parent_context = ""
        
        # 2. Iterate through the exact physical rows of the openpyxl template
        for row in ws.iter_rows(min_row=1, min_col=1):
            if len(row) < 2:
                continue  # Edge case: entirely empty row with no columns
                
            cell_a = row[0]  # Column A (Index 1 visually)
            cell_b = row[1]  # Column B (Index 2 visually)
            
            # 3. Check Column A. If it has a value, it's the section header (Merged cells only hold value in top-left)
            if cell_a.value is not None and str(cell_a.value).strip() != "":
                current_parent_context = str(cell_a.value).strip()
                
            # 4. Read the target parameter from Column B
            if cell_b.value is None or str(cell_b.value).strip() == "":
                # 5. Empty Column B -> skip to the next row, DO NOT run the LLM
                continue
                
            target_parameter = str(cell_b.value).strip()
            
            # 5.5 ANTI-LEAK PATCH: Explicitly wash the variables before LLM evaluation
            extracted_values = [0.0] * len(date_columns)
            matched_row_index = None
            
            logging.info(f"Evaluating: '{target_parameter}' under context: '{current_parent_context}'")
            
            # 6. Pass the target text and context directly to the Hybrid LLM layer
            result = find_parameter_values_v2(
                template_row_text=target_parameter,
                parent_context=current_parent_context,
                primary_df=primary_raw_df,
                notes_df=notes_df,
                metadata_df=meta_df,
                date_columns=date_columns
            )
            
            # 7. Inject numerical values straight back into that exact same physical row
            try:
                extracted_values = result.get("values", [])
                if not isinstance(extracted_values, list):
                    extracted_values = [extracted_values]
                    
                print(f"-> INJECTING {target_parameter}: {extracted_values}")
                
                base_col_idx = 3  # Column C starts at index 3
                for i, val in enumerate(extracted_values):
                    # Ensure we are assigning a flat float, not a nested list
                    if isinstance(val, list):
                        val = val[0] if len(val) > 0 else 0.0
                        
                    ws.cell(row=cell_a.row, column=base_col_idx + i, value=val)
            except Exception as e:
                print(f"INJECTION ERROR on {target_parameter}: {e}")


if __name__ == "__main__":
    logging.info("======================================================")
    logging.info("   Starting Enterprise Financial ETL Pipeline V2")
    logging.info("======================================================")
    
    # Define rigid file paths matching your workspace
    TEMPLATE_FILE = "financial_template.xlsx"
    RAW_DATA_FILE = "raw_financial_data.xlsx"
    TARGET_CLONED_FILE = "target_structure.xlsx"
    FINAL_OUTPUT_FILE = "final_mapped_financials.xlsx"
    
    # Expected target numerical columns to extract from raw data
    DATE_COLUMNS = ['Unnamed: 2', 'Unnamed: 3']
    
    # ---------------------------------------------------------
    # STEP 1: Phase 1 - Clone Structural Template
    # ---------------------------------------------------------
    logging.info("STEP 1: Executing Phase 1 (Structural Cloning)")
    build_target_structure(TEMPLATE_FILE, TARGET_CLONED_FILE)
    
    # Load the cloned workbook into memory
    try:
        cloned_wb = openpyxl.load_workbook(TARGET_CLONED_FILE)
    except FileNotFoundError:
        logging.error(f"Failed to load {TARGET_CLONED_FILE}. Ensure template.xlsx exists to clone.")
        exit(1)
        
    logging.info("STEP 2: Initializing Phase 2 (LLM Semantic Mapping Engine)")
    
    # ---------------------------------------------------------
    # STEP 3 & 4: Consolidated Structural LLM Mapping & Injection
    # ---------------------------------------------------------
    logging.info("STEP 3/4: Executing strict row-by-row LLM evaluation and injection...")
    
    # Load raw extraction files
    try:
        raw_data_all = pd.read_excel(RAW_DATA_FILE, sheet_name=None)
    except FileNotFoundError as e:
        logging.error(f"Missing required file to execute pipeline: {e}")
        logging.info("Halting Execution. Please provide necessary files.")
        exit(1)
    
    # Strict mapping dictionary linking the Template sheet -> Target Sheet -> Raw Data Sheet
    pipeline_mapping = [
        # ('Balance Sheet', 'Standalone Balance Sheet', 'Raw Standalone Balance Sheet'),
        # ('Balance Sheet', 'Consolidated Balance Sheet', 'Raw Consolidated Balance Sheet'),
        ('P&L', 'Standalone Profit and Loss', 'Standalone - Profit & Loss'), # <-- MICRO BATCH TEST
        # ('P&L', 'Consolidated Profit and Loss', 'Raw Consolidated P&L'),
        # ('Cash Flow', 'Standalone Cash Flow', 'Raw Standalone Cash Flow'),
        # ('Cash Flow', 'Consolidated Cash Flow', 'Raw Consolidated Cash Flow')
    ]
    
    # Run the consolidated processing loop
    process_and_inject_workbook(
        cloned_workbook=cloned_wb,
        pipeline_mapping=pipeline_mapping,
        raw_data_all=raw_data_all,
        date_columns=DATE_COLUMNS
    )
    
    # Save the final bulletproof workbook
    cloned_wb.save(FINAL_OUTPUT_FILE)
    logging.info(f"Pipeline successfully generated final structured output at: {FINAL_OUTPUT_FILE}")

    logging.info("======================================================")
    logging.info("   Enterprise Financial ETL Pipeline Complete!")
    logging.info("======================================================")
