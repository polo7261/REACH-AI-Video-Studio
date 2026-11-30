"""地端 ComfyUI 多端點（feat/comfy-multi）：local-comfy（既有 Colab 隧道／地端）與
local-comfy-240（192.168.0.240:8188）各自獨立。

全部走本機 mock HTTP server；資料落在 REACH_DATA_DIR／tmp 目錄。
不連真實 240／Colab 隧道／35350。
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
H = {"X-Requested-With": "fetch", "Content-Type": "application/json"}

# 與 comfy_presets.PRESETS 的 requires 對應：240 全齊（flux2-dev／flux2-turbo／wan22-i2v）；
# Colab mock 少 flux2-turbo 的 LoRA → 兩端點各自拿到不同 models 列表。
MODELS_240 = {
    "diffusion_models": ["flux2_dev_fp8mixed.safetensors",
                         "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors",
                         "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors"],
    "loras": ["wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
              "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors",
              "Flux_2-Turbo-LoRA_comfyui.safetensors"],
    "text_encoders": ["mistral_3_small_flux2_bf16.safetensors", "umt5_xxl_fp8_e4m3fn_scaled.safetensors"],
    "vae": ["flux2-vae.safetensors", "wan_2.1_vae.safetensors"],
}
MODELS_COLAB = {
    "diffusion_models": ["flux2_dev_fp8mixed.safetensors",
                         "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors",
                         "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors"],
    "loras": ["wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
              "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors"],
    "text_encoders": ["mistral_3_small_flux2_bf16.safetensors", "umt5_xxl_fp8_e4m3fn_scaled.safetensors"],
    "vae": ["flux2-vae.safetensors", "wan_2.1_vae.safetensors"],
}
IMAGE_OUT = {"9": {"images": [{"filename": "out.png", "type": "output"}]}}
VIDEO_OUT = {"13": {"videos": [{"filename": "out.mp4", "type": "output"}]}}
PNG = b"\x89PNG\r\n\x1a\nmock"
MEDIA_BYTES = b"MOCKMEDIA" * 8


class _ComfyMock(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _raw(self, body: bytes):
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        srv = self.server
        srv.seen.append(("GET", self.path, self.headers.get("Authorization")))
        if self.path.startswith("/models/"):
            folder = self.path[len("/models/"):].split("?")[0]
            self._json(200, srv.models.get(folder, []))
        elif self.path.startswith("/history/"):
            pid = self.path[len("/history/"):].split("?")[0]
            self._json(200, {pid: {"status": {"completed": True, "status_str": "success"},
                                   "outputs": srv.outputs}})
        elif self.path.startswith("/queue"):
            self._json(200, {"queue_running": [], "queue_pending": []})
        elif self.path.startswith("/system_stats"):
            self._json(200, {"system": {"comfyui_version": "mock"}, "devices": [{"name": "MockGPU"}]})
        elif self.path.startswith("/view"):
            self._raw(MEDIA_BYTES)
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        srv = self.server
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        srv.seen.append(("POST", self.path, self.headers.get("Authorization")))
        if self.path.startswith("/upload/image"):
            self._json(200, {"name": "reach-mock.png", "subfolder": ""})
        elif self.path.startswith("/prompt"):
            try:
                json.loads(raw)
            except ValueError:
                self._json(400, {"error": "bad json"})
                return
            self._json(200, {"prompt_id": srv.prompt_id})
        else:
            self._json(404, {"error": "not found"})


class ComfyMockServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, models, outputs):
        super().__init__(("127.0.0.1", 0), _ComfyMock)
        self.models, self.outputs, self.seen, self.prompt_id = models, outputs, [], "mock-pid-1"

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def paths(self) -> list[tuple]:
        return [(m, p) for m, p, _ in self.seen]


def _start(make_server):
    srv = make_server()
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv


def _public_config_subprocess(env_overrides: dict) -> dict:
    """以 subprocess 載入 config（確保 import 當下環境），回 public_config 的 provider 摘要。"""
    script = (
        "import sys, json; sys.path.insert(0, {root!r}); "
        "from reach_video import config; "
        "cfg = config.public_config(); "
        "print(json.dumps(cfg))"
    ).format(root=str(ROOT))
    env = {k: v for k, v in os.environ.items() if not k.startswith("COMFYUI")}
    env["REACH_DATA_DIR"] = tempfile.mkdtemp(prefix="reach_comfy_multi_cfg_")
    env.update(env_overrides)
    proc = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True)
    out = json.loads(proc.stdout.strip().splitlines()[-1])
    return {p["id"]: p for p in out["providers"]}


class ComfyMultiConfigTest(unittest.TestCase):
    """public_config：兩個 ComfyUI Provider 都在、位址與 models 各自正確（subprocess 隔離）。"""

    @classmethod
    def setUpClass(cls):
        cls.srv240 = _start(lambda: ComfyMockServer(MODELS_240, VIDEO_OUT))
        cls.srvcolab = _start(lambda: ComfyMockServer(MODELS_COLAB, VIDEO_OUT))

    @classmethod
    def tearDownClass(cls):
        cls.srv240.shutdown()
        cls.srv240.server_close()
        cls.srvcolab.shutdown()
        cls.srvcolab.server_close()

    def test_both_providers_present_with_own_addresses_and_models(self):
        provs = _public_config_subprocess({
            "COMFYUI_BASE_URL": self.srvcolab.url,
            "COMFYUI_LOCAL_BASE_URL": self.srv240.url,
        })
        self.assertIn("local-comfy", provs)
        self.assertIn("local-comfy-240", provs)
        colab, local240 = provs["local-comfy"], provs["local-comfy-240"]
        self.assertEqual(colab["base_url"], self.srvcolab.url)
        self.assertEqual(colab["name"], "ComfyUI（Colab 隧道／地端）")
        self.assertEqual(local240["base_url"], self.srv240.url)
        self.assertEqual(local240["name"], "地端 ComfyUI（192.168.0.240）")
        self.assertEqual(local240["kind"], "comfyui")
        self.assertEqual(local240["scope"], "local")
        self.assertEqual(local240["key_state"], "optional")  # 金鑰未設定：key_optional
        m240 = [m["id"] for m in local240["models"]]
        mcolab = [m["id"] for m in colab["models"]]
        self.assertIn("wan22-i2v", m240)
        self.assertIn("flux2-turbo", m240)
        self.assertIn("wan22-i2v", mcolab)
        self.assertNotIn("flux2-turbo", mcolab)  # Colab mock 缺 Turbo LoRA → 各自清單
        self.assertIn("flux2-dev", m240)
        self.assertIn("flux2-dev", mcolab)
        # 兩個端點各自被詢問過 /models/<folder>
        self.assertTrue(any(p.startswith("/models/") for _, p in self.srv240.paths()))
        self.assertTrue(any(p.startswith("/models/") for _, p in self.srvcolab.paths()))

    def test_colab_key_isolated_between_endpoints(self):
        provs = _public_config_subprocess({
            "COMFYUI_BASE_URL": self.srvcolab.url,
            "COMFYUI_LOCAL_BASE_URL": self.srv240.url,
            "COMFYUI_LOCAL_API_KEY": "sk-mock-240-key",
            "COMFYUI_API_KEY": "",
        })
        self.assertEqual(provs["local-comfy-240"]["key_state"], "configured")
        self.assertEqual(provs["local-comfy"]["key_state"], "optional")  # COMFYUI_LOCAL_API_KEY 不會流到 colab 端點
        self.assertNotIn("sk-mock-240-key", json.dumps(provs["local-comfy"], ensure_ascii=False))


class ComfyMultiRoutingTest(unittest.TestCase):
    """image／video／poll 依 provider_id 打到正確端點（Flask test_client + mock HTTP）。"""

    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        import app as appmod
        from reach_video import config, comfyui, providers, store
        cls.appmod = appmod
        cls.config, cls.comfyui, cls.providers, cls.store = config, comfyui, providers, store
        cls.client = appmod.app.test_client()
        cls.srv240 = _start(lambda: ComfyMockServer(MODELS_240, VIDEO_OUT))
        cls.srvcolab = _start(lambda: ComfyMockServer(MODELS_COLAB, VIDEO_OUT))

    @classmethod
    def tearDownClass(cls):
        cls.srv240.shutdown()
        cls.srv240.server_close()
        cls.srvcolab.shutdown()
        cls.srvcolab.server_close()
        cls.env.stop()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reach_comfy_multi_")
        self.comfyui._INSTALLED.clear()
        self.p_status = mock.patch.object(self.config, "STATUS_PATH", Path(self.tmp) / "model_status.json")
        self.p_store = mock.patch.multiple(
            self.store,
            JOBS=self.store.Path(self.tmp, "jobs"),
            MEDIA=self.store.Path(self.tmp, "media"),
            PROJECTS=self.store.Path(self.tmp, "projects"),
        )
        # S2a r3-verify：job poll 預檢經 app._project_ws（讀 app.DATA）→ 需專案檔存在且
        # 標記 workspace_id（dev anon write 直通）；否則 fail-closed 跳過 poll（state 留 queued）。
        import json as _json

        projects_dir = Path(self.tmp) / "projects"
        projects_dir.mkdir(parents=True, exist_ok=True)
        (projects_dir / "a1b2c3d4e5.json").write_text(
            _json.dumps({"id": "a1b2c3d4e5", "title": "comfy-multi", "shots": [],
                         "workspace_id": "w_devanon0000"},
                        ensure_ascii=False),
            encoding="utf-8")
        self.p_appdata = mock.patch.object(self.appmod, "DATA", Path(self.tmp))
        self.p_appdata.start()
        self.addCleanup(self.p_appdata.stop)
        self.p_env = mock.patch.dict(os.environ, {
            "COMFYUI_BASE_URL": self.srvcolab.url,
            "COMFYUI_LOCAL_BASE_URL": self.srv240.url,
            "COMFYUI_API_KEY": "sk-mock-colab",
            "COMFYUI_LOCAL_API_KEY": "sk-mock-240",
        })
        for p in (self.p_status, self.p_store, self.p_env):
            p.start()
            self.addCleanup(p.stop)
        self.srv240.seen.clear()
        self.srvcolab.seen.clear()

    # ---- endpoints routing ----
    def test_image_to_240_hits_240_only(self):
        res = self.providers.image("local-comfy-240", "flux2-dev", "a cat")
        self.assertIn(("POST", "/prompt"), self.srv240.paths())
        self.assertNotIn(("POST", "/prompt"), self.srvcolab.paths())
        auths = {a for _, p, a in self.srv240.seen if p == "/prompt"}
        self.assertEqual(auths, {"Bearer sk-mock-240"})  # 用自己的 COMFYUI_LOCAL_API_KEY
        self.assertEqual(base64.b64decode(res["b64"]), MEDIA_BYTES)

    def test_image_to_local_comfy_hits_colab_only(self):
        self.providers.image("local-comfy", "flux2-dev", "a cat")
        self.assertIn(("POST", "/prompt"), self.srvcolab.paths())
        self.assertNotIn(("POST", "/prompt"), self.srv240.paths())
        auths = {a for _, p, a in self.srvcolab.seen if p == "/prompt"}
        self.assertEqual(auths, {"Bearer sk-mock-colab"})

    def test_video_create_to_240_hits_240_only(self):
        created = self.providers.video_create(
            "local-comfy-240", "wan22-i2v", "a cat walks",
            first_frame_data_uri="data:image/png;base64," + base64.b64encode(PNG).decode())
        self.assertEqual(created["task_id"], "mock-pid-1")
        self.assertIn(("POST", "/upload/image"), self.srv240.paths())
        self.assertIn(("POST", "/prompt"), self.srv240.paths())
        self.assertEqual(self.srvcolab.paths(), [])  # Colab 完全沒被碰到

    def test_video_create_to_local_comfy_hits_colab_only(self):
        created = self.providers.video_create(
            "local-comfy", "wan22-i2v", "a cat walks",
            first_frame_data_uri="data:image/png;base64," + base64.b64encode(PNG).decode())
        self.assertEqual(created["task_id"], "mock-pid-1")
        self.assertIn(("POST", "/prompt"), self.srvcolab.paths())
        self.assertNotIn(("POST", "/prompt"), self.srv240.paths())

    def test_video_poll_uses_provider_endpoint(self):
        st = self.providers.video_poll("local-comfy-240", "mock-pid-1", "wan22-i2v")
        self.assertEqual(st["state"], "succeeded")
        self.assertTrue(self.st_paths(self.srv240, "/history/mock-pid-1"))
        self.assertEqual([p for _, p in self.srvcolab.paths()], [])  # 不能拿全域位址去查

    @staticmethod
    def st_paths(srv, path):
        return any(p.startswith(path) for _, p in srv.paths())

    def test_poll_colab_provider_hits_colab(self):
        st = self.providers.video_poll("local-comfy", "mock-pid-1", "wan22-i2v")
        self.assertEqual(st["state"], "succeeded")
        self.assertTrue(self.st_paths(self.srvcolab, "/history/mock-pid-1"))
        self.assertEqual([p for _, p in self.srv240.paths()], [])

    def test_probe_reports_own_endpoint(self):
        out = self.providers.probe("local-comfy-240")
        self.assertTrue(out["ok"], out)
        self.assertTrue(any(p == "/system_stats" for _, p in self.srv240.paths()))
        self.assertEqual([p for _, p in self.srvcolab.paths()], [])

    def test_non_comfy_provider_rejected_by_comfy_base(self):
        with self.assertRaises(self.comfyui.ComfyError):
            self.comfyui.base("minimax")
        with self.assertRaises(self.comfyui.ComfyError):
            self.comfyui.base("no-such-provider")

    def test_default_provider_is_local_comfy(self):
        self.assertEqual(self.comfyui.DEFAULT_PROVIDER, "local-comfy")
        self.assertEqual(self.comfyui.base(), self.srvcolab.url)  # 預設端點維持相容

    # ---- app-level：job 存 provider_id，poll 回對的端點 ----
    def _job(self, provider):
        jid = "b" * 12 if provider == "local-comfy" else "c" * 12
        return self.store.save_job({
            "id": jid, "kind": "video", "provider": provider, "model": "wan22-i2v",
            "project_id": "a1b2c3d4e5", "shot_id": "S1", "task_id": "mock-pid-1",
            "state": "queued", "created_at": "2026-11-30 10:00:00", "duration": 5,
        })

    def test_app_job_poll_240_goes_to_240(self):
        job = self._job("local-comfy-240")
        r = self.client.get(f"/api/jobs/{job['id']}", headers=H)
        self.assertEqual(r.status_code, 200)
        body = r.get_json()["job"]
        self.assertEqual(body["state"], "succeeded")  # /history + /view 都在 240 mock 完成
        self.assertTrue(body.get("video_url", "").startswith("/media/"))
        self.assertTrue(self.st_paths(self.srv240, "/history/mock-pid-1"))
        self.assertTrue(self.st_paths(self.srv240, "/view"))
        self.assertEqual([p for _, p in self.srvcolab.paths()], [])

    def test_app_job_poll_local_comfy_goes_to_colab(self):
        job = self._job("local-comfy")
        r = self.client.get(f"/api/jobs/{job['id']}", headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["job"]["state"], "succeeded")
        self.assertTrue(self.st_paths(self.srvcolab, "/history/mock-pid-1"))
        self.assertTrue(self.st_paths(self.srvcolab, "/view"))
        self.assertEqual([p for _, p in self.srv240.paths()], [])

    # ---- app-level：白名單與送件 ----
    def _project_with_shot_image(self):
        r = self.client.post("/api/projects", json={"idea": "測試多端點", "title": "comfy240"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        plan = r.get_json()["plan"]
        sid = plan["shots"][0]["id"]
        fname = f"{sid}-mock.png"
        (self.store.media_dir(plan["id"]) / fname).write_bytes(PNG)
        plan["shots"][0]["image"] = fname
        self.store.save_project(plan)
        return plan["id"], sid

    def test_shot_accepts_240_provider_and_job_stores_it(self):
        pid, sid = self._project_with_shot_image()
        r = self.client.patch(f"/api/projects/{pid}/shots/{sid}", json={"video_provider": "local-comfy-240"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        r = self.client.post(f"/api/projects/{pid}/shots/{sid}/video", json={"provider": "local-comfy-240"}, headers=H)
        self.assertEqual(r.status_code, 200, r.get_json())
        job = r.get_json()["job"]
        self.assertEqual(job["provider"], "local-comfy-240")  # job 記住送出的端點
        self.assertEqual(job["model"], "wan22-i2v")  # 預設模型取自 240 端點自己的清單
        self.assertIn(("POST", "/prompt"), self.srv240.paths())
        self.assertNotIn(("POST", "/prompt"), self.srvcolab.paths())
        # 之後 poll：靠 job 的 provider_id 回 240，不是全域位址
        self.srv240.seen.clear()
        r = self.client.get(f"/api/jobs/{job['id']}", headers=H)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["job"]["state"], "succeeded")
        self.assertTrue(self.st_paths(self.srv240, "/history/mock-pid-1"))
        self.assertEqual([p for _, p in self.srvcolab.paths()], [])

    def test_shot_rejects_libtv_as_before(self):
        pid, sid = self._project_with_shot_image()
        r = self.client.patch(f"/api/projects/{pid}/shots/{sid}", json={"video_provider": "libtv"}, headers=H)
        self.assertEqual(r.status_code, 400)  # 白名單語意維持：libtv 仍不可設


class ComfyMultiIsolationTest(unittest.TestCase):
    """只設定其中一個時，另一個不受影響；存檔只寫自己的鍵。"""

    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"})
        cls.env.start()
        from reach_video import comfyui, config
        cls.comfyui, cls.config = comfyui, config

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def test_only_colab_set_240_keeps_factory_default(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("COMFYUI_LOCAL_BASE_URL", None)
            os.environ["COMFYUI_BASE_URL"] = "http://127.0.0.1:42424"
            self.assertEqual(self.comfyui.base("local-comfy"), "http://127.0.0.1:42424")
            self.assertEqual(self.comfyui.base("local-comfy-240"), "http://192.168.0.240:8188")

    def test_only_240_set_colab_keeps_own_value(self):
        import_time_colab = self.config.PROVIDERS["local-comfy"]["base_url"]
        with mock.patch.dict(os.environ):
            os.environ.pop("COMFYUI_BASE_URL", None)
            os.environ["COMFYUI_LOCAL_BASE_URL"] = "http://127.0.0.1:42425"
            self.assertEqual(self.comfyui.base("local-comfy-240"), "http://127.0.0.1:42425")
            self.assertEqual(self.comfyui.base("local-comfy"), import_time_colab)  # 不吃 240 的值

    def test_local_api_key_does_not_leak_to_colab(self):
        before = self.config.key_for("local-comfy")
        with mock.patch.dict(os.environ, {"COMFYUI_LOCAL_API_KEY": "sk-only-240"}):
            self.assertEqual(self.config.key_for("local-comfy-240"), "sk-only-240")
            self.assertEqual(self.config.key_for("local-comfy"), before)

    def test_set_provider_config_writes_only_own_keys(self):
        import reach_video.config as cfg
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text("COMFYUI_BASE_URL=http://colab-tunnel.example:8188\n", encoding="utf-8")
            with mock.patch.dict(os.environ), mock.patch.object(cfg, "ENV_PATH", env_path):
                os.environ.pop("COMFYUI_LOCAL_BASE_URL", None)
                os.environ.pop("COMFYUI_LOCAL_API_KEY", None)
                out = cfg.set_provider_config("local-comfy-240", "http://192.168.0.240:9999", "sk-new-240")
                self.assertEqual(out["base_url"], "http://192.168.0.240:9999")
                # 即時生效（os.environ 與記憶體註冊表都更新）
                self.assertEqual(os.environ["COMFYUI_LOCAL_BASE_URL"], "http://192.168.0.240:9999")
                self.assertEqual(self.comfyui.base("local-comfy-240"), "http://192.168.0.240:9999")
            lines = env_path.read_text(encoding="utf-8").splitlines()
            self.assertIn("COMFYUI_BASE_URL=http://colab-tunnel.example:8188", lines)  # 既有鍵原封不動
            self.assertIn("COMFYUI_LOCAL_BASE_URL=http://192.168.0.240:9999", lines)
            self.assertIn("COMFYUI_LOCAL_API_KEY=sk-new-240", lines)

    def test_refresh_comfy_caches_per_endpoint(self):
        """installed_cached 依端點分開：同一端點內快取，另一端點不受污染。"""
        with mock.patch.dict(os.environ, {
            "COMFYUI_BASE_URL": "http://127.0.0.1:59986",
            "COMFYUI_LOCAL_BASE_URL": "http://127.0.0.1:59987",
        }):
            self.comfyui._INSTALLED.clear()
            first = self.comfyui.installed_cached(provider_id="local-comfy-240")
            self.assertEqual(first, {})  # 連不到（port 無服務）→ 空，不影響其他端點
            self.assertIn("local-comfy-240", self.comfyui._INSTALLED)
            self.assertNotIn("local-comfy", self.comfyui._INSTALLED)  # 快取按端點分開
            self.assertEqual(self.comfyui.installed_cached(provider_id="local-comfy"), {})


if __name__ == "__main__":
    unittest.main()
