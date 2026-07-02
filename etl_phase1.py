import pandas as pd
from thefuzz import process

def process_raw_data(raw_file_path: str) -> dict:
    """
    Ingests a raw data file (Excel) with multiple sheets.
    Cleans it by dropping all-NaN rows and filling NaN in numerical/date columns with 0.
    """
    # Load all sheets into a dictionary of DataFrames
    raw_data = pd.read_excel(raw_file_path, sheet_name=None)
    
    cleaned_data = {}
    for sheet_name, df in raw_data.items():
        # Drop rows where all values are NaN
        df_cleaned = df.dropna(how='all').copy()
        
        # Identify numerical and date columns
        num_date_cols = df_cleaned.select_dtypes(include=['number', 'datetime']).columns
        
        # Fill NaN values in those columns with 0
        for col in num_date_cols:
            df_cleaned[col] = df_cleaned[col].fillna(0)
        
        cleaned_data[sheet_name] = df_cleaned
        
    return cleaned_data

def process_template(template_file_path: str) -> list:
    """
    Ingests a standard template file and extracts row values from the first column.
    """
    # Read the first column of the template
    template_df = pd.read_excel(template_file_path, usecols=[0])
    
    # Extract values as a list, ignoring any empty rows (NaNs)
    target_categories = template_df.iloc[:, 0].dropna().tolist()
    
    return target_categories

def map_category(raw_string: str, target_categories: list, threshold: int = 80) -> str:
    """
    Maps a raw financial line item to a Target Category using fuzzy matching and fallbacks.
    """
    if pd.isna(raw_string):
        return "Uncategorized"
    
    raw_str_lower = str(raw_string).lower()
    
    # 4: Hardcoded fallback dictionary for common financial terms
    fallback_dict = {
        ("property", "plant"): "Tangible Assets",
        ("cash", "equivalent"): "Cash and Cash Equivalents",
        ("inventory",): "Inventories",
        ("debt", "long"): "Long-Term Debt"
    }
    
    for keywords, target in fallback_dict.items():
        if all(kw in raw_str_lower for kw in keywords):
            return target
            
    # 2: Fuzzy matching using process.extractOne
    match, score = process.extractOne(str(raw_string), target_categories)
    
    # 3: Confidence threshold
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
        # Select numeric columns for aggregation (which contain the financial values)
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        
        # Separate Uncategorized rows
        is_uncategorized = df['Mapped_Category'] == 'Uncategorized'
        uncategorized_df = df[is_uncategorized].copy()
        uncategorized_logs[sheet_name] = uncategorized_df
        
        # Filter out Uncategorized for the main aggregation
        main_df = df[~is_uncategorized].copy()
        
        # Group by Mapped_Category and sum
        # This inherently drops the original raw line item names as they are not grouped or summed
        if not main_df.empty:
            agg_df = main_df.groupby('Mapped_Category')[numeric_cols].sum().reset_index()
        else:
            agg_df = pd.DataFrame(columns=['Mapped_Category'] + numeric_cols)
            
        aggregated_data[sheet_name] = agg_df
        
    return aggregated_data, uncategorized_logs

def run_phase_1(raw_file_path: str, template_file_path: str):
    """Executes Phase 1: Extraction & Setup"""
    print("Starting Phase 1: Extraction & Setup...")
    raw_sheets = process_raw_data(raw_file_path)
    target_categories = process_template(template_file_path)
    
    print("\n✅ Phase 1: Completed Successfully!")
    return raw_sheets, target_categories

def run_phase_2(cleaned_data: dict, target_categories: list):
    """Executes Phase 2: Transformation (Mapping)"""
    print("\nStarting Phase 2: Transformation (Mapping)...")
    mapped_data = apply_mapping(cleaned_data, target_categories)
    
    print("\n✅ Phase 2: Completed Successfully!")
    return mapped_data

def run_phase_3(mapped_data: dict):
    """Executes Phase 3: Aggregation"""
    print("\nStarting Phase 3: Aggregation...")
    aggregated_data, uncategorized_logs = aggregate_data(mapped_data)
    
    print("\n✅ Phase 3: Completed Successfully!")
    for sheet_name in aggregated_data.keys():
        agg_shape = aggregated_data[sheet_name].shape
        uncat_shape = uncategorized_logs[sheet_name].shape
        print(f"  - {sheet_name}: {agg_shape[0]} Aggregated Categories | {uncat_shape[0]} Uncategorized Items Filtered")
        
    return aggregated_data, uncategorized_logs

if __name__ == "__main__":
    # Example usage:
    # raw_file_path = "raw_financial_data.xlsx"
    # template_file_path = "financial_template.xlsx"
    # 
    # cleaned_data, target_categories = run_phase_1(raw_file_path, template_file_path)
    # mapped_data = run_phase_2(cleaned_data, target_categories)
    # aggregated_data, uncategorized_logs = run_phase_3(mapped_data)
    pass
