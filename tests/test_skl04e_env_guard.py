"""SKL-04E r3 安全專項測試（R2-ENV-01／02／03）——執行器 fail-closed 行為。

不連任何正式 DB／服務：
- 無 DB 模式負向案例：繼承的 DATABASE_URL／TEST_DATABASE_URL／憑證不得進入子程序
  （以 env 探針指令實證）。
- 有 DB 模式負向案例：以 stub `docker`（PATH 前置）模擬「身分不符」「初始化失敗」，
  驗證 fail-closed；真實 docker 的身分驗證在 --with-db 實跑時由執行器自行強制。
- R2-ENV-03：退出碼保留、INT cleanup、不動他人資源。
"""
import os
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXEC = ROOT / "tools" / "skl04_test_env.sh"
PY = "/Users/sky/REACH-AI-Video-Studio/.venv/bin/python"

# 探針：印出子程序實際環境中的 DB／憑證變數（值不會進日誌——只印 key 存在性由測試端判讀）
PROBE = ["unittest", "tests.test_config_data_dir"]  # 輕量、無 DB、無網路


def run_exec(args, env_extra, timeout=120):
    """以 hostile env 執行執行器，回 (proc, 子程序 env 前綴清單由呼叫端另行探測)。"""
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run(["bash", str(EXEC), *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")


def probe_child_env(env_extra, timeout=60):
    """無 DB 模式下，讓執行器跑一支『印出自己環境』的 python，回傳子程序環境。"""
    code = "import os,json;print('ENVPROBE'+json.dumps({k:v for k,v in os.environ.items()}))"
    r = run_exec(["--", "-c", code], env_extra, timeout=timeout)
    line = next((l for l in r.stdout.splitlines() if l.startswith("ENVPROBE")), "")
    assert line, f"探針無輸出：{r.stdout[-400:]!r} / {r.stderr[-400:]!r}"
    return json.loads(line[len("ENVPROBE"):])


import json  # noqa: E402


class EnvGuardNoDbTest(unittest.TestCase):
    """R2-ENV-01／02：無 DB 模式的繼承隔離（fail-closed）。"""

    HOSTILE = {
        "DATABASE_URL": "postgresql://formal:secret@127.0.0.1:55440/reach_iam",
        "TEST_DATABASE_URL": "postgresql://formal:secret@127.0.0.1:55440/reach_iam_test",
        "PGPASSWORD": "formal-pw",
        "PGHOST": "127.0.0.1",
        "ALIYUN_API_KEY": "leak-1",
        "MINIMAX_API_KEY": "leak-2",
        "VOLC_PLAN_API_KEY": "leak-3",
        "LIBTV_ACCESS_TOKEN": "leak-4",
        "OPENAI_API_KEY": "leak-5",
    }

    def test_db_urls_not_inherited(self):
        env = probe_child_env(self.HOSTILE)
        self.assertNotIn("DATABASE_URL", env, "無 DB 模式不得繼承 DATABASE_URL")
        self.assertNotIn("TEST_DATABASE_URL", env, "無 DB 模式不得繼承 TEST_DATABASE_URL")
        self.assertNotIn("PGPASSWORD", env)
        self.assertNotIn("PGHOST", env)

    def test_credentials_not_inherited(self):
        env = probe_child_env(self.HOSTILE)
        for k in ("ALIYUN_API_KEY", "MINIMAX_API_KEY", "VOLC_PLAN_API_KEY",
                  "LIBTV_ACCESS_TOKEN", "OPENAI_API_KEY"):
            self.assertNotIn(k, env, f"憑證 {k} 不得進入子程序")

    def test_probe_passes_logged(self):
        r = run_exec(["--", *PROBE], self.HOSTILE)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        self.assertIn("憑證隔離   : 探針通過", r.stdout)
        # 憑證值不得寫入任何輸出（R2-ENV-02）
        self.assertNotIn("leak-1", r.stdout + r.stderr)
        self.assertNotIn("formal:secret", r.stdout + r.stderr)

    def test_isolation_data_dir_used(self):
        env = probe_child_env({})
        self.assertTrue(env.get("REACH_DATA_DIR", "").startswith(
            ("/var/folders/", "/tmp/", tempfile.gettempdir())),
            f"REACH_DATA_DIR 必須是隔離暫存目錄：{env.get('REACH_DATA_DIR')}")
        self.assertEqual(env.get("APP_ENV"), "test")


def _stub_docker(tmp: Path, behavior: str) -> Path:
    """產生 stub docker 執行檔（PATH 前置用）：可模擬身分不符／run 失敗。"""
    stub = tmp / "bin"
    stub.mkdir(exist_ok=True)
    (stub / "docker").write_text(f"""#!/bin/sh
case "$1" in
  run) [ "{behavior}" = "run_fail" ] && exit 1
       echo stub-cid ;;
  exec)
    if [ "{behavior}" = "identity_mismatch" ]; then
      [ "$2" = "-e" ] && shift 2   # 吃掉 -e PGPASSWORD=...
      echo "WRONG_DB|skl04e_runner|5432"
    else
      exit 1
    fi ;;
  *) exit 0 ;;
esac
""", encoding="utf-8")
    (stub / "docker").chmod(0o755)
    return stub


class EnvGuardWithDbTest(unittest.TestCase):
    """R2-ENV-01 有 DB 模式：fail-closed 負向案例（stub docker，不連任何真 DB）。"""

    def _run_with_stub(self, behavior):
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-envneg-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        stub = _stub_docker(tmp, behavior)
        env = dict(os.environ)
        env["PATH"] = f"{stub}:{env['PATH']}"
        return subprocess.run(["bash", str(EXEC), "--with-db", "--", *PROBE],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")

    def test_identity_mismatch_aborts(self):
        r = self._run_with_stub("identity_mismatch")
        self.assertEqual(r.returncode, 1, "DB 身分不符必須 fail-closed")
        self.assertIn("DB 身分驗證失敗", r.stderr)

    def test_init_failure_aborts_no_fallback(self):
        r = self._run_with_stub("run_fail")
        self.assertEqual(r.returncode, 1, "隔離初始化失敗必須中止，不得 fallback")
        self.assertIn("fail-closed", r.stderr)

    def test_real_container_isolation(self):
        """真實 docker（有才跑）：隔離容器身分驗證＋正式 DB 不可見＋清理。"""
        if not (Path("/usr/local/bin/docker").exists() or Path("/opt/homebrew/bin/docker").exists()):
            self.skipTest("docker 不存在（--with-db 真實案例於有 docker 的機器執行）")
        r = run_exec(["--with-db", "--", *PROBE], {})
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        self.assertIn("DB 身分    : 驗證通過", r.stdout)
        self.assertIn("憑證隔離   : 探針通過", r.stdout)
        self.assertNotIn("55440", r.stdout.split("隔離 DB")[1].splitlines()[0] if "隔離 DB" in r.stdout else "")
        # 清理：不留 skl04e 容器——本輪套件自身的容器（port == DATABASE_URL 的 port）
        # 執行中是預期的；其他 skl04e-pg- 容器才是殘留
        import re as _re
        m = _re.search(r"@127\.0\.0\.1:(\d+)/", os.environ.get("DATABASE_URL", ""))
        own_port = m.group(1) if m else None
        left = subprocess.run(["docker", "ps", "--format", "{{.Names}}"],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace").stdout
        stale = []
        for n in left.splitlines():
            if not n.startswith("skl04e-pg-"):
                continue
            if own_port:
                port_out = subprocess.run(["docker", "port", n, "5432"],
                                          capture_output=True, text=True,
                                          encoding="utf-8", errors="replace").stdout
                ports = {_re.search(r":(\d+)$", l).group(1)
                         for l in port_out.splitlines() if _re.search(r":(\d+)$", l)}
                if own_port in ports:
                    continue  # 本輪容器
            stale.append(n)
        self.assertEqual(stale, [], f"殘留 skl04e 容器：{stale}")


class EnvGuardExitTest(unittest.TestCase):
    """R2-ENV-03：退出碼保留、訊號 cleanup、不動他人資源。"""

    def test_exit_code_preserved(self):
        r = run_exec(["--", "-c", "raise SystemExit(5)"], {})
        self.assertEqual(r.returncode, 5, f"必須保留子程序退出碼：{r.stderr[-300:]}")
        self.assertIn("exit code 5", r.stdout)
        self.assertIn("cleanup    : 完成", r.stdout)

    def test_sigint_runs_cleanup(self):
        env = dict(os.environ)
        p = subprocess.Popen(["bash", str(EXEC), "--", "-c", "import time; time.sleep(60)"],
                             cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding="utf-8", errors="replace", start_new_session=True)
        time.sleep(3)  # 等子程序啟動
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGINT)
        except ProcessLookupError:
            pass  # 子程序已提前結束——cleanup 判定交由下方斷言
        out, _ = p.communicate(timeout=60)
        self.assertIn("cleanup", out, "INT 必須執行 cleanup")
        self.assertIn(str(p.returncode), ("130", "-2"))

    def test_does_not_touch_foreign_resources(self):
        """執行器不得刪除非本輪建立的資源（sentinel 存活）。"""
        with tempfile.TemporaryDirectory(prefix="skl04e-sentinel-") as sdir:
            r = run_exec(["--", *PROBE], {})
            self.assertEqual(r.returncode, 0, r.stderr[-300:])
            self.assertTrue(Path(sdir).exists(), "他人的暫存目錄不得被清理")


if __name__ == "__main__":
    unittest.main()
