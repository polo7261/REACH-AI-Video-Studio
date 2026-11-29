import os, subprocess, time, json

COMFY = "/content/ComfyUI"
SH = lambda c: subprocess.run(c, shell=True, capture_output=True, text=True)

# 0) 若已有 ComfyUI 在聽就不重複啟動
probe = SH("curl -m 2 -fsS http://127.0.0.1:8188/system_stats")
if probe.returncode != 0:
    SH('pkill -f "ComfyUI/main.py" || true')
    subprocess.Popen(["python3", "main.py", "--listen", "127.0.0.1", "--port", "8188"],
                     stdin=subprocess.DEVNULL, cwd=COMFY,
                     stdout=open("/content/comfyui2.log", "w"), stderr=subprocess.STDOUT,
                     start_new_session=True)

# 1) cloudflared 一律重拉（舊 tunnel 已死）
SH('pkill -f "cloudflared tunnel" || true')
subprocess.Popen("nohup cloudflared tunnel --url http://127.0.0.1:8188 --no-autoupdate </dev/null >/content/cf2.log 2>&1 &",
                 shell=True, start_new_session=True)

# 2) 探測 ComfyUI（最長 90 秒）
up = False
for _ in range(45):
    r = SH("curl -m 3 -fsS http://127.0.0.1:8188/system_stats")
    if r.returncode == 0:
        up = True
        break
    time.sleep(2)

# 3) 等 cloudflared 給新網址（最長 30 秒）
url = ""
for _ in range(15):
    log = open("/content/cf2.log", errors="ignore").read() if os.path.isfile("/content/cf2.log") else ""
    import re
    m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", log)
    if m:
        url = m.group(0)
        break
    time.sleep(2)

# 4) 驗證：模型檔案 + 外部穿透 + 顯存
files = SH("ls -la /content/ComfyUI/models/diffusion_models /content/ComfyUI/models/text_encoders /content/ComfyUI/models/vae 2>/dev/null | grep safetensors").stdout
ext = SH(f"curl -m 15 -fsS {url}/system_stats" if url else "echo NO_URL")
vram = SH("nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader").stdout.strip()
log_tail = open("/content/comfyui2.log", errors="ignore").read()[-600:] if os.path.isfile("/content/comfyui2.log") else ""
print(json.dumps({
    "comfyui": up,
    "tunnel": url,
    "tunnel_ok": ext.returncode == 0,
    "vram": vram,
    "models": files.strip()[-400:],
    "log_tail": log_tail
}, ensure_ascii=False), flush=True)
print("LAUNCH_CELL_DONE", flush=True)
