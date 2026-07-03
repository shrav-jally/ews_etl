import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv('GEMINI_API_KEY'))
models = [m.name for m in genai.list_models() if 'generateContent' in m.supported_generation_methods]
print('Models:', models)

for m in models:
    try:
        print(f"Testing {m}...")
        model = genai.GenerativeModel(m)
        model.generate_content("test")
        print(f"{m} SUCCESS!")
        break
    except Exception as e:
        print(f"{m} FAILED: {str(e)[:150]}")
