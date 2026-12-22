# রিসার্চ লিংক — কী ব্যবহার করব, কী করব না

## পাসওয়ার্ড নিয়ে পরিষ্কার কথা
- **নিজের পিসি/ফোনে** চালালে `AUTH_MODE=local` — **পাসওয়ার্ড লাগে না**। এটাই আপনার চাওয়া।
- **ইন্টারনেটে পাবলিক লিংক** দিলে পাসওয়ার্ড লাগে (`AUTH_MODE=required`) — যাতে অন্য কেউ আপনার বট ব্যবহার না করে।
- আপনি নিজে পাসওয়ার্ড দেননি = লোকাল মোড ঠিক আছে। পাবলিক হোস্ট করলে তখনই পাসওয়ার্ড দিতে হবে।

## “আনলিমিটেড স্টোরেজ” লিংক
`infinite-cloud-storage` Discord/YouTube কে স্টোরেজ হিসেবে ব্যবহার করে — **Discord/YouTube ToS ভাঙে**। অ্যাসিস্ট্যান্টে যোগ করা হয়নি।

**ফ্রি ও বৈধ বিকল্প যা আছে:**
- লোকাল `STORAGE_DIR` + gzip/snappy কমপ্রেশন (ইতিমধ্যে কোডে আছে)
- নিজের ফোন/পিসির ডিস্ক (Termux)
- Hugging Face Spaces ফ্রি স্টোরেজ (সীমিত)

## যে আইডিয়াগুলো ইতিমধ্যে প্রজেক্টে আছে
| সোর্স আইডিয়া | আমাদের কোডে |
|---|---|
| crewAI multi-agent | Team mode / orchestrator |
| LibreChat job reconnect | Streaming jobs |
| Goose / Cline approval + MCP | Approvals + MCP HTTP |
| OpenHands confirmation | Dangerous tools need approve |
| Dify workflow graph | Workflows tab |
| freellmpool catalog | providers.toml |
| Ollama local | ollama-local provider |
| Snappy / compression | storage compress API |
| Skills | skills/ folder + propose/approve |

## যেগুলো ইচ্ছাকৃতভাবে বাদ
- CAPTCHA solver for bots
- Vulnerability / exploit tools (VulnClaw ইত্যাদি)
- Discord/YouTube কে আনলিমিটেড স্টোরেজ বানানো
- অন্য সার্ভিসের ToS ভাঙা “free unlimited API” প্রক্সি

## ডিজাইন
UI এখন **NexusAI-স্টাইল** (বেগুনি–নীল গ্রেডিয়েন্ট, ওয়েলকাম হিরো, সাজেশন চিপস, ক্রু প্যানেল)। পুরো ৩ডি হলোগ্রাম রেন্ডার ব্রাউজার-only HTML-এ সীমিত — লুক যতটা সম্ভব কাছাকাছি।

## ফ্রি মডেল
কী ছাড়া: Pollinations, LLM7, Kilo, OVH, OpenCode, + লোকাল Ollama।
ফ্রি কী (ঐচ্ছিক): Groq, Gemini, HF, GitHub Models।
