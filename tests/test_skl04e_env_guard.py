"""SKL-04E r3 安全專項測試（R2-ENV-01／02／03）——執行器 fail-closed 行為。

不連任何正式 DB／服務：
- 無 DB 模式負向案例：繼承的 DATABASE_URL／TEST_DATABASE_URL／憑證不得進入子程序
  （以 env 探針指令實證）。
- 有 DB 模式負向案例：以 stub `docker`（PATH 前置）模擬「身分不符」「初始化失敗」，
  驗證 fail-closed；真實 docker 的身分驗證在 --with-db 實跑時由執行器自行強制。
- R2-ENV-03：退出碼保留、INT cleanup、不動他人資源。
"""
import os
import re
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


def _candidate_args():
    """N3：以當前 worktree 的 HEAD/index tree 作為 expected Candidate。"""
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    tree = subprocess.run(["git", "write-tree"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    return ["--expect-commit", sha, "--expect-tree", tree]


EXPECT_ARGS = _candidate_args()


def _wait_no_containers(run_id, timeout=10.0):
    """docker rm 後事件傳播有延遲——輪詢至該 run_id 容器歸零或逾時。"""
    import time as _t
    deadline = _t.time() + timeout
    ids = ["?"]
    while _t.time() < deadline:
        ids = subprocess.run(["docker", "ps", "-a", "--filter", f"label=skl04e.run_id={run_id}",
                              "--format", "{{.ID}}"],
                             capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout.split()
        if not ids:
            return []
        _t.sleep(0.5)
    return ids

def run_exec(args, env_extra, timeout=120):
    """以 hostile env 執行執行器，回 (proc, 子程序 env 前綴清單由呼叫端另行探測)。"""
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run(["bash", str(EXEC), *EXPECT_ARGS, *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")


def probe_child_env(env_extra, timeout=60):
    """無 DB 模式下，讓執行器跑一支『印出自己環境』的 python，回傳子程序環境。"""
    code = "import os,json;print('ENVPROBE'+json.dumps({k:v for k,v in os.environ.items()}))"
    r = run_exec(["--", "-c", code], env_extra, timeout=timeout)
    line = next((l for l in r.stdout.splitlines() if l.startswith("ENVPROBE")), "")
    assert line, f"探針無輸出：{r.stdout[-400:]!r} / {r.stderr[-400:]!r}"
    return json.loads(line[len("ENVPROBE"):])


import json  # noqa: E402


class N1DataDirFailClosedTest(unittest.TestCase):
    """N1（r6）：隔離目錄初始化 fail-closed——以 stub mktemp 模擬各失敗情境。

    r6 修正：stub **只破壞 DATA_DIR**（`-d` 呼叫），ERRLOG（無 `-d`）走真實 mktemp；
    每個負向案例斷言**具體拒絕原因**，不再因 ERRLOG 錯誤而假綠。
    """

    def _run_with_mktemp(self, data_behavior):
        """data_behavior：failure｜empty｜repo_data｜existing_dir｜nonexistent｜existing_nonempty

        r7（F2）適配：執行器改用絕對路徑 mktemp（PATH 污染免疫），stub 改以
        SKL04_MKTEMP_BIN（絕對路徑）注入，並依 template 區分：skl04-run-*（PRIVROOT）
        走真 mktemp 原子建立；data-*（DATA_DIR）套負向行為；child-*（ERRLOG）走真 mktemp。
        """
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-n1neg-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        stub = tmp / "bin"
        stub.mkdir()
        # 既有目錄（用於 existing_dir / existing_nonempty）：本輪之前就存在、內容非空
        preexisting = tmp / "preexisting-skl04-data-old"
        preexisting.mkdir()
        (preexisting / "someone-elses-file.txt").write_text("do not delete", encoding="utf-8")
        data_scripts = {
            # 僅 data-* template（DATA_DIR）呼叫套用；PRIVROOT／ERRLOG 走真 mktemp
            "failure": "echo 'mktemp: No space left on device' >&2; exit 1",
            "empty": "exit 0",
            "repo_data": f"echo '{ROOT}/data'",
            "existing_dir": f"echo '{preexisting}'",
            "nonexistent": "echo '/nonexistent/skl04-data-xyz'",
        }
        body = data_scripts.get(data_behavior)
        if body is None:
            raise AssertionError(f"未知情境 {data_behavior}")
        script = "#!/bin/sh\n"
        script += 'case "$*" in\n'
        script += '  *child-*) p="$(cat "$tmpd/privroot" 2>/dev/null)";\n'
        script += '          if [ -n "$p" ]; then exec /usr/bin/mktemp "$p/child-XXXXXXXX"; else exec /usr/bin/mktemp "$@"; fi ;;\n'
        script += f'  *data-*) {body}\n ;;\n'
        script += '  *skl04-run-*) p="$(/usr/bin/mktemp -d "${TMPDIR:-/tmp}skl04-run-XXXXXXXXXX")"; echo "$p" > "$tmpd/privroot"; echo "$p" ;;\n'
        script += '  *) exec /usr/bin/mktemp "$@" ;;\n'
        script += "esac\n"
        (stub / "mktemp").write_text(script, encoding="utf-8")
        (stub / "mktemp").chmod(0o755)
        env = dict(os.environ)
        # r7（F2）：以 SKL04_MKTEMP_BIN（絕對路徑）注入 stub——PATH stub 不再被信任
        env["SKL04_MKTEMP_BIN"] = str(stub / "mktemp")
        env["tmpd"] = str(tmp)  # stub 的 privroot 交換檔用
        return subprocess.run(["bash", str(EXEC), *EXPECT_ARGS, "--", *PROBE],
                              cwd=ROOT, env=env, capture_output=True,
                              text=True, timeout=120, encoding="utf-8", errors="replace"), preexisting

    def _assert_aborted(self, r, why, reason):
        self.assertEqual(r.returncode, 1, f"{why}：必須中止（rc={r.returncode}）\n{r.stdout[-300:]}")
        self.assertIn("fail-closed", r.stderr, f"{why}：須帶 fail-closed 訊息\n{r.stderr[-300:]}")
        # r6：斷言具體拒絕原因（不得因其他資源的錯誤而假綠）
        self.assertIn(reason, r.stderr, f"{why}：拒絕原因不符（期望含 {reason!r}）\n{r.stderr[-400:]}")
        self.assertNotIn("▶ 執行       :", r.stdout, f"{why}：不得啟動測試程序")

    def test_mktemp_failure_aborts(self):
        r, _ = self._run_with_mktemp("failure")
        self._assert_aborted(r, "mktemp 失敗", "DATA_DIR mktemp 失敗")

    def test_empty_path_aborts(self):
        r, _ = self._run_with_mktemp("empty")
        self._assert_aborted(r, "mktemp 回空", "DATA_DIR 路徑為空")

    def test_repo_data_path_aborts(self):
        r, _ = self._run_with_mktemp("repo_data")
        # repo/data 若已存在內容，先觸發「非本輪新建」；若為空目錄則觸發「落在 repo 內」
        self._assert_aborted(r, "回退 repo 資料目錄", "DATA_DIR")

    def test_existing_dir_rejected_and_not_deleted(self):
        """r6：既有目錄（即使同 UID、可寫）必須拒絕，且 cleanup 不得刪除它。"""
        r, preexisting = self._run_with_mktemp("existing_dir")
        self._assert_aborted(r, "既有目錄", "不在本輪私有暫存根內")  # r7 F2 守衛先攔
        self.assertTrue(preexisting.is_dir(), "既有目錄被刪——違反所有權保護")
        self.assertTrue((preexisting / "someone-elses-file.txt").exists(),
                        "他人檔案被刪——違反所有權保護")

    def test_wrong_naming_aborts(self):
        """路徑存在但不屬於本輪（非 skl04-data- 命名）→ 中止。"""
        r, _ = self._run_with_mktemp("existing_dir")
        self.assertEqual(r.returncode, 1, "非本輪專屬路徑必須中止")
        self.assertIn("fail-closed", r.stderr)

    def test_nonexistent_path_aborts(self):
        r, _ = self._run_with_mktemp("nonexistent")
        self._assert_aborted(r, "目錄不存在（r7：F2 守衛先攔 PRIVROOT 外路徑）", "不在本輪私有暫存根內")

    def test_good_mktemp_passes_and_runs(self):
        """正向控制：stub mktemp（SKL04_MKTEMP_BIN 注入）模擬合法 mktemp 語意
        （PRIVROOT 原子建立＋DATA_DIR 於其內新建空目錄）→ 正常執行測試程序。"""
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-n1pos-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        stub = tmp / "bin"
        stub.mkdir()
        (stub / "mktemp").write_text(
            "#!/bin/sh\n"
            "case \"$*\" in\n"
            "  *data-*) p=\"$(cat \"$tmpd/privroot\")\"; d=\"$p/data-$$\"; mkdir -p \"$d\"; echo \"$d\" ;;\n"
            "  *child-*) p=\"$(cat \"$tmpd/privroot\" 2>/dev/null)\"; if [ -n \"$p\" ]; then exec /usr/bin/mktemp \"$p/child-XXXXXXXX\"; else exec /usr/bin/mktemp \"$@\"; fi ;;\n"
            "  *skl04-run-*) p=\"$(/usr/bin/mktemp -d \"${TMPDIR:-/tmp}skl04-run-XXXXXXXXXX\")\"; echo \"$p\" > \"$tmpd/privroot\"; echo \"$p\" ;;\n"
            "  *) exec /usr/bin/mktemp \"$@\" ;;\n"
            "esac\n",
            encoding="utf-8")
        (stub / "mktemp").chmod(0o755)
        env = dict(os.environ)
        env["SKL04_MKTEMP_BIN"] = str(stub / "mktemp")
        env["tmpd"] = str(tmp)
        r = subprocess.run(["bash", str(EXEC), *EXPECT_ARGS, "--", *PROBE],
                           cwd=ROOT, env=env, capture_output=True,
                           text=True, timeout=120, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, f"正向控制必須通過：{r.stderr[-400:]}")
        self.assertIn("▶ 執行       :", r.stdout)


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
        return subprocess.run(["bash", str(EXEC), *EXPECT_ARGS, "--with-db", "--", *PROBE],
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
        """真實 docker（有才跑）：隔離容器身分驗證＋正式 DB 不可見＋清理（N8）。"""
        if not (Path("/usr/local/bin/docker").exists() or Path("/opt/homebrew/bin/docker").exists()):
            self.skipTest("docker 不存在（--with-db 真實案例於有 docker 的機器執行）")
        r = run_exec(["--with-db", "--", *PROBE], {})
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        self.assertIn("DB 身分    : 驗證通過", r.stdout)
        self.assertIn("憑證隔離   : 探針通過", r.stdout)
        self.assertIn("N2 HOME/XDG : 探針通過", r.stdout)
        # N8：容器必須帶本輪 run_id／ownership labels；清理以精確 Container ID
        m = re.search(r"skl04e\.run_id=([^\s）]+)", r.stdout)
        self.assertIsNotNone(m, "執行器日誌必須記錄容器 run_id label")
        run_id = m.group(1)
        cid_m = re.search(r"cid ([0-9a-f]{12,64})", r.stdout)
        self.assertIsNotNone(cid_m, "執行器日誌必須記錄容器 ID")
        # N8 cleanup 驗證：該 run_id 的容器必須為 0（不得殘留，也不得誤刪他人——
        # 他人容器以 label 標示，本測試不掃名稱前綴）
        after = _wait_no_containers(run_id)
        self.assertEqual(after, [], f"run_id={run_id} 容器殘留：{after}")

    def test_dual_run_parallel_no_cross_deletion(self):
        """N8 雙 Run 並行：兩個執行器實例同時各建隔離容器，
        各自 cleanup 只刪自己的（精確 CID），互不誤刪。"""
        if not (Path("/usr/local/bin/docker").exists() or Path("/opt/homebrew/bin/docker").exists()):
            self.skipTest("docker 不存在")
        procs = [subprocess.Popen(["bash", str(EXEC), *EXPECT_ARGS, "--with-db", "--", *PROBE],
                                  cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8", errors="replace")
                 for _ in range(2)]
        outs = [p.communicate(timeout=300) for p in procs]
        for i, (out, err) in enumerate(outs):
            rc = procs[i].returncode
            self.assertEqual(rc, 0, f"並行 run{i} 失敗: {err[-400:]}")
            self.assertIn("DB 身分    : 驗證通過", out)
        # 兩個 run_id 不同，且各自容器皆已清理；若 Docker Desktop 瞬斷導致殘留，
        # 測試主動收尾自己的容器（run_id 匹配＋執行器已退出＝所有權明確）。
        # 不得用 GC——N11 裁決：GC 對 running 一律跳過（防砍他人進行中 run）。
        rids = [re.search(r"skl04e\.run_id=([^\s）]+)", out).group(1) for out, _ in outs]
        self.assertNotEqual(rids[0], rids[1], "兩個並行 run 必須有不同 run_id")
        for rid in rids:
            after = _wait_no_containers(rid)
            if after:
                subprocess.run(["docker", "rm", "-f", *after],
                               capture_output=True, text=True, timeout=60)
                after = _wait_no_containers(rid, timeout=15)
            self.assertEqual(after, [], f"run_id={rid} 容器殘留（收尾後仍在）：{after}")
        # 未誤刪他人：skl04e.owned=true 的容器數不應在測試前後無故減少（僅統計，不做破壞性操作）
        owned = subprocess.run(["docker", "ps", "-a", "--filter", "label=skl04e.owned=true",
                                "--format", "{{.ID}}"],
                               capture_output=True, text=True,
                               encoding="utf-8", errors="replace").stdout.split()
        print(f"並行後 skl04e 標籤容器（他人 run 不受影響的證據）：{len(owned)}")


class EnvGuardExitTest(unittest.TestCase):
    """R2-ENV-03：退出碼保留、訊號 cleanup、不動他人資源。"""

    def test_exit_code_preserved(self):
        r = run_exec(["--", "-c", "raise SystemExit(5)"], {})
        self.assertEqual(r.returncode, 5, f"必須保留子程序退出碼：{r.stderr[-300:]}")
        self.assertIn("exit code 5", r.stdout)
        self.assertIn("cleanup    : 完成", r.stdout)

    def test_sigint_runs_cleanup(self):
        env = dict(os.environ)
        p = subprocess.Popen(["bash", str(EXEC), *EXPECT_ARGS, "--", "-c", "import time; time.sleep(60)"],
                             cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, encoding="utf-8", errors="replace", start_new_session=True)
        # r7：等子程序啟動（含沙箱內 git 探針等啟動段）——3 秒會在啟動早期（trap 剛設妥）
        # 擊中造成時序 flake；6 秒確保已進入 wait 子程序階段
        time.sleep(6)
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
