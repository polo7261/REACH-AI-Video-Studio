"""SKL-04E r7 安全收尾（F1／F2／F3）——針對 Codex r6 Delta Review 發現的負向控制。

F1（r6 review 發現）：巢狀 marker 洩漏探針舊判準「rc != 0 即 blocked」無法區分
EPERM／ETIMEDOUT／ECONNREFUSED——r7 判準：**只有 EPERM（rc=0）= 隔離證明**；
探針逾時必須 FAIL；SKL04_NET_SANDBOX 僅為流程識別，不是授權憑據。

F2：隔離目錄改「受控私有暫存根 PRIVROOT＋絕對路徑 mktemp」——PATH 污染免疫；
資源必須位於 PRIVROOT 內；birth/inode/canonical 守衛保留為縱深驗證。

F3：bash 3.2 裸 $var 緊跟多位元組黏字 bug 修復——雙版本實測（非僅 bash -n）。

所有負向實驗只在審查／測試專屬暫存（tempfile）內執行；探針一律 TEST-NET
或本機迴圈位址，不得觸及正式 LAN／Provider／服務。
"""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXEC = ROOT / "tools" / "skl04_test_env.sh"
FREEZE = ROOT / "tools" / "skl04e_freeze_check.sh"
BASH32 = "/bin/bash"
PY = "/Users/sky/REACH-AI-Video-Studio/.venv/bin/python"
PROBE = ["unittest", "tests.test_config_data_dir"]  # 輕量、無 DB、無網路


