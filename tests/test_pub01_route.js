// PUB-01：projectHref 的匿名分支——匿名點專案卡一律導專案頁 /studio?pid（唯讀檢視），
// 不得導去需登入的工作區頁（canvas/workbench/director）。project_route.js 為 UMD，
// node:test 直接 require（與 test_canvas_projects.js 同手法）。
const test = require("node:test");
const assert = require("node:assert");
const { projectHref } = require("../static/project_route.js");

test("PUB-01: anonymous always routes to read-only project page", () => {
  for (const workspace of ["canvas", "workbench", "director", "studio", "unknown"]) {
    const p = { id: "0355f16150", workspace };
    assert.strictEqual(projectHref(p, true), "/studio?pid=0355f16150", workspace);
  }
});

test("PUB-01: logged-in routing unchanged (deep links preserved)", () => {
  assert.strictEqual(projectHref({ id: "0355f16150", workspace: "canvas" }, false),
                     "/canvas?pid=0355f16150");
  assert.strictEqual(projectHref({ id: "0355f16150", workspace: "workbench", restore_sid: "s1" }, false),
                     "/workbench?pid=0355f16150&sid=s1");
  // 舊呼叫法（未帶 anon）行為不變
  assert.strictEqual(projectHref({ id: "0355f16150", workspace: "studio" }),
                     "/studio?pid=0355f16150");
});
