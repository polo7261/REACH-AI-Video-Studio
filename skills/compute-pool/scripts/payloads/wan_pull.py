import subprocess, json, os, time
BASE = "/content/ComfyUI/models"
FILES = [
    ("https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors", BASE + "/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"),
    ("https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp16.safetensors", BASE + "/text_encoders/umt5_xxl_fp16.safetensors"),
    ("https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors", BASE + "/vae/wan2.2_vae.safetensors"),
]
for url, dst in FILES:
    t0 = time.time()
    r = subprocess.run(["aria2c", "-x8", "-s8", "-c", "--console-log-level=warn", "--summary-interval=0",
                        "--quiet=true", url, "-d", os.path.dirname(dst), "-o", os.path.basename(dst)],
                       capture_output=True, text=True)
    sz = os.path.getsize(dst) // 2**20 if os.path.exists(dst) else 0
    print(f"GOT {os.path.basename(dst)} rc={r.returncode} {sz}MB {time.time()-t0:.0f}s", flush=True)
    if r.returncode != 0:
        print("ERR " + (r.stderr or r.stdout)[-300:].replace("\n", " | "), flush=True)
listing = subprocess.run("du -sh " + BASE + "/*/ | tail -8", shell=True, capture_output=True, text=True).stdout
print(listing, flush=True)
print(json.dumps({"done": True}), flush=True)
print("WAN_DL_DONE", flush=True)
