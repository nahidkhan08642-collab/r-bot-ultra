# R-Bot Ultra চালু করার সহজ নিয়ম (Windows)

## আগে যা লাগবে
- Python 3.11 বা 3.12
- Ollama (local model চালাতে; API key লাগবে না)
- Windows PowerShell

## ধাপ ১ — ZIP Extract
ZIP extract করে `nexus-ai` project folder-এ ঢুকুন।

## ধাপ ২ — Python environment
```powershell
cd .\nexus-ai
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## ধাপ ৩ — নিরাপদ secret তৈরি
```powershell
$secret = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:SECRET_KEY = $secret
$env:ADMIN_USER = "admin"
$env:ADMIN_PASSWORD = "ChangeThis-To-A-Strong-Password"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
$env:OLLAMA_MODELS = "qwen2.5:3b"
```
নিজের শক্তিশালী password ব্যবহার করবেন। বাস্তব secret/password কারও সঙ্গে শেয়ার করবেন না।

## ধাপ ৪ — Ollama model
Ollama ইনস্টল করে PowerShell-এ:
```powershell
ollama pull qwen2.5:3b
ollama list
```
আপনার PC-তে RAM/VRAM কম হলে আরও ছোট quantized model বেছে নিতে হতে পারে।

## ধাপ ৫ — সার্ভার চালু
```powershell
uvicorn app.main:app --host 127.0.0.1 --port 7860
```
Browser-এ খুলুন: `http://127.0.0.1:7860`

Login:
- Username: `admin`
- Password: ধাপ ৩-এ যেটি দিয়েছেন।

## গুরুত্বপূর্ণ
- এই নির্দেশনা local Windows backend-এর জন্য।
- Render-এ backend চালালে `127.0.0.1:11434` Render container-কে বোঝাবে, আপনার PC-কে নয়।
- Code execution default বন্ধ রাখুন। Browser/OS automation enable করার আগে approval ও security test করুন।
- বন্ধ করতে PowerShell-এ `Ctrl+C` চাপুন।


## নিরাপত্তা ও সীমাবদ্ধতা
- `SECRET_KEY` ও `ADMIN_PASSWORD` অবশ্যই নিজের শক্তিশালী মানে সেট করুন।
- `ALLOW_CODE_EXEC=0` ডিফল্ট রাখুন।
- Ollama এবং FastAPI-র port public internet-এ খুলবেন না।
- Render-এ চালালে Render container-এর localhost আপনার Windows PC নয়।
- সম্পূর্ণ Windows Desktop Control এই সংস্করণে এখনো নেই।
