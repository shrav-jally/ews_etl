import openpyxl

def build_target_structure(template_path: str, output_path: str):
    """
    Loads the template Excel file, clones the structural layout of the 3 core sheets 
    into 6 properly named sheets, and clears out any data values while preserving styles, 
    widths, and row labels.
    """
    print(f"Loading template from '{template_path}'...")
    
    try:
        wb = openpyxl.load_workbook(template_path)
    except FileNotFoundError:
        print(f"Error: '{template_path}' not found. Please ensure the file exists.")
        return

    # Define our source-to-target mapping
    sheet_mapping = {
        'Balance Sheet': ['Standalone Balance Sheet', 'Consolidated Balance Sheet'],
        'P&L': ['Standalone Profit and Loss', 'Consolidated Profit and Loss'],
        'Cash Flow': ['Standalone Cash Flow', 'Consolidated Cash Flow']
    }
    
    created_sheets = []
    
    # Clone the sheets
    for source_name, target_names in sheet_mapping.items():
        if source_name not in wb.sheetnames:
            print(f"⚠️ Warning: Source sheet '{source_name}' not found in the template. Skipping.")
            continue
            
        source_sheet = wb[source_name]
        
        for target_name in target_names:
            print(f"Cloning structure: '{source_name}' -> '{target_name}'...")
            
            # Using copy_worksheet is the most robust way in openpyxl to duplicate a sheet
            # It perfectly preserves column widths, row heights, merged cells, fonts, and borders.
            new_sheet = wb.copy_worksheet(source_sheet)
            new_sheet.title = target_name
            created_sheets.append(target_name)
            
            # Clear data/values in columns C and onwards (Min col 3). 
            # We assume Columns A and B contain row labels and hierarchy prefixes.
            for row in new_sheet.iter_rows(min_col=3):
                for cell in row:
                    # We check if the cell contains a numeric value. 
                    # If it's a string, we leave it alone (it might be a column header like a year or "FY23").
                    # If it's a number, it's financial data, so we initialize it to 0 or empty.
                    if isinstance(cell.value, (int, float)):
                        cell.value = None
                        
    # Clean up: Remove the original source sheets so only our 6 targets remain
    for source_name in sheet_mapping.keys():
        if source_name in wb.sheetnames:
            del wb[source_name]
            
    # Also remove any default empty sheets like 'Sheet' or 'Sheet1'
    for name in wb.sheetnames:
        if name not in created_sheets:
            del wb[name]
            
    # Save the newly constructed target workbook
    wb.save(output_path)
    print(f"\n[SUCCESS] Successfully generated target structure at '{output_path}'")
    print(f"Total target sheets created: {len(created_sheets)}")

if __name__ == "__main__":
    # Define file paths
    TEMPLATE_FILE = "template.xlsx"
    TARGET_OUTPUT_FILE = "target_structure.xlsx"
    
    build_target_structure(TEMPLATE_FILE, TARGET_OUTPUT_FILE)
