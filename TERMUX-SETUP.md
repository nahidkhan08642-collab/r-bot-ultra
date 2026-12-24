# Running on your phone (Termux, Android) — no code changes needed

This is the safest option against losing data: on Render, the database gets wiped when it sleeps or redeploys, but running it on your own phone keeps the data on your own storage — nothing wipes it.

## 1. Install Termux
The Play Store's Termux is old/broken — get it from **F-Droid** instead: https://f-droid.org/packages/com.termux/

## 2. Required packages
```
pkg update -y
pkg install -y python git
```

## 3. Get the project
From GitHub:
```
git clone https://github.com/nahidkhan08642-collab/r-bot-ultra.git
cd r-bot-ultra
```
Or download the zip to your phone and copy it in through Termux's shared `storage` folder (run `termux-setup-storage` once first, then the zip will be under `~/storage/downloads/`).

## 4. Install the libraries
```
pip install -r requirements.txt
```
(All pure-Python — Termux shouldn't need any extra compiler. `discord.py` may install slowly; that's normal.)

## 5. Create `.env` (optional)
The first run creates a private local configuration automatically. No admin password or API key is required. If you want to configure models, copy `.env.example` to `.env` and add optional provider settings.

## 6. Run it
```
chmod +x run-termux.sh
./run-termux.sh
```
In the browser (on the phone itself): `http://127.0.0.1:7860`

**Security:** Local mode only accepts connections from this device. To access it from another device on your Wi-Fi, set `AUTH_MODE=required`, `SECRET_KEY` and a strong `ADMIN_PASSWORD` in `.env`, then restart. Do not expose password-free local mode to a network.

## Stopping it from getting killed on the phone
- Android can kill Termux when the screen turns off. The script already calls `termux-wake-lock`, but also set Termux to "No restrictions"/battery-optimization-exempt in your battery settings.
- Installing the **Termux:Boot** app (on F-Droid) makes it auto-start after a phone restart — ask and I'll write the script for that if you want it.

## Access from another device (same WiFi)
Find the phone's local IP: `ip addr` (usually `192.168.x.x`). Open `http://192.168.x.x:7860` from a laptop, as long as both are on the same WiFi.

## Access from outside (off WiFi, over the internet)
**Before you do this: set `AUTH_MODE=required`, `SECRET_KEY` and a strong `ADMIN_PASSWORD` in `.env` and restart.** A Cloudflare Tunnel gives anyone with the link a route to your server — never point one at a password-free local-mode instance.

Free option: Cloudflare Tunnel (`pkg install cloudflared`; running `cloudflared tunnel --url http://127.0.0.1:7860` with no sign-up gives you a public link, free, no card). This is the same kind of approach as how the Hermes agent gets external access from Termux.

## Limitations (honestly)
- If the phone turns off/restarts/runs out of charge, the server stops too (not "always on in the cloud" like Render).
- With low RAM/battery on the phone, heavy work (many tools at once, a large `python_exec`) can be slow.
- Cloudflare Tunnel's free URL can be random each time (a free account lets you set up a named tunnel with a stable subdomain — not set up yet).
