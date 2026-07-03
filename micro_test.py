import pandas as pd
from phase2_llm_mapping import get_top_candidates, evaluate_candidates_with_llm
from phase3_search_controller import clean_financial_values

def run_micro_test():
    target_parameters = ["EBITDA", "Cost of materials consumed"]
    parent_context = "Profit/Loss"
    
    # 3. Load ONLY the 'Raw Standalone Profit and Loss' sheet
    file_path = "raw_financial_data.xlsx"
    print(f"Loading sheet 'Raw Standalone Profit and Loss' from {file_path}...")
    try:
        raw_df = pd.read_excel(file_path, sheet_name='Standalone - Profit & Loss')
    except Exception as e:
        print(f"Failed to load raw data: {e}")
        return
        
    raw_rows = raw_df.iloc[:, 0].tolist()
    date_columns = raw_df.columns[1:].tolist()
    
    # 4. Run those two target parameters through candidate extraction and LLM evaluation
    for param in target_parameters:
        print(f"\n--- TESTING: {param} ---")
        try:
            # Candidate Extraction
            top_candidates = get_top_candidates(raw_rows, param, top_n=10)
            if not top_candidates:
                print("No candidates found.")
                continue
                
            # LLM Evaluation
            parsed_json_object = evaluate_candidates_with_llm(
                target_parameter=param,
                parent_context=parent_context,
                candidate_rows=top_candidates
            )
            
            print("JSON PARSED DICT:", parsed_json_object)
            
            # 5. Extract values if a match was found
            matched_idx = parsed_json_object.get("matched_row_index")
            if matched_idx is not None:
                matched_row = raw_df.iloc[matched_idx]
                cleaned_values = clean_financial_values(matched_row, date_columns)
                print("FINAL EXTRACTED NUMBERS:", cleaned_values)
            else:
                print("FINAL EXTRACTED NUMBERS: None (LLM returned null index)")
                
        except Exception as e:
            # We already print RAW LLM OUTPUT inside evaluate_candidates_with_llm
            print(f"Test loop caught Exception for '{param}': {e}")

if __name__ == "__main__":
    run_micro_test()
