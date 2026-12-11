// 成員管理（/members）：核准／拒絕申請、改角色、停用／啟用、邀請。後端：/api/admin/users、/api/admin/invitations
(() => {
  const $ = (q) => document.querySelector(q);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const H = { "X-Requested-With": "fetch", "Content-Type": "application/json" };
  const ME = window.REACH_USER;
  const IS_OWNER = window.REACH_ROLE === "owner";
  let users = [];

  function toast(msg, err = false) {
    const t = document.createElement("div");
    t.textContent = msg;
    t.style.cssText = `position:fixed;right:18px;bottom:18px;z-index:9999;padding:10px 14px;border-radius:8px;font-size:13px;
      background:${err ? "#7f1d1d" : "#14532d"};color:#fff;box-shadow:0 4px 14px rgba(0,0,0,.2)`;
    document.body.appendChild(t); setTimeout(() => t.remove(), 3200);
  }

  async function call(url, opts = {}) {
    const r = await fetch(url, { headers: H, ...opts });
    let body = {};
    try { body = await r.json(); } catch { /* 非 JSON */ }
    if (!r.ok) throw new Error(body.error || body.message || `HTTP ${r.status}`);
    return body;
  }

  const fmt = (iso) => { if (!iso) return "—"; const d = new Date(iso); return isNaN(d) ? iso : d.toLocaleString("zh-TW", { hour12: false }); };
  const roleChip = (r) => `<span class="chip ${r === "owner" ? "use" : r === "admin" ? "ok" : ""}">${esc(r)}</span>`;
  const statusChip = (s) => `<span class="chip ${s === "active" ? "ok" : s === "pending" ? "warn" : "err"}">${esc({ active: "啟用", pending: "待核准", disabled: "停用" }[s] || s)}</span>`;

  function canManage(u) {
    if (u.id === ME) return false;
    if (u.system_role === "owner" || u.system_role === "service") return false;
    if (u.system_role === "admin" && !IS_OWNER) return false;
    return true;
  }

  function render() {
    const q = ($("#mem-search").value || "").trim().toLowerCase();
    const match = (u) => !q || (u.email || "").toLowerCase().includes(q) || (u.display_name || "").toLowerCase().includes(q);
    const pending = users.filter((u) => u.status === "pending");
    const active = users.filter((u) => u.status === "active").length;
    $("#mem-summary").textContent = `共 ${users.length} 人 · 啟用 ${active} · 待核准 ${pending.length}`;
    $("#pending-count").textContent = pending.length;

    const pv = pending.filter(match);
    $("#pending-list").className = pv.length ? "" : "muted mem-empty";
    $("#pending-list").innerHTML = pv.length ? `<table class="map"><tr><th>Email</th><th>名稱</th><th>申請時間</th><th></th></tr>${pv.map((u) => `
      <tr><td>${esc(u.email)}</td><td>${esc(u.display_name)}</td><td>${fmt(u.created_at)}</td>
        <td><div class="mem-row-actions">
          <button class="small" data-act="approve" data-id="${u.id}">核准</button>
          <button class="ghost small" data-act="reject" data-id="${u.id}">拒絕</button>
        </div></td></tr>`).join("")}</table>` : "目前沒有待核准的申請";

    const all = users.filter((u) => u.status !== "pending" && match(u));
    $("#all-list").className = "";
    $("#all-list").innerHTML = `<table class="map"><tr><th>Email</th><th>名稱</th><th>角色</th><th>狀態</th><th>建立時間</th><th></th></tr>${all.map((u) => {
      const m = canManage(u);
      const roleSel = m && IS_OWNER
        ? `<select data-act="role" data-id="${u.id}" style="max-width:110px">${["member", "admin"].map((r) => `<option ${r === u.system_role ? "selected" : ""}>${r}</option>`).join("")}</select>`
        : roleChip(u.system_role);
      const btn = !m ? (u.id === ME ? `<span class="muted" style="font-size:12px">（你）</span>` : "")
        : u.status === "active"
          ? `<button class="ghost small" data-act="disable" data-id="${u.id}">停用</button>`
          : `<button class="small" data-act="enable" data-id="${u.id}">重新啟用</button>`;
      return `<tr><td>${esc(u.email)}</td><td>${esc(u.display_name)}</td><td>${roleSel}</td><td>${statusChip(u.status)}</td><td>${fmt(u.created_at)}</td><td><div class="mem-row-actions">${btn}</div></td></tr>`;
    }).join("")}</table>`;
  }

  async function load() {
    try { users = (await call("/api/admin/users")).users || []; render(); }
    catch (e) { $("#mem-summary").textContent = "載入失敗"; toast(e.message, true); }
  }

  async function patch(id, body, okMsg) {
    try { await call(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }); toast(okMsg); await load(); window.REACH_refreshMembersBadge?.(); }
    catch (e) { toast(e.message, true); }
  }

  document.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-act]"); if (!b) return;
    const u = users.find((x) => String(x.id) === b.dataset.id); if (!u) return;
    const act = b.dataset.act;
    if (act === "approve") return patch(u.id, { status: "active" }, `已核准 ${u.email}`);
    if (act === "reject" && confirm(`拒絕 ${u.email} 的申請？（帳號會被停用，之後仍可重新啟用）`)) return patch(u.id, { status: "disabled" }, `已拒絕 ${u.email}`);
    if (act === "disable" && confirm(`停用 ${u.email}？對方會立即被登出。`)) return patch(u.id, { status: "disabled" }, `已停用 ${u.email}`);
    if (act === "enable") return patch(u.id, { status: "active" }, `已啟用 ${u.email}`);
  });
  document.addEventListener("change", (e) => {
    const s = e.target.closest("select[data-act=role]"); if (!s) return;
    const u = users.find((x) => String(x.id) === s.dataset.id);
    if (u && confirm(`把 ${u.email} 的角色改為 ${s.value}？對方會被登出需重新登入。`)) patch(u.id, { role: s.value }, "角色已更新");
    else render();
  });

  $("#inv-send").addEventListener("click", async () => {
    const email = $("#inv-email").value.trim();
    if (!email) { toast("請輸入 Email", true); return; }
    const btn = $("#inv-send"); btn.disabled = true;
    try {
      const r = await call("/api/admin/invitations", { method: "POST", body: JSON.stringify({ email, role: $("#inv-role").value }) });
      const link = `${location.origin}/redeem?token=${encodeURIComponent(r.token)}`;
      const mailed = r.mail === "sent";
      $("#inv-out").innerHTML = `<div style="font-size:12.5px">邀請連結（${esc(r.expires_in_days)} 天內有效${mailed ? "，已寄出" : "，未寄信，請自行傳給對方"}）：</div>
        <div class="mem-link">${esc(link)}</div><button class="ghost small" id="inv-copy" type="button" style="margin-top:6px">複製連結</button>`;
      $("#inv-copy").onclick = () => navigator.clipboard?.writeText(link).then(() => toast("已複製"));
      $("#inv-email").value = "";
      await load();
    } catch (e) { toast(e.message, true); }
    finally { btn.disabled = false; }
  });

  if (!IS_OWNER) $("#inv-role").querySelector('option[value="admin"]').disabled = true;
  $("#mem-search").addEventListener("input", render);
  $("#mem-reload").addEventListener("click", load);
  load();
})();
