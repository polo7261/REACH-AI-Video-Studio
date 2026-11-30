# S2a 複審 Codex r2（最後一輪，D46）

對象：s2a/impl 工作樹現況（3537dfa＋D46 修復，未提交 diff 在文末）。

## 任務
1. 逐項驗證 Codex r1 的 3 個 P2 是否關閉：
   P2-1 test_authz_matrix：是否真的從 app.url_map 逐路由產請求、對 A/B/C/D 實打 test client、斷言 404/403/2xx；無 @requires 宣告的新路由是否會讓測試失敗。
   P2-2 併發測試：使用者是否「先建好但不建 workspace」、兩 thread 用 threading.Barrier 同起跑呼叫 get-or-create、斷言最後只 1 筆 personal workspace。
   P2-3 列表 ?workspace_id：成員指定本人 workspace → 只回該區；非成員或不存在 → 404（不是 200 空陣列）；/api/projects 與 /api/assets 是否一致。
2. 檢查修復 diff 是否引入新問題（授權繞過、洩漏、行為退化）。
3. 修復中發現並已一併修正：_ws_enforce 對 system:admin/account:admin 原本不擋（api_comfy_import 任何登入者可打）→ 已集中在 gate 擋。請複查此改動的正確性與副作用。
4. 結尾第一行輸出 VERDICT: PASS 或 VERDICT: FAIL，並逐項標示 r1 3 項「已關閉／未關閉」。只讀不改。

