import os
import requests
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("LLM_API_KEY")
base_url = os.getenv("LLM_BASE_URL")
model = os.getenv("LLM_MODEL")

print(f"Checking connection to: {base_url}")
print(f"Model: {model}")
print(f"API Key start: {api_key[:5]}..." if api_key else "API Key NOT FOUND")

try:
    # 尝试访问 models 列表或进行简单测试
    headers = {"Authorization": f"Bearer {api_key}"}
    response = requests.get(f"{base_url}/models", headers=headers, timeout=10)
    print(f"Response status: {response.status_code}")
    if response.status_code == 200:
        print("Success! Connection established.")
    else:
        print(f"Failed with status code: {response.status_code}")
        print(response.text)
except Exception as e:
    print(f"Connection failed: {e}")
