import subprocess, sys, time, json, os, re, urllib.request
COMFY = "/content/ComfyUI"
def probe():
    try:
        return urllib.request.urlopen("http://127.0.0.1:8188/system_stats", timeout=3).status == 200
    except Exception:
        return False
if probe():
    print("ALREADY_UP", flush=True)
else:
    r = subprocess.run('grep -v -E "^(torch|torchvision|torchaudio)[ >=<]" ' + COMFY + '/requirements.txt > /tmp/req_notorch.txt && ' + sys.executable + ' -m pip install -r /tmp/req_notorch.txt --no-input 2>&1 | tail -3', shell=True, capture_output=True, text=True)
    print("REQ_TAIL " + (r.stdout or r.stderr)[-400:].replace("\n", " | "), flush=True)
    subprocess.run(["pkill", "-f", "ComfyUI/main.py"], capture_output=True)
    time.sleep(2)
    log = open("/content/comfy.log", "a")
    subprocess.Popen([sys.executable, "main.py", "--listen", "127.0.0.1", "--port", "8188"], cwd=COMFY, stdout=log, stderr=log, start_new_session=True)
    time.sleep(10)
    up = False
    for i in range(45):
        if probe():
            up = True
            break
        time.sleep(2)
    print("UP " + str(up), flush=True)
    tunnel = ""
    tunnel_ok = False
    for lf in ("/content/cf2.log", "/content/cf3.log", "/content/cf.log"):
        try:
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", open(lf).read())
            if m:
                tunnel = m.group(0)
                break
        except Exception:
            pass
    if not tunnel:
        CF = "/content/cloudflared" if os.path.exists("/content/cloudflared") else "cloudflared"
        subprocess.run(["pkill", "-f", "cloudflared tunnel"], capture_output=True)
        time.sleep(1)
        subprocess.Popen([CF, "tunnel", "--url", "http://127.0.0.1:8188", "--no-autoupdate"], stdout=open("/content/cf4.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
        for i in range(15):
            time.sleep(2)
            try:
                m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", open("/content/cf4.log").read())
                if m:
                    tunnel = m.group(0)
                    break
            except Exception:
                pass
    if tunnel:
        try:
            urllib.request.urlopen(tunnel + "/system_stats", timeout=20)
            tunnel_ok = True
        except Exception as e:
            print("TERR " + str(e)[:150], flush=True)
    print(json.dumps({"comfyui": up, "tunnel": tunnel, "tunnel_ok": tunnel_ok}), flush=True)
print("FIX_CELL_DONE", flush=True)