def _candidate_args():
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    tree = subprocess.run(["git", "write-tree"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    return ["--expect-commit", sha, "--expect-tree", tree]


EXPECT_ARGS = _candidate_args()


def _bash5():
    """回傳一個 bash >= 4 的絕對路徑（本機主要 shell）。"""
    v = subprocess.run(["bash", "-c", "echo $BASH_VERSION"],
                       capture_output=True, text=True).stdout.strip()
    major = int(v.split(".")[0]) if v else 0
    if major >= 4:
        return "bash"
    return BASH32


# r7 探針 host 覆寫（僅測試鉤；一律 TEST-NET 或本機，絕不指向正式服務）：
#   預設 203.0.113.7（TEST-NET-3，實機上不可路由 → 沙箱外為 ETIMEDOUT）
#   198.51.100.1（TEST-NET-2，blackhole → ETIMEDOUT）
#   127.0.0.1（本機迴圈未開 port → ECONNREFUSED）
PROBE_HOST_ENV = "SKL04_PROBE_HOST"


def run_exec(args, env_extra=None, timeout=180, bash="bash"):
    env = dict(os.environ)
    env.update(env_extra or {})
    return subprocess.run([bash, str(EXEC), *EXPECT_ARGS, *args],
                          cwd=ROOT, env=env, capture_output=True,
                          text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- F1


class F1NetworkProbeTest(unittest.TestCase):
    """F1：巢狀 marker 探針的 errno 判準與 fail-closed。"""

    def _mk_stub(self, tmp):
        stub = tmp / "bin"
        stub.mkdir(exist_ok=True)
        return stub

    def _mktemp_stub(self, tmp):
        """SKL04_MKTEMP_BIN stub：PRIVROOT／ERRLOG 走真 mktemp；data-* 走真 mktemp。"""
        stub = self._mk_stub(tmp)
        (stub / "mktemp").write_text(
            '#!/bin/sh\ncase "$*" in\n'
            '  *) exec /usr/bin/mktemp "$@" ;;\nesac\n', encoding="utf-8")
        (stub / "mktemp").chmod(0o755)
        return str(stub / "mktemp")

    def test_f1_1_forged_marker_no_outer_sandbox_aborts(self):
        """情境 1＋2：偽造 marker 且無外層 sandbox → 巢狀探針裸連 TEST-NET
        → 實機 ETIMEDOUT（逾時）→ 逾時必須 FAIL（不得如 r6 誤判 blocked）。"""
        r = run_exec(["--", *PROBE], {"SKL04_NET_SANDBOX": "1"}, timeout=120)
        self.assertNotEqual(r.returncode, 0, "偽造 marker 必須 fail-closed")
        self.assertIn("無法實證", r.stderr)
        self.assertIn("ETIMEDOUT", r.stderr + r.stdout,
                      "必須能區分出 ETIMEDOUT（而非誤判 blocked）")
        self.assertNotIn("▶ 執行       :", r.stdout, "隔離未實證不得啟動測試")

    def test_f1_2_probe_timeout_fails(self):
        """情境 2（獨立驗證）：探針對 blackhole（TEST-NET-2）必須逾時 FAIL。"""
        r = run_exec(["--", *PROBE],
                     {"SKL04_NET_SANDBOX": "1", PROBE_HOST_ENV: "198.51.100.1"},
                     timeout=120)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ETIMEDOUT", r.stderr + r.stdout)

    def test_f1_3_probe_refused_fails(self):
        """情境 3：偽造 marker＋connection refused（本機迴圈未開 port）
        → refused 不得視為隔離證明 → FAIL。"""
        r = run_exec(["--", *PROBE],
                     {"SKL04_NET_SANDBOX": "1", PROBE_HOST_ENV: "127.0.0.1"},
                     timeout=120)
        self.assertNotEqual(r.returncode, 0, "ECONNREFUSED 必須 FAIL")
        self.assertIn("ECONNREFUSED", r.stderr + r.stdout)

    def test_f1_4_real_sandbox_eperm_passes(self):
        """情境 4：真實外層 sandbox＋探針 EPERM → 隔離實證 PASS（正向控制）。"""
        profile = ('(version 1)(allow default)(deny network*)'
                   '(allow network-bind)(allow network-inbound)'
                   '(allow network-outbound (remote tcp "localhost:*"))')
        code = ("import socket,errno;"
                "s=socket.socket();s.settimeout(8);"
                "rc=s.connect_ex(('203.0.113.7',9));"
                "raise SystemExit(0 if rc==errno.EPERM else 7)")
        r = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, PY, "-c", code],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, f"沙箱內探針必須 EPERM：{r.returncode} {r.stderr[-200:]}")

    def test_f1_5_subprocess_inherits_isolation(self):
        """情境 5：子程序繼承隔離——沙箱內 spawn 的子探針同樣 EPERM。"""
        profile = ('(version 1)(allow default)(deny network*)'
                   '(allow network-bind)(allow network-inbound)'
                   '(allow network-outbound (remote tcp "localhost:*"))')
        parent = ("import subprocess,sys;"
                  "r=subprocess.run([sys.executable,'-c',"
                  "'import socket,errno;s=socket.socket();s.settimeout(8);"
                  "rc=s.connect_ex((\\'203.0.113.7\\',9));"
                  "raise SystemExit(0 if rc==errno.EPERM else 7)']);"
                  "raise SystemExit(r.returncode)")
        r = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, PY, "-c", parent],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, "子程序必須繼承隔離（子探針 EPERM）")

    def test_f1_6_nested_executor_real_sandbox_passes(self):
        """情境 6：真外層沙箱＋真 marker → 巢狀執行器隔離驗證 PASS 並正常執行。"""
        profile = ('(version 1)(allow default)(deny network*)'
                   '(allow network-bind)(allow network-inbound)'
                   '(allow network-outbound (remote tcp "localhost:*"))')
        env = dict(os.environ)
        env["SKL04_NET_SANDBOX"] = "1"
        mt = self._mktemp_stub(Path(tempfile.mkdtemp(prefix="skl04e-f1nest-")))
        self.addCleanup(lambda: subprocess.run(
            ["bash", "-c", f"rm -rf {mt.rsplit('/',1)[0]}"]))
        env["SKL04_MKTEMP_BIN"] = mt
        r = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile,
                            "bash", str(EXEC), *EXPECT_ARGS, "--", *PROBE],
                           cwd=ROOT, env=env, capture_output=True,
                           text=True, timeout=180,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, f"真沙箱＋真 marker 必須通過：{r.stderr[-400:]}")
        self.assertIn("EPERM 實證 PASS", r.stdout)
        self.assertIn("▶ 執行       :", r.stdout)

    def test_f1_7_sandbox_tool_unavailable_fails(self):
        """情境 7：隔離工具（sandbox-exec）不可用 → fail-closed，禁止後續測試。"""
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-f1nobox-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        stub = self._mk_stub(tmp)
        (stub / "sandbox-exec").write_text("#!/bin/sh\nexit 127\n", encoding="utf-8")
        (stub / "sandbox-exec").chmod(0o755)
        env = dict(os.environ)
        env["PATH"] = f"{stub}:{env['PATH']}"
        r = subprocess.run(["bash", str(EXEC), *EXPECT_ARGS, "--", *PROBE],
                           cwd=ROOT, env=env, capture_output=True,
                           text=True, timeout=120,
                           encoding="utf-8", errors="replace")
        self.assertNotEqual(r.returncode, 0, "sandbox-exec 不可用必須 fail-closed")
        self.assertIn("fail-closed", r.stderr)
        self.assertNotIn("▶ 執行       :", r.stdout)


