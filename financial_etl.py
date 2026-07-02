import pandas as pd
import openpyxl
from thefuzz import process

def process_raw_data(raw_file_path: str) -> dict:
    """
    Ingests a raw data file (Excel) with multiple sheets.
    Cleans it by dropping all-NaN rows and filling NaN in numerical/date columns with 0.
    """
    raw_data = pd.read_excel(raw_file_path, sheet_name=None)
    
    cleaned_data = {}
    for sheet_name, df in raw_data.items():
        df_cleaned = df.dropna(how='all').copy()
        num_date_cols = df_cleaned.select_dtypes(include=['number', 'datetime']).columns
        
        for col in num_date_cols:
            # If pandas parsed the column as datetime, filling with 0 throws a TypeError.
            # We convert it to 'object' first to safely insert the integer 0.
            if pd.api.types.is_datetime64_any_dtype(df_cleaned[col]):
                df_cleaned[col] = df_cleaned[col].astype(object)
            df_cleaned[col] = df_cleaned[col].fillna(0)
        
        cleaned_data[sheet_name] = df_cleaned
        
    return cleaned_data

def process_template(template_file_path: str) -> list:
    """
    Ingests a standard template file and extracts row values from the first column.
    """
    template_df = pd.read_excel(template_file_path, usecols=[0])
    target_categories = template_df.iloc[:, 0].dropna().tolist()
    return target_categories

def map_category(raw_string: str, target_categories: list, threshold: int = 80) -> str:
    """
    Maps a raw financial line item to a Target Category using fuzzy matching and fallbacks.
    """
    if pd.isna(raw_string):
        return "Uncategorized"
    
    raw_str_lower = str(raw_string).lower()
    
    fallback_dict = {
        ("property", "plant"): "Tangible Assets",
        ("cash", "equivalent"): "Cash and Cash Equivalents",
        ("inventory",): "Inventories",
        ("debt", "long"): "Long-Term Debt"
    }
    
    for keywords, target in fallback_dict.items():
        if all(kw in raw_str_lower for kw in keywords):
            return target
            
    match, score = process.extractOne(str(raw_string), target_categories)
    
    if score >= threshold:
        return match
    else:
        return "Uncategorized"

def apply_mapping(cleaned_data: dict, target_categories: list) -> dict:
    """
    Applies the mapping function to the first column of every DataFrame.
    """
    mapped_data = {}
    for sheet_name, df in cleaned_data.items():
        first_col_name = df.columns[0]
        
        df['Mapped_Category'] = df[first_col_name].apply(
            lambda x: map_category(x, target_categories)
        )
        mapped_data[sheet_name] = df
        
    return mapped_data

def aggregate_data(mapped_data: dict) -> tuple:
    """
    Groups the data by Mapped_Category, sums the financial numbers,
    and filters out Uncategorized items.
    """
    aggregated_data = {}
    uncategorized_logs = {}
    
    for sheet_name, df in mapped_data.items():
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        
        is_uncategorized = df['Mapped_Category'] == 'Uncategorized'
        uncategorized_logs[sheet_name] = df[is_uncategorized].copy()
        
        main_df = df[~is_uncategorized].copy()
        
        if not main_df.empty:
            agg_df = main_df.groupby('Mapped_Category')[numeric_cols].sum().reset_index()
        else:
            agg_df = pd.DataFrame(columns=['Mapped_Category'] + numeric_cols)
            
        aggregated_data[sheet_name] = agg_df
        
    return aggregated_data, uncategorized_logs

def load_and_format_data(aggregated_data: dict, target_categories: list, output_file_path: str):
    """
    Formats the aggregated data to match the target categories exactly and 
    writes it to a new Excel file.
    """
    # Create a base dataframe with the target categories in the exact order
    base_df = pd.DataFrame({'Mapped_Category': target_categories})
    
    with pd.ExcelWriter(output_file_path, engine='openpyxl') as writer:
        for sheet_name, df in aggregated_data.items():
            # Merge base_df with our aggregated df (left join)
            # This ensures we keep all Target Categories in their exact original order
            final_df = pd.merge(base_df, df, on='Mapped_Category', how='left')
            
            # Fill NaN values (which appear for Target Categories that had no matched data) with 0
            final_df = final_df.fillna(0)
            
            # Write to Excel sheet
            final_df.to_excel(writer, sheet_name=sheet_name, index=False)

def run_phase_1(raw_file_path: str, template_file_path: str):
    print("Starting Phase 1: Extraction & Setup...")
    raw_sheets = process_raw_data(raw_file_path)
    target_categories = process_template(template_file_path)
    print("✅ Phase 1: Completed Successfully!")
    return raw_sheets, target_categories

def run_phase_2(cleaned_data: dict, target_categories: list):
    print("\nStarting Phase 2: Transformation (Mapping)...")
    mapped_data = apply_mapping(cleaned_data, target_categories)
    print("✅ Phase 2: Completed Successfully!")
    return mapped_data

def run_phase_3(mapped_data: dict):
    print("\nStarting Phase 3: Aggregation...")
    aggregated_data, uncategorized_logs = aggregate_data(mapped_data)
    print("✅ Phase 3: Completed Successfully!")
    return aggregated_data, uncategorized_logs

def run_phase_4(aggregated_data: dict, target_categories: list, output_file_path: str):
    print("\nStarting Phase 4: Loading...")
    load_and_format_data(aggregated_data, target_categories, output_file_path)
    print(f"✅ Phase 4: Completed Successfully! Data saved to {output_file_path}")

if __name__ == "__main__":
    # Define file paths
    raw_file_path = "raw_financial_data.xlsx"
    template_file_path = "financial_template.xlsx"
    output_file_path = "final_financial_report.xlsx"
    
    print("========================================")
    print("   Starting Financial ETL Pipeline")
    print("========================================")
    
    # Phase 1: Extraction
    cleaned_data, target_categories = run_phase_1(raw_file_path, template_file_path)
    
    # Phase 2: Transformation (Mapping)
    mapped_data = run_phase_2(cleaned_data, target_categories)
    
    # Phase 3: Aggregation
    aggregated_data, uncategorized_logs = run_phase_3(mapped_data)
    
    # Phase 4: Loading
    run_phase_4(aggregated_data, target_categories, output_file_path)
    
    print("\n========================================")
    print("   Pipeline Execution Finished!")
    print("========================================")
