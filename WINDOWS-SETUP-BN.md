# Windows-এ R-Bot Ultra চালু করার নিয়ম

1. ZIP Extract করো।
2. Extract করা ফোল্ডারে PowerShell খুলে নিচের কমান্ডগুলো চালাও।

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

3. Ollama ব্যবহার করতে চাইলে আলাদা করে Ollama ইনস্টল করে চালাও:

```powershell
ollama pull llama3.2:3b
```

4. R-Bot Ultra চালু করো:

```powershell
$env:AUTH_MODE = "local"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
$env:OLLAMA_MODELS = "llama3.2:3b"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

5. ব্রাউজারে খোলো: http://127.0.0.1:8000

**এই Local mode-এ Admin password লাগবে না।** তবে সার্ভার `127.0.0.1`-এ রাখবে; `0.0.0.0` করে Public Internet-এ দেবে না।

Ollama না থাকলেও অ্যাপ চালু হতে পারে; তবে তখন AI উত্তর দেওয়ার জন্য সচল Free Provider বা অন্য configured model লাগবে। ফ্রি Provider-এর সীমা ও availability পরিবর্তিত হতে পারে।
