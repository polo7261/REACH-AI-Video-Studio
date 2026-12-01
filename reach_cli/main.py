"""reach-video 入口：argparse、JSON 輸出、穩定 exit code。"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

from . import __version__
from .client import Client, CliError, DEFAULT_TIMEOUT, EXIT_CONNECT, EXIT_OK, EXIT_TIMEOUT, EXIT_USAGE
from . import profiles
from .commands import basic, canvas as cv, token as token_cmd


def _mcp_entry(client, args):
    """r2-1：MCP 相依（mcp/anyio/httpx2/…）為選用套件——延遲 import，缺套件給清楚錯誤。"""
    try:
        from .commands import mcp as mcp_cmd
    except ImportError as exc:
        raise CliError(f"MCP 套件未安裝（{exc.name}）：請先 pip install -r requirements.txt",
                       EXIT_USAGE) from None
    return mcp_cmd.main(client, args)


def _positive_float(raw: str) -> float:
    try:
        value = float(raw)
    except ValueError:
        raise argparse.ArgumentTypeError(f"需為數字：{raw!r}") from None
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"需為大於 0 的有限數值：{raw!r}")
    return value


class _JsonParser(argparse.ArgumentParser):
    """參數錯誤也以 JSON 輸出到 stderr（exit 2），讓 Agent 可一致解析。"""

    def error(self, message: str):
        _emit(sys.stderr, {"ok": False, "error": message, "status": None, "usage": self.format_usage().strip()})
        raise SystemExit(EXIT_USAGE)


def build_parser() -> argparse.ArgumentParser:
    p = _JsonParser(prog="reach-video", description="REACH AI Video Studio CLI（輸出一律為 JSON）")
    p.add_argument("--version", action="version", version=f"reach-video {__version__}")
    p.add_argument("--base-url", default=None, help="覆寫連線位址（優先於 profile）")
    p.add_argument("--profile", default=None, help="使用指定連線 profile（單機／Server）")
    p.add_argument("--token-env", default=None, help="覆寫存放 token 的環境變數名稱（預設 REACH_TOKEN；不存明文）")
    p.add_argument("--timeout", type=_positive_float, default=DEFAULT_TIMEOUT, help="單次請求逾時秒數")
    sub = p.add_subparsers(dest="group", required=True, metavar="<command>")

    prof = sub.add_parser("profile", help="連線 profile（單機版／Server 版）").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    pa = prof.add_parser("add", help="新增或更新 profile")
    pa.add_argument("name")
    pa.add_argument("--url", required=True, help="例如 http://10.0.0.5:35350")
    pa.add_argument("--token-env", default="REACH_TOKEN", help="存放 token 的環境變數名稱（不存明文）")
    pa.set_defaults(func=lambda c, a: profiles.add(a.name, a.url, a.token_env), offline=True)
    prof.add_parser("list", help="列出 profile").set_defaults(func=lambda c, a: profiles.listing(), offline=True)
    pu = prof.add_parser("use", help="切換現用 profile")
    pu.add_argument("name")
    pu.set_defaults(func=lambda c, a: profiles.use(a.name), offline=True)
    pr = prof.add_parser("remove", help="刪除 profile")
    pr.add_argument("name")
    pr.set_defaults(func=lambda c, a: profiles.remove(a.name), offline=True)

    sub.add_parser("doctor", help="檢查連線與 Provider 設定").set_defaults(func=basic.doctor)

    proj = sub.add_parser("project", help="專案").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    proj.add_parser("list", help="列出專案").set_defaults(func=basic.project_list)
    g = proj.add_parser("get", help="讀取專案")
    g.add_argument("project_id")
    g.set_defaults(func=basic.project_get)
    c = proj.add_parser("create", help="以一句話建立專案")
    c.add_argument("--idea", required=True)
    c.add_argument("--title", default="")
    c.add_argument("--duration", type=_positive_float, default=24)
    c.add_argument("--ratio", default="16:9")
    c.add_argument("--style", default="電影感寫實")
    c.add_argument("--dry-run", action="store_true", help="只顯示將送出的請求")
    c.set_defaults(func=basic.project_create)

    model = sub.add_parser("model", help="模型／Provider").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    ml = model.add_parser("list", help="列出 Provider 與模型")
    ml.add_argument("--provider", default="", help="只列出指定 Provider id")
    ml.set_defaults(func=basic.model_list)

    job = sub.add_parser("job", help="任務").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    jg = job.add_parser("get", help="查詢任務狀態")
    jg.add_argument("job_id")
    jg.set_defaults(func=basic.job_get)

    tok = sub.add_parser("token", help="PAT 管理（M2-6；需 REACH_EMAIL／REACH_PASSWORD）").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    tk = tok.add_parser("create", help="建立 PAT（明文只在此次回應出現）")
    tk.add_argument("--name", required=True)
    tk.add_argument("--scope", action="append", required=True,
                    help="可重複：--scope project:read（一般專案列表）、--scope director:read（Director 專案）")
    tk.add_argument("--workspace", action="append", help="可重複：限縮工作區（不給＝使用者全部）")
    tk.add_argument("--audience", choices=["reach:api", "reach:mcp"], default=None,
                    help="token 用途（r2 AUTH-07：MCP 工具用 reach:mcp；預設 reach:api）")
    tk.add_argument("--ttl-days", type=_positive_float, default=30, help="有效天數（≤90）")
    tk.set_defaults(func=token_cmd.create)
    tok.add_parser("list", help="列出本人 PAT").set_defaults(func=token_cmd.listing)
    tr = tok.add_parser("revoke", help="撤銷 PAT")
    tr.add_argument("token_id", type=int)
    tr.set_defaults(func=token_cmd.revoke)

    mcp = sub.add_parser("mcp", help="MCP（M2-11）").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    ms = mcp.add_parser("stdio", help="stdio 代理：轉呼叫 http://127.0.0.1:<port>/mcp（帶 REACH_TOKEN）")
    ms.add_argument("--port", type=int, default=None, help="本機 REACH 埠（預設 REACH_PORT 或 35350）")
    ms.add_argument("--base-url", default=None, help="直接指定 /mcp 位址（優先）")
    ms.add_argument("--token-env", default=None, help="存放 PAT 的環境變數（預設 REACH_TOKEN）")
    ms.set_defaults(func=_mcp_entry, offline=True)

    def pid(parser):
        parser.add_argument("project_id")

    def dry(parser):
        parser.add_argument("--dry-run", action="store_true", help="只驗證並顯示結果，不寫入")

    cnv = sub.add_parser("canvas", help="畫布（讀寫與 DAG 驗證，不觸發生成）").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    for name, fn, hlp in (("get", cv.canvas_get, "讀取畫布"), ("validate", cv.canvas_validate, "本地驗證 DAG（含環偵測）")):
        sp = cnv.add_parser(name, help=hlp); pid(sp); sp.set_defaults(func=fn)
    sp = cnv.add_parser("layout", help="依拓撲層級自動排版"); pid(sp); dry(sp); sp.set_defaults(func=cv.canvas_layout)

    nd = sub.add_parser("node", help="畫布節點").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    sp = nd.add_parser("list", help="列出節點"); pid(sp); sp.set_defaults(func=cv.node_list)
    sp = nd.add_parser("add", help="新增節點"); pid(sp)
    sp.add_argument("--kind", required=True, choices=cv.dag.NODE_KINDS)
    sp.add_argument("--title", default=""); sp.add_argument("--prompt", default=""); sp.add_argument("--model", default="")
    sp.add_argument("--x", type=float, default=0); sp.add_argument("--y", type=float, default=0)
    dry(sp); sp.set_defaults(func=cv.node_add)
    sp = nd.add_parser("remove", help="刪除節點（連同其連線）"); pid(sp); sp.add_argument("node_id"); dry(sp); sp.set_defaults(func=cv.node_remove)

    ed = sub.add_parser("edge", help="畫布連線").add_subparsers(dest="cmd", required=True, metavar="<sub>")
    for name, fn, hlp in (("add", cv.edge_add, "新增連線（成環會被拒絕）"), ("remove", cv.edge_remove, "刪除連線")):
        sp = ed.add_parser(name, help=hlp); pid(sp); sp.add_argument("src"); sp.add_argument("dst"); dry(sp); sp.set_defaults(func=fn)
    return p


def _emit(stream, payload: dict) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return EXIT_OK if exc.code in (0, None) else EXIT_USAGE
    conn = None
    try:
        # profile 管理不依賴現用連線，損壞的 profile 才能被修復或刪除
        conn = (
            {"base_url": "", "token_env": "REACH_TOKEN", "profile": None, "mode": None}
            if getattr(args, "offline", False)
            else profiles.resolve(args.base_url, args.profile)
        )
        if getattr(args, "token_env", None):
            conn["token_env"] = args.token_env
        client = Client(conn["base_url"], args.timeout, os.environ.get(conn["token_env"], ""))
        client.mode, client.profile = conn["mode"], conn["profile"]
        _emit(sys.stdout, {"ok": True, "data": args.func(client, args)})
        return EXIT_OK
    except CliError as exc:
        err = {"ok": False, "error": exc.message, "status": exc.status}
        if conn and conn["mode"]:
            err["mode"] = conn["mode"]
        if exc.code in (EXIT_CONNECT, EXIT_TIMEOUT):
            err["hint"] = (
                "單機版請先啟動 REACH（start.command）"
                if conn and conn["mode"] == "local"
                else "確認 Server 位址、服務狀態與防火牆（埠預設 35350）"
            )
        _emit(sys.stderr, err)
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
