// M3-r1 G follow-up：兌換頁（/redeem?token=…）
// 流程：preview（不消費 token）→ 依 purpose 切表單 → POST /api/auth/redeem（既有端點）。
// CSRF：POST 帶 X-Requested-With 即通過 gate 的 header 檢查（_csrf_ok，同 home.js 登入）。
(() => {
  const $ = (s) => document.querySelector(s);
  const params = new URLSearchParams(location.search);
  const token = (params.get("token") || "").trim();
  const title = $("#redeem-title"), sub = $("#redeem-sub");
  const form = $("#redeem-form"), err = form.querySelector(".auth-err");
  const nameRow = $("#name-row"), nameInput = form.querySelector("input[name=display_name]");
  const done = $("#redeem-done"), doneMsg = $("#redeem-done-msg"), submit = $("#redeem-submit");

  const showErr = (msg) => { err.textContent = msg; err.hidden = false; };
  const fatal = (msg) => { title.textContent = "連結無效或已過期"; sub.textContent = msg; };

  function render(purpose) {
    const invite = purpose === "invite";
    title.textContent = invite ? "完成帳號設定" : "設定新密碼";
    nameRow.hidden = !invite;
    nameInput.required = invite;
    form.hidden = false;
  }

  (async () => {
    if (!token) { fatal("請從信件中的連結開啟此頁（連結需含 token 參數）。"); return; }
    try {
      const res = await fetch("/api/auth/redeem/preview?token=" + encodeURIComponent(token));
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
      sub.textContent = "帳號：" + (body.email || "-");
      render(body.purpose);
    } catch (e) { fatal(e.message); }
  })();

  let busy = false;  // 提交鎖：兌換是單次操作，重複送出會把 token 消耗在不明確的錯誤上
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (busy) return;
    err.hidden = true;
    const fd = new FormData(form);
    if (fd.get("password") !== fd.get("password2")) { showErr("兩次輸入的密碼不一致"); return; }
    busy = true; submit.disabled = true;
    try {
      const res = await fetch("/api/auth/redeem", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" },
        body: JSON.stringify({ token, password: fd.get("password"), display_name: fd.get("display_name") || "" }),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
      form.hidden = true; done.hidden = false;
      doneMsg.textContent = (body.user?.email ? `已完成（${body.user.email}）。` : "已完成。") + "請用新密碼登入。";
    } catch (e2) {
      showErr(e2.message);
      submit.disabled = false; busy = false;
    }
  });
})();
