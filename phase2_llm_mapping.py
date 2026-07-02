import os
import time
import json
import pandas as pd
from thefuzz import process
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

# Load Groq API Key from environment
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY not found. Set it in the .env file.")

def get_top_candidates(raw_sheet: list, target_parameter: str, top_n: int = 10) -> list:
    """
    Uses thefuzz to find and return the top_n rows in the raw sheet that most closely 
    match the target parameter.
    
    Returns a list of dictionaries containing the original index, matched text, and fuzz score.
    """
    # By passing a dictionary to thefuzz, it will return the dictionary key (original index)
    # along with the matched string and score. We filter out NaNs first.
    raw_dict = {i: str(row).strip() for i, row in enumerate(raw_sheet) if pd.notna(row) and str(row).strip() != ""}
    
    # Extract top candidates - returns a list of tuples: (matched_string, score, original_index)
    best_matches = process.extract(str(target_parameter), raw_dict, limit=top_n)
    
    candidates = []
    for match_text, score, original_idx in best_matches:
        candidates.append({
            "original_index": original_idx,
            "text": match_text,
            "fuzz_score": score
        })
        
    return candidates

def evaluate_candidates_with_llm(target_parameter: str, parent_context: str, candidate_rows: list, api_key: str = GROQ_API_KEY) -> dict:
    """
    Evaluates a small list of candidate rows using a Groq LLM to determine the single 
    best financial match based on semantic meaning and accounting principles.
    
    Strictly returns a JSON structure.
    """
    client = Groq(api_key=api_key)
    
    # 4 & 5: System prompt with strict JSON mode instructions and exact schema
    system_prompt = (
        "You are an expert financial auditor. You will be provided with a target financial line item "
        "and its parent section context, along with a list of candidate rows extracted from a raw financial document.\n"
        "Your task is to carefully review the candidates and select the single best matching row that corresponds "
        "semantically and financially to the target parameter. If an item matches financially but has a completely "
        "different name or a PDF typo, map it correctly based on accounting principles.\n\n"
        "If absolutely none of the candidates are a valid match, return null for the index.\n\n"
        "You MUST output your response in valid JSON format matching this exact schema:\n"
        "{\n"
        '  "matched_row_index": <int or null>,\n'
        '  "confidence": <float between 0.0 and 1.0>,\n'
        '  "reasoning": "<string explanation of why you selected this row or why you returned null>"\n'
        "}"
    )
    
    # Format candidates as a clean JSON dictionary for the prompt (e.g. {"0": "Cash", "5": "Investments"})
    candidates_formatted = {
        cand["original_index"]: cand["text"] for cand in candidate_rows
    }
    
    user_prompt = (
        f"Target Parameter: {target_parameter}\n"
        f"Parent Context: {parent_context}\n\n"
        f"Candidate Rows:\n"
        f"{json.dumps(candidates_formatted, indent=2)}\n\n"
        "Evaluate the candidates and provide the JSON mapping."
    )
    
    try:
        # Throttle to guarantee max 24 requests per minute (Groq limit: 30 RPM)
        time.sleep(2.5)
        
        # LLM API Call with FORCE JSON MODE
        chat_completion = client.chat.completions.create(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            model="openai/gpt-oss-120b",
            response_format={"type": "json_object"},
            temperature=0.1
        )
        
        response_content = chat_completion.choices[0].message.content
        parsed_json = json.loads(response_content)
        
        return parsed_json
        
    except Exception as e:
        print(f"Error during Hybrid RAG mapping for '{target_parameter}': {e}")
        return {
            "matched_row_index": None,
            "confidence": 0.0,
            "reasoning": f"API Error: {str(e)}"
        }

if __name__ == "__main__":
    # Test execution for the Hybrid RAG flow
    print("Testing Phase 2: Hybrid RAG LLM Mapping Layer...\n")
    
    mock_raw_sheet = [
        "Empty Header",
        "Unrelated Item A",
        "Unrelated Item B",
        "(ii) Short Term Investments",
        "(iii) Inventory",
        "ST Investments",
        "Other Current Assets",
        "Long Term Liabilities"
    ]
    
    test_target = "Short-Term Investments"
    test_context = "Current Assets"
    
    # Step 1: Retrieval (RAG)
    top_cands = get_top_candidates(mock_raw_sheet, test_target, top_n=3)
    
    print(f"Target Parameter: '{test_target}'")
    print(f"Parent Context: '{test_context}'\n")
    print("Top 3 Candidates retrieved by thefuzz:")
    print(json.dumps(top_cands, indent=2))
    
    # Step 2: LLM Evaluation
    print("\nPassing candidates to LLM for final evaluation...")
    final_result = evaluate_candidates_with_llm(test_target, test_context, top_cands)
    
    print("\nLLM Output JSON:")
    print(json.dumps(final_result, indent=2))