## 修復 diff（未提交，相對 3537dfa）
```diff
diff --git a/app.py b/app.py
index eaf75fd..d5f2e48 100644
--- a/app.py
+++ b/app.py
@@ -110,6 +110,11 @@ def _ws_enforce():
         if wid is None:  # C1：同上，來源未標記 → fail-closed
             raise ws.not_found()
         ws.authorize("read", wid)
+    elif policy in ("system:admin", "account:admin"):
+        # D46（矩陣 P2-1 抓漏）：admin 類政策不得只靠 handler 自查（api_comfy_import 等無
+        # 自查＝任何登入者可打）→ 集中在 gate 擋；iam bp 的 _need_admin 維持雙保險。
+        if not iam_http._is_admin(g.user):
+            raise ws.forbidden()
 
 
 def _project_ws(pid) -> str | None:
@@ -171,6 +176,17 @@ def _ws_reverify(action: str, plan: dict) -> None:
     ws.authorize(action, wid)
 
 
+def _user_can_write(plan: dict | None) -> bool:
+    """Finding C／C-2（s2a r1-omp P2）：GET 類 read 路由的副作用閘——requester 具
+    project:write 才允許「查詢觸發」的狀態推進／落盤；viewer 純唯讀（零副作用）。
+    plan 無法取得（專案已刪）→ False（fail-closed，不推進不落盤）。"""
+    try:
+        _ws_reverify("write", plan or {})
+        return True
+    except ws.AuthzError:
+        return False
+
+
 @app.context_processor
 def _asset_helper():
     """/static 檔案加上修改時間當版本號，避免瀏覽器快取舊檔。"""
@@ -796,6 +812,13 @@ def _s2_audit(action: str, target: str, detail: dict | None = None) -> None:
 @ws.requires("project:list")
 def api_projects():
     wids = _visible_wids()
+    # D46 P2-3（Codex r1）：?workspace_id 篩選——指定本人所屬 workspace 才縮限；
+    # 非成員或不存在 → 404（不得回 200 空集合）。dev anon（wids None）照套縮限。
+    wid_filter = request.args.get("workspace_id")
+    if wid_filter:
+        if wids is not None and wid_filter not in wids:
+            raise ws.not_found()
+        wids = {wid_filter}
     projects = list_projects()
     if wids is not None:
         # §3：先過濾可見性、後排序截斷；未標記（遷移前）專案在 DB 模式一律不可見（fail-closed）
@@ -1542,6 +1565,14 @@ def api_job_status(jid: str):
         job = load_job(jid)
     except (FileNotFoundError, ValueError):
         raise ws.not_found()  # 編號32：統一 404 body（D34）
+    # Finding C（s2a r1-omp P2）：read 路由不得隱性寫——viewer（無 project:write）只回
+    # job 檔現況、零副作用；狀態推進與結果落袋由有寫權者的查詢或 worker 驅動（§4/§6）。
+    try:
+        plan = load_project(job["project_id"])
+    except (FileNotFoundError, ValueError):
+        plan = None
+    if plan is None or not _user_can_write(plan):
+        return jsonify(job=job)
     guarded = _job_terminal_guard(jid, known=job)  # §4 終態守衛：已取消／檔案已刪 → 不再推進
     if guarded is not None:
         return jsonify(job=guarded)
@@ -1727,6 +1758,12 @@ ASSET_TYPES = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "ima
 def api_assets():
     """素材庫：彙整所有專案 media 目錄下的圖片／影片／音訊（新到舊）。"""
     wids = _visible_wids()  # §3：列表先過本人 workspace 集合過濾（fail-closed）
+    # D46 P2-3（Codex r1）：?workspace_id 篩選語義與 /api/projects 一致（非成員→404）
+    wid_filter = request.args.get("workspace_id")
+    if wid_filter:
+        if wids is not None and wid_filter not in wids:
+            raise ws.not_found()
+        wids = {wid_filter}
     items = []
     for proj in list_projects():
         if wids is not None and proj.get("workspace_id") not in wids:
@@ -3815,14 +3852,9 @@ def api_wb_chat(pid: str, sid: str):
         return jsonify(session=ss | {"id": sid})
 
 
-@app.get("/api/projects/<pid>/report")
-@ws.requires("project:read")
-def api_project_report(pid: str):
-    """每支影片／每個角色的製作說明（Markdown）。"""
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
+def _build_report(plan: dict) -> str:
+    """每支影片／每個角色的製作說明（Markdown）本體——由 api_project_report 於
+    鎖外（viewer 唯讀分支）與鎖內（write 落盤分支）共用。"""
     lines = [f"# {plan.get('title')} — 製作說明", ""]
     lines += [
         f"- 一句話：{plan.get('idea')}",
@@ -3851,10 +3883,37 @@ def api_project_report(pid: str):
             + (f"（{m.get('provider')}/{m.get('model')}，task {m.get('task_id')}，{round((m.get('size_bytes') or 0)/1048576,1)} MB，{m.get('created_at')}）" if m else ""),
             "",
         ]
-    text = "\n".join(lines)
+    return "\n".join(lines)
+
+
+@app.get("/api/projects/<pid>/report")
+@ws.requires("project:read")
+def api_project_report(pid: str):
+    """每支影片／每個角色的製作說明（Markdown）。
+
+    Finding C-2（s2a r1-omp P2）：落盤是寫入——僅具 project:write 者（鎖內重讀後以
+    現值組 report）才寫 <pid>-report.md；viewer 只回 markdown、不落盤（§3.1/§6）。"""
+    try:
+        plan = load_project(pid)
+    except (FileNotFoundError, ValueError):
+        return jsonify(error="找不到專案"), 404
+    text = _build_report(plan)
     out = DATA / "projects" / f"{pid}-report.md"
-    out.write_text(text, encoding="utf-8")
-    return jsonify(markdown=text, path=str(out))
+    written = None
+    try:
+        with project_lock(pid):
+            fresh = load_project(pid)
+            try:
+                _ws_reverify("write", fresh)
+            except ws.AuthzError:
+                pass  # viewer：不落盤，只回 markdown
+            else:
+                text = _build_report(fresh)  # 鎖內現值為準
+                out.write_text(text, encoding="utf-8")
+                written = str(out)
+    except (FileNotFoundError, ValueError):
+        return jsonify(error="找不到專案"), 404
+    return jsonify(markdown=text, path=written)
 
 
 @app.get("/media/<pid>/<name>")
diff --git a/reach_video/store.py b/reach_video/store.py
index 8e05e67..8aee480 100644
--- a/reach_video/store.py
+++ b/reach_video/store.py
@@ -218,8 +218,9 @@ def job_lock(jid: str) -> Iterator[None]:
 
 
 # job 生命週期（設計 §4）：queued/running 可推進；cancelling 僅能推進到 cancelled；
-# cancelled/done/failed 為終態——任何寫回一律丟棄（不覆寫取消／完成狀態）。
-JOB_TERMINAL_STATES = frozenset({"cancelled", "done", "failed"})
+# cancelled/done/failed/succeeded/error 為終態——任何寫回一律丟棄（不覆寫取消／完成狀態；
+# succeeded/error 補全為 s2a r1-omp P2：store 級 save_job 終態 re-check 之前漏此二值）。
+JOB_TERMINAL_STATES = frozenset({"cancelled", "done", "failed", "succeeded", "error"})
 
 
 def save_job(job: dict) -> dict:
diff --git a/tests/test_authz_matrix.py b/tests/test_authz_matrix.py
index 11eba58..8f0e76f 100644
--- a/tests/test_authz_matrix.py
+++ b/tests/test_authz_matrix.py
@@ -6,6 +6,7 @@ voice 使用）、hard delete、to-project 目標授權、reset-notice ack（sel
 環境：隔離 PG（TEST_DATABASE_URL）；不啟真 server、不碰 35350。
 """
 import json
+import re
 import os
 import unittest
 from pathlib import Path
@@ -258,6 +259,225 @@ class AuthzMatrixTest(unittest.TestCase):
         for need in ("project:read", "project:write", "project:delete", "system:admin", "self"):
             self.assertIn(need, policies)
 
+    # ------------------------------------------------------------- D16c 逐路由矩陣（D46 P2-1）
+    # 期望語義（fixture 用 team 專案：A=owner、B=editor、C=viewer、D 非成員）：
+    #   "ok"  = 授權通過（狀態碼不得為 403/404；400/422/500 屬 body 合法性，非授權層）
+    #   "403" = 是成員但角色不足；"404" = 非成員／資源不可見（D34）
+    EXPECT_TEAM = {
+        "project:read":   {"D": "404", "C": "ok",  "B": "ok",  "A": "ok"},
+        "project:write":  {"D": "404", "C": "403", "B": "ok",  "A": "ok"},
+        "project:delete": {"D": "404", "C": "403", "B": "403", "A": "ok"},
+        # to-project mode=new（實作編號19）：新專案歸「來源專案的 workspace」→
+        # 授權=對來源區 write：B（editor）✓ 放行、C（viewer）403、D 404
+        "to-project":     {"D": "404", "C": "403", "B": "ok",  "A": "ok"},
+        # /api/voices/clone 是 multipart 上傳、登入者皆可用（D29：clone 本人持有）——
+        # 矩陣的 json body 打它必得 400（body 語義），授權層不擋 → 全角色 "ok"
+        "voice:clone":    {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
+        "voice:use":      {"D": "404", "C": "403", "B": "ok",  "A": "ok"},
+        "voice:list":     {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
+        "project:create": {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
+        "project:list":   {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
+        # A = bootstrap owner＝S1 語義的系統管理員（system_role='owner'）→ admin API 對 A 放行
+        "system:admin":   {"D": "403", "C": "403", "B": "403", "A": "ok"},
+        "account:admin":  {"D": "403", "C": "403", "B": "403", "A": "ok"},
+        "self":           {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
+        "page":           {"D": "ok",  "C": "ok",  "B": "ok",  "A": "ok"},
+    }
+    PUBLIC_RULES = {"/", "/api/auth/login", "/api/auth/register", "/api/auth/redeem", "/api-page"}
+    # rule 級特例（policy 之上的建立者/發起者維度）：job cancel 僅發起者可取消（§4）——
+    # fixture 的 job 由 A 建立 → B（editor 但非發起者）也 403
+    RULE_EXPECT = {
+        ("/api/projects/<pid>/jobs/<jid>/cancel", "POST"):
+            {"D": "404", "C": "403", "B": "403", "A": "ok"},
+        # preview 不 mutate（r1 確認）：read(來源) 即可——viewer（C）也放行
+        ("/api/projects/<pid>/workbench/<sid>/to-project/preview", "POST"):
+            {"D": "404", "C": "ok", "B": "ok", "A": "ok"},
+    }
+
+    def _fx_pid(self):
+        return self.team_project()["id"]
+
+    def _fx_jid(self, pid):
+        jid = "abcd1234ef99"
+        (self._data / "jobs" / f"{jid}.json").write_text(json.dumps(
+            {"id": jid, "kind": "video", "provider": "volcano", "project_id": pid,
+             "shot_id": "S01", "task_id": "t-fx", "state": "queued",
+             "created_at": "2026-11-30 00:00:00", "created_by": self.uid["A"]}), encoding="utf-8")
+        return jid
+
+    def _fx_node(self, pid, nid="N1"):
+        from reach_video.store import load_project, save_project
+        plan = load_project(pid)
+        nodes = plan.setdefault("canvas", {}).setdefault("nodes", [])
+        if not any(n.get("id") == nid for n in nodes):
+            # kind="compose"：audio-plan 只認 compose 節點（矩陣 fixture 需過資源語義檢查）
+            nodes.append({"id": nid, "kind": "compose", "status": "idle"})
+            save_project(plan)
+        return nid
+
+    def _fx_cast(self, pid, cid="C1"):
+        from reach_video.store import load_project, save_project
+        plan = load_project(pid)
+        cast = plan.setdefault("cast", [])
+        if not any(c.get("id") == cid for c in cast):
+            cast.append({"id": cid, "name": "Fx", "status": "draft"})
+            save_project(plan)
+        return cid
+
+    def _fx_shot(self, pid, sid="S01"):
+        from reach_video.store import load_project, save_project
+        plan = load_project(pid)
+        shots = plan.setdefault("shots", [])
+        if not any(s.get("id") == sid for s in shots):
+            shots.append({"id": sid, "beat": "fx", "status": "draft", "title": "Fx Shot"})
+            save_project(plan)
+        return sid
+
+    def _fx_conv(self, pid):
+        r = self.clients["A"].post(f"/api/projects/{pid}/director", json={"text": "fx"}, headers=H)
+        conv = (r.get_json() or {}).get("conversation") or {}
+        cid = conv.get("id")
+        self.assertTrue(cid, f"director 對話 fixture 建立失敗：{r.status_code}")
+        return cid
+
+    def _fx_wbsid(self, pid):
+        r = self.clients["A"].post(f"/api/projects/{pid}/workbench", json={}, headers=H)
+        sess = (r.get_json() or {}).get("session") or {}
+        sid = sess.get("id")
+        self.assertTrue(sid, f"workbench session fixture 建立失敗：{r.status_code}")
+        # 矩陣需求：wb 的 shots/<int:index>/image 以 index 取 session 內 shot——
+        # 新 session shots 為空 → index 0 必 404；先在 session 內建 1 個 shot
+        from reach_video.store import load_project, save_project
+        plan = load_project(pid)
+        ss = self.appmod._wb(plan)["sessions"][sid]
+        ss.setdefault("shots", []).append({"id": "W1", "title": "Fx", "status": "draft"})
+        save_project(plan)
+        return sid
+
+    def _fx_authsid(self, who):
+        r = self.clients[who].get("/api/auth/sessions", headers=H)
+        rows = (r.get_json() or {}).get("sessions") or []
+        self.assertTrue(rows, "auth session fixture 為空")
+        return str(rows[0]["id"])
+
+    def _fixture(self, arg, rule, method, who, fx=None):
+        fx = fx or {}
+        pid = fx.get("pid") or self._fx_pid()  # 同 rule 的參數共用同一份專案 fixture
+        if arg == "pid":
+            return "prov000001" if rule.rule == "/api/providers/<pid>" else pid
+        if arg == "jid":
+            return self._fx_jid(pid)
+        if arg == "nid":
+            return self._fx_node(pid)
+        if arg == "cid":
+            return self._fx_cast(pid)
+        if arg == "conv_id":
+            return self._fx_conv(pid)
+        if arg == "sid":
+            if "workbench" in rule.rule:
+                return self._fx_wbsid(pid)
+            if "/shots/" in rule.rule:
+                return self._fx_shot(pid)
+            return self._fx_authsid(who)
+        if arg == "slug":
+            slugs = self.appmod._doc_slugs() if rule.rule == "/api/docs/<slug>" else None
+            return (slugs or ["x"])[0] if rule.rule == "/api/docs/<slug>" else "script"
+        if arg == "uid":
+            return str(self.uid["A"])
+        if arg == "index":
+            return "0"
+        if arg == "name":
+            # media 檔案 fixture：在該 rule 的 pid media 目錄放真檔（send_from_directory 要 is_file）
+            d = self.appmod.DATA / "media" / pid
+            d.mkdir(parents=True, exist_ok=True)
+            (d / "fx.png").write_bytes(b"\x89PNG\r\n")
+            return "fx.png"
+        self.fail(f"{method} {rule.rule} 的參數 <{arg}> 缺 fixture（D16c：無測試資料必須失敗）")
+
+    def _body_for(self, rule, method, fx):
+        """per-rule 請求 body：矩陣只驗授權層（403/404 分流），body 以「能通過資源語義
+        檢查」為原則；未列出的路由給通用 body（400/422 屬 body 合法性，不算授權失敗）。"""
+        r = rule.rule
+        if r == "/api/projects":
+            return {"idea": "雨夜紙鶴", "title": "MX"}
+        if r == "/api/projects/<pid>/canvas/run":
+            # nid 是 body 參數（不在 rule.arguments）——fixture 節點須在此現建（冪等）
+            return {"node_id": self._fx_node(fx.get("pid"))}
+        if r == "/api/projects/<pid>/canvas":
+            return {"nodes": []}
+        if r == "/api/projects/<pid>/director":
+            return {"text": "fx"}
+        if r.endswith("/to-project") or r.endswith("/to-project/preview"):
+            # D36 語義：mode=new 的目標＝請求者 personal（viewer 也要能放行）
+            return {"mode": "new"}
+        return {}
+
+    def _relogin(self, who):
+        """矩陣支撐：logout／revoke current session 類路由會把該角色的 session 弄掉，
+        繼續掃後續路由前必須重登（D16c）。"""
+        email = {"A": "a@example.com", "B": "b@example.com",
+                 "C": "c@example.com", "D": "d@example.com"}[who]
+        r = self.clients[who].post("/api/auth/login", json={"email": email, "password": PW}, headers=H)
+        assert r.status_code == 200, f"矩陣後重登失敗（{who}）：{r.status_code}"
+
+    def _fire(self, rule, method, who):
+        c = self.clients[who]
+        # D46 除錯：同 (rule, method) 四個角色必須打同一份 fixture（nid 建在 pid 之內）
+        # → 每規則只以 A 身分建一次；角色順序 D→C→B→A 讓 delete 類由 A 收尾。
+        cache = getattr(self, "_fx_cache", None)
+        if cache is None:
+            cache = self._fx_cache = {}
+        key = (rule.rule, method)
+        if method == "DELETE":
+            # DELETE 會真刪資源（B 的 write 請求就足以把 fixture 刪掉，A 收尾必 404）
+            # → 不共用 cache，四個角色各自現建 fixture（角色順序 D→C→B→A 仍保留）
+            fx = {}
+            for arg in sorted(rule.arguments, key=lambda a: (a != "pid", a)):
+                fx[arg] = self._fixture(arg, rule, method, "A", fx)
+        else:
+            if key not in cache:
+                fx = {}
+                for arg in sorted(rule.arguments, key=lambda a: (a != "pid", a)):  # pid 先行
+                    fx[arg] = self._fixture(arg, rule, method, "A", fx)
+                cache[key] = fx
+            fx = cache[key]
+        path = rule.rule
+        for arg, val in fx.items():
+            # converter 前綴相容：<uid> 與 <int:uid>（字面 replace 對 <int:uid> 失配 → 404）
+            path = re.sub(rf"<(?:[^:>]+:)?{re.escape(arg)}>", val, path)
+        body = self._body_for(rule, method, cache[key]) if method in ("POST", "PUT", "PATCH") else None
+        r = c.open(path, method=method, json=body, headers=H)
+        # 破壞性 self 路由：logout／revoke current session → 打完立刻重登，矩陣才能續掃
+        if rule.rule == "/api/auth/logout" or (rule.rule == "/api/auth/sessions/<int:sid>" and method == "DELETE"):
+            self._relogin(who)
+        return r.status_code
+
+    def test_matrix_hits_every_route_for_every_role(self):
+        """D16c／D46 P2-1（Codex r1）：從 app.url_map 逐路由、依 REQUIREMENTS 政策對
+        A/B/C/D 實打 test client；無政策宣告 → fail；缺 fixture → fail。"""
+        appmod = self.appmod
+        for rule in sorted(appmod.app.url_map.iter_rules(), key=lambda r: r.rule):
+            # 白名單與 verify_route_declarations 同構（D16a）：EXACT_PUBLIC／PREFIX_PUBLIC 放行
+            if (rule.endpoint == "static"
+                    or rule.rule in appmod.ws.EXACT_PUBLIC
+                    or any(rule.rule.startswith(p) for p in appmod.ws.PREFIX_PUBLIC)):
+                continue
+            for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
+                policy = appmod.ws.REQUIREMENTS.get((rule.rule, method))
+                self.assertIsNotNone(policy, f"{method} {rule.rule} 缺 @requires 宣告（D16a）")
+                expect = self.RULE_EXPECT.get((rule.rule, method)) or self.EXPECT_TEAM.get(policy)
+                self.assertIsNotNone(expect, f"{method} {rule.rule} 政策 {policy} 無期望矩陣")
+                for who in ("D", "C", "B", "A"):  # 先打權限小者；delete 類由 A 收尾
+                    status = self._fire(rule, method, who)
+                    want = expect[who]
+                    if want == "404":
+                        self.assertEqual(status, 404, f"{who} {method} {rule.rule}（{policy}）應 404，得 {status}")
+                    elif want == "403":
+                        self.assertEqual(status, 403, f"{who} {method} {rule.rule}（{policy}）應 403，得 {status}")
+                    else:
+                        self.assertNotIn(status, (403, 404),
+                                         f"{who} {method} {rule.rule}（{policy}）應放行，得 {status}")
+
 
 if __name__ == "__main__":
     unittest.main()
diff --git a/tests/test_s2_personal_ws.py b/tests/test_s2_personal_ws.py
index 5c793e1..48c69ea 100644
--- a/tests/test_s2_personal_ws.py
+++ b/tests/test_s2_personal_ws.py
@@ -53,13 +53,24 @@ class PersonalWorkspaceTest(unittest.TestCase):
         self.assertEqual(row["created_by"], user["id"])
         self.assertEqual(member["role"], "owner")
 
+    def _make_user_without_ws(self, email="ws-race@example.com"):
+        """D46 P2-2（Codex r1）：建使用者但移除其 personal workspace——
+        讓兩個 thread 真正競爭「首次建立」（_create_user 已含 workspace，會早退不測 INSERT 衝突）。"""
+        with self.db.tx() as cur:
+            user = self.service._create_user(cur, email, PW, "member", "Ws User")
+            cur.execute("DELETE FROM workspace_members WHERE user_id = %s", (user["id"],))
+            cur.execute("DELETE FROM workspaces WHERE created_by = %s AND type = 'personal'", (user["id"],))
+        return user
+
     def test_concurrent_creates_make_single_row(self):
-        """兩個連線同時 get-or-create → 只 1 列、兩者取回同一 workspace_id。"""
-        user = self._make_user()
+        """兩個連線同時「首次」get-or-create（Barrier 同起跑）→ 只 1 列、兩者取回同一 workspace_id。"""
+        user = self._make_user_without_ws()
         results, errors = [], []
+        barrier = threading.Barrier(2)  # D46 P2-2：兩邊同時起跑，實測 INSERT 衝突吸收
 
         def worker():
             try:
+                barrier.wait()
                 with self.db.tx() as cur:  # 每個執行緒自己的連線/交易
                     ws = self.service.ensure_personal_workspace(cur, user)
                 results.append(ws["id"])
```