# ---------------------------------------------------------------- F2


class F2TempDirOwnershipTest(unittest.TestCase):
    """F2：受控私有暫存根＋絕對路徑 mktemp——既有空目錄／PATH 污染／symlink 全拒。"""

    def _stub_mktemp(self, tmp, data_branch):
        """SKL04_MKTEMP_BIN stub：skl04-run-*（PRIVROOT）走真 mktemp 並把路徑
        寫入 tmp/privroot；data-* 套 data_branch（可引用 $p＝PRIVROOT）。"""
        stub = tmp / "bin"
        stub.mkdir(exist_ok=True)
        script = ('#!/bin/sh\ncase "$*" in\n'
                  '# r7：data-* 分支必須在最前——PRIVROOT 路徑本身含 skl04-run-\n'
                  f'  *data-*) p="$(cat "$tmpd/privroot")"; {data_branch}\n   ;;\n'
                  '  *skl04-run-*) p="$(/usr/bin/mktemp -d "${TMPDIR:-/tmp}skl04-run-XXXXXXXXXX")";'
                  ' echo "$p" > "$tmpd/privroot"; echo "$p" ;;\n'
                  '  *) exec /usr/bin/mktemp "$@" ;;\n'
                  'esac\n')
        (stub / "mktemp").write_text(script, encoding="utf-8")
        (stub / "mktemp").chmod(0o755)
        return str(stub / "mktemp")

    def _run(self, tmp, extra_env):
        env = dict(os.environ)
        env.update(extra_env)
        env["tmpd"] = str(tmp)
        return subprocess.run(["bash", str(EXEC), *EXPECT_ARGS, "--", *PROBE],
                              cwd=ROOT, env=env, capture_output=True,
                              text=True, timeout=180,
                              encoding="utf-8", errors="replace")

    def test_f2_1_and_2_preexisting_empty_dir_rejected(self):
        """情境 1＋2：stub 回「既有空目錄（<300s）」→ 必須拒絕（r6 缺口消除）；
        目錄與 sentinel 存活（情境 6）。"""
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-f2pre-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        pre = tmp / "preexisting-empty"
        pre.mkdir()
        (pre / "sentinel.txt").write_text("DO-NOT-DELETE", encoding="utf-8")
        mt = self._stub_mktemp(tmp, f'echo "{pre}"')
        r = self._run(tmp, {"SKL04_MKTEMP_BIN": mt})
        self.assertEqual(r.returncode, 1, "既有空目錄必須拒絕")
        self.assertIn("不在本輪私有暫存根內", r.stderr, f"須帶 F2 拒因：{r.stderr[-300:]}")
        self.assertTrue(pre.is_dir(), "既有目錄不得被刪")
        self.assertTrue((pre / "sentinel.txt").exists(), "sentinel 不得被刪")

    def test_f2_3_path_pollution_ignored(self):
        """情境 3：PATH 污染（stub mktemp 在 PATH 前端）→ 執行器無視之（用絕對路徑）
        → 正常執行且 stub 未被呼叫（標記檔不存在）。"""
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-f2path-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        stub = tmp / "bin"
        stub.mkdir()
        (stub / "mktemp").write_text(
            '#!/bin/sh\necho POLLUTED > "$tmpd/polluted"; echo /nonexistent/xyz\n',
            encoding="utf-8")
        (stub / "mktemp").chmod(0o755)
        env = dict(os.environ)
        env["PATH"] = f"{stub}:{env['PATH']}"
        env["tmpd"] = str(tmp)
        env.pop("SKL04_MKTEMP_BIN", None)
        r = subprocess.run(["bash", str(EXEC), *EXPECT_ARGS, "--", *PROBE],
                           cwd=ROOT, env=env, capture_output=True,
                           text=True, timeout=180,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, f"PATH 污染必須被無視（正常執行）：{r.stderr[-300:]}")
        self.assertFalse((tmp / "polluted").exists(), "PATH stub 不得被呼叫")

    def test_f2_4_symlink_rejected_sentinel_kept(self):
        """情境 4＋6：stub 回 symlink（指向含 sentinel 目錄）→ 拒絕＋sentinel 存活。"""
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-f2sym-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        tgt = tmp / "symtarget"
        tgt.mkdir()
        (tgt / "sentinel.txt").write_text("KEEP", encoding="utf-8")
        lnk = tmp / "symlink-data"
        lnk.symlink_to(tgt)
        mt = self._stub_mktemp(tmp, f'echo "{lnk}"')
        r = self._run(tmp, {"SKL04_MKTEMP_BIN": mt})
        self.assertEqual(r.returncode, 1)
        self.assertIn("不在本輪私有暫存根內", r.stderr)
        self.assertTrue((tgt / "sentinel.txt").exists(), "sentinel 不得被刪")

    def test_f2_5_identity_swap_refuses_delete(self):
        """情境 5：執行中替換 DATA_DIR（inode 變）→ cleanup 身分比對不符 → 拒刪
        → 替換後內容存活＋執行器 rc 非零（r7：cleanup 拒刪不得回報 rc=0）。"""
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-f2swap-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        mt = self._stub_mktemp(tmp, 'd="$p/data-swap"; mkdir -p "$d"; echo flag5 > "$tmpd/flag5"; echo "$d"')
        # watcher（測試端進程樹外）：見 flag5 → 替換 DATA_DIR（inode 變）
        watch = subprocess.Popen(
            ["bash", "-c",
             f'while [ ! -f "{tmp}/flag5" ]; do sleep 0.05; done; '
             f'p=$(cat "{tmp}/privroot"); rm -rf "$p/data-swap"; mkdir -p "$p/data-swap"; '
             f'echo injected > "$p/data-swap/inject.txt"'],
            cwd=str(tmp))
        try:
            r = self._run(tmp, {"SKL04_MKTEMP_BIN": mt})
        finally:
            watch.kill()
        self.assertNotEqual(r.returncode, 0, "cleanup 拒刪時不得回報 rc=0")
        self.assertIn("cleanup 拒絕", r.stderr + r.stdout, "須帶身分不符訊息")
        privroot = (tmp / "privroot").read_text().strip()
        self.assertTrue(Path(privroot, "data-swap", "inject.txt").exists(),
                        "替換後資源不得被刪（所有權保護）")


