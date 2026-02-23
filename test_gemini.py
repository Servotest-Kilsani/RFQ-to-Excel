import os
from dotenv import load_dotenv
import google.generativeai as genai

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

try:
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-2.5-flash')
    response = model.generate_content("Hello, this is a test. Reply with 'Test OK'.")
    print(f"Success! Response: {response.text}")
except Exception as e:
    import traceback
    print("API Error Details:")
    traceback.print_exc()
