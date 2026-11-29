import os, re, shutil, subprocess, sys, time, json

COMFY = "/content/ComfyUI"
SH = lambda c: subprocess.run(c, shell=True, capture_output=True, text=True)

print("STEP1 clone ComfyUI ...", flush=True)
if not os.path.isdir(COMFY):
    r = SH("git clone --depth 1 https://github.com/comfyanonymous/ComfyUI /content/ComfyUI")
    if not os.path.isdir(COMFY):
        print("CLONE_FAIL", r.stderr[-500:]); sys.exit(1)

print("STEP2 install deps (filter torch*) ...", flush=True)
skip = ("torch", "torchvision", "torchaudio")
pkgs = []
for l in open(f"{COMFY}/requirements.txt", encoding="utf-8"):
    l = l.strip()
    if not l or l.startswith("#") or l.lower().startswith(skip):
        continue
    pkgs.append(l)
installer = ["uv", "pip", "install", "--system", "-q", *pkgs] if shutil.which("uv") else ["pip", "install", "-q", *pkgs]
r = subprocess.run(installer, capture_output=True, text=True)
print("deps rc=", r.returncode, (r.stderr or "")[-300:], flush=True)

print("STEP3 pull Z-Image-Turbo (3 files, parallel aria2c) ...", flush=True)
BASE = "https://huggingface.co/Comfy-Org/z_image_turbo/resolve/main/split_files"
FILES = [
    (f"{BASE}/diffusion_models/z_image_turbo_bf16.safetensors", "diffusion_models/z_image_turbo_bf16.safetensors"),
    (f"{BASE}/text_encoders/qwen_3_4b.safetensors", "text_encoders/qwen_3_4b.safetensors"),
    (f"{BASE}/vae/ae.safetensors", "vae/ae.safetensors"),
]
procs = []
for url, rel in FILES:
    dst = os.path.join(COMFY, "models", rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if shutil.which("aria2c"):
        cmd = ["aria2c", "-x8", "-s8", "-q", "--allow-overwrite=true", "-d", os.path.dirname(dst), "-o", os.path.basename(dst), url]
    else:
        cmd = ["curl", "-sL", "-o", dst, url]
    procs.append((rel, subprocess.Popen(cmd)))
for rel, p in procs:
    p.wait()
    ok = os.path.isfile(os.path.join(COMFY, "models", rel))
    print(f"  {rel} → {'OK' if ok and p.returncode == 0 else 'FAIL rc=%d' % p.returncode}", flush=True)

print("STEP4 launch ComfyUI on 127.0.0.1:8188 ...", flush=True)
SH('pkill -f "main.py --listen 127.0.0.1 --port 8188" || true')
subprocess.Popen(
    "cd /content/ComfyUI && nohup python3 main.py --listen 127.0.0.1 --port 8188 </dev/null >/content/comfyui.log 2>&1 &",
    shell=True)

print("STEP5 cloudflared fallback tunnel ...", flush=True)
if not shutil.which("cloudflared"):
    SH("curl -fsSL -o /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x /usr/local/bin/cloudflared")
SH('pkill -f "cloudflared tunnel --url http://127.0.0.1:8188" || true')
subprocess.Popen(
    "nohup cloudflared tunnel --url http://127.0.0.1:8188 --no-autoupdate </dev/null >/content/cf.log 2>&1 &",
    shell=True)

up = False
for _ in range(60):
    r = SH("curl -m 2 -fsS http://127.0.0.1:8188/system_stats")
    if r.returncode == 0:
        up = True; break
    time.sleep(2)
print("COMFYUI_UP" if up else "COMFYUI_DOWN (see /content/comfyui.log)", flush=True)

url = ""
for _ in range(20):
    log = open("/content/cf.log", encoding="utf-8", errors="ignore").read() if os.path.isfile("/content/cf.log") else ""
    m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", log)
    if m: url = m.group(0); break
    time.sleep(2)

print(json.dumps({"comfyui": up, "tunnel": url}), flush=True)
print("DEPLOY_CELL_ALL_DONE", flush=True)