# ---------------------------------------------------------------- F3


class F3BashCompatibilityTest(unittest.TestCase):
    """F3：bash 3.2 與 bash 5.x 雙版本**實際執行**（非僅 bash -n）。"""

    def test_f3_1_full_run_bash32_passes(self):
        r = run_exec(["--", *PROBE], {}, timeout=180, bash=BASH32)
        self.assertEqual(r.returncode, 0, f"3.2 正常路徑必須 PASS：{r.stderr[-400:]}")
        self.assertIn("▶ cleanup    : 完成（rc=0）", r.stdout)

    def test_f3_2_full_run_bash5_passes(self):
        r = run_exec(["--", *PROBE], {}, timeout=180, bash=_bash5())
        self.assertEqual(r.returncode, 0, f"5.x 正常路徑必須 PASS：{r.stderr[-400:]}")
        self.assertIn("▶ cleanup    : 完成（rc=0）", r.stdout)

    def test_f3_3_negative_fail_bash32(self):
        """3.2 下負向控制正確 FAIL（freeze_check 錯 expected → rc=1）。"""
        tree = subprocess.run(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
        r = subprocess.run([BASH32, str(FREEZE), str(ROOT),
                            "--expect-commit", "0" * 40, "--expect-tree", tree],
                           cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 1, "3.2 下負向必須 FAIL（rc=1）")

    def test_f3_4_rc90_bash32(self):
        """3.2 下測後 Freeze rc=90 實際觸發並傳遞（watcher 注入 probe）。"""
        self._rc90_with(BASH32)

    def test_f3_5_rc90_bash5(self):
        """5.x 下測後 Freeze rc=90 實際觸發並傳遞。"""
        self._rc90_with(_bash5())

    def _rc90_with(self, bash):
        tmp = Path(tempfile.mkdtemp(prefix="skl04e-f3rc90-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        stub = tmp / "bin"
        stub.mkdir()
        (stub / "mktemp").write_text(
            '#!/bin/sh\ncase "$*" in\n'
            '  *data-*) p="$(cat "$tmpd/privroot")"; d="$p/data-$$"; mkdir -p "$d"; echo "$d" ;;\n'
            '  *skl04-run-*) p="$(/usr/bin/mktemp -d "${TMPDIR:-/tmp}skl04-run-XXXXXXXXXX")";'
            ' echo "$p" > "$tmpd/privroot"; echo flag90 > "$tmpd/flag90"; echo "$p" ;;\n'
            '  *) exec /usr/bin/mktemp "$@" ;;\n'
            'esac\n', encoding="utf-8")
        (stub / "mktemp").chmod(0o755)
        env = dict(os.environ)
        env["SKL04_MKTEMP_BIN"] = str(stub / "mktemp")
        env["tmpd"] = str(tmp)
        watch = subprocess.Popen(
            ["bash", "-c",
             f'while [ ! -f "{tmp}/flag90" ]; do sleep 0.05; done; '
             f'echo probe > "{ROOT}/zzz_r7_rc90_probe.py"'],
            cwd=str(tmp))
        try:
            r = subprocess.run([bash, str(EXEC), *EXPECT_ARGS, "--", *PROBE],
                               cwd=ROOT, env=env, capture_output=True,
                               text=True, timeout=180,
                               encoding="utf-8", errors="replace")
        finally:
            watch.kill()
            try:
                (ROOT / "zzz_r7_rc90_probe.py").unlink()
            except FileNotFoundError:
                pass
        self.assertEqual(r.returncode, 90,
                         f"{bash} 下測後 Freeze 必須 rc=90：rc={r.returncode}\n{r.stderr[-400:]}")
        self.assertIn("測後 Freeze FAIL", r.stderr)
        self.assertEqual(subprocess.run(["git", "status", "--short"], cwd=ROOT,
                                        capture_output=True, text=True).stdout.strip(),
                         "", "rc=90 實驗後 worktree 必須乾淨")


if __name__ == "__main__":
    unittest.main()
