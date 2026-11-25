(() => {
  const KEY = "karma_docs_token";
  const state = {
    token: localStorage.getItem(KEY) || "",
    user: null,
    sessions: [],
    clinicians: [],
    activeId: null,
    markdown: "",
    askLogs: {},
  };

  const $ = (id) => document.getElementById(id);

  function toast(msg) {
    const el = $("toast");
    el.hidden = false;
    el.textContent = msg;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, 2800);
  }

  function headers(extra = {}) {
    return {
      ...extra,
      "X-Karma-Token": state.token,
      Authorization: `Bearer ${state.token}`,
    };
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      ...opts,
      headers: { ...(opts.headers || {}), ...headers(opts.json ? { "Content-Type": "application/json" } : {}) },
      body: opts.json ? JSON.stringify(opts.json) : opts.body,
    });
    const ct = res.headers.get("content-type") || "";
    const data = ct.includes("application/json") ? await res.json() : await res.text();
    if (res.status === 401) {
      logout(false);
      throw new Error("session expired — log in again");
    }
    if (!res.ok) {
      const msg = typeof data === "string" ? data : (data.detail || JSON.stringify(data));
      throw new Error(msg);
    }
    return data;
  }

  function escapeHtml(s) {
    return String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
  }

  function mdToHtml(md) {
    const lines = String(md || "").split("\n");
    const out = [];
    let inList = false;
    const flushList = () => {
      if (inList) { out.push("</ul>"); inList = false; }
    };
    for (const raw of lines) {
      const line = raw.trimEnd();
      if (!line.trim()) { flushList(); continue; }
      if (line.startsWith("### ")) {
        flushList();
        out.push(`<h3>${inline(line.slice(4))}</h3>`);
      } else if (line.startsWith("## ")) {
        flushList();
        out.push(`<h2>${inline(line.slice(3))}</h2>`);
      } else if (line.startsWith("# ")) {
        flushList();
        out.push(`<h1>${inline(line.slice(2))}</h1>`);
      } else if (line.startsWith("- ")) {
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push(`<li>${inline(line.slice(2))}</li>`);
      } else {
        flushList();
        out.push(`<p>${inline(line)}</p>`);
      }
    }
    flushList();
    return out.join("\n");
  }

  function inline(s) {
    return escapeHtml(s)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/_(.+?)_/g, "<em>$1</em>")
      .replace(/`(.+?)`/g, "<code>$1</code>");
  }

  function ago(ts) {
    const s = Math.max(0, Math.floor(Date.now() / 1000 - ts));
    if (s < 60) return `${s}s ago`;
    if (s < 3600) return `${Math.floor(s / 60)}m ago`;
    return `${Math.floor(s / 3600)}h ago`;
  }

  const ROLE_BLURB = {
    clinician: "full clinical packet · mood / bipolar / differentials",
    nurse: "safety + narrative handoff · no diagnostic dump",
    admin: "clinic pulse · coverage · assignments",
  };

  const DEMO = {
    "dr.mehta": "mehta",
    "dr.khan": "khan",
    "nurse.ria": "ria",
    admin: "admin",
  };

  function showApp() {
    $("login").hidden = true;
    $("shell").hidden = false;
    $("whoName").textContent = state.user.name;
    $("whoRole").textContent = state.user.role;
    $("roleBlurb").textContent = ROLE_BLURB[state.user.role] || "";
    const canAssign = state.user.role === "admin" || state.user.role === "clinician";
    $("assignSelect").hidden = !canAssign;
    $("btnAssign").hidden = !canAssign;
  }

  function showLogin() {
    $("login").hidden = false;
    $("shell").hidden = true;
  }

  function logout(callApi = true) {
    if (callApi && state.token) {
      fetch("/api/auth/logout", { method: "POST", headers: headers() }).catch(() => {});
    }
    state.token = "";
    state.user = null;
    localStorage.removeItem(KEY);
    showLogin();
  }

  function renderList() {
    const ul = $("sessionList");
    if (!state.sessions.length) {
      ul.innerHTML = `<li><button type="button" disabled><span class="id">no sessions yet</span><span class="meta">run a patient call first</span></button></li>`;
      return;
    }
    ul.innerHTML = state.sessions.map((s) => {
      const warn = s.safety_flags?.length || s.immediate_attention;
      const badge = s.complete
        ? `<span class="badge${warn ? " warn" : ""}">${warn ? "safety · done" : "complete"}</span>`
        : `<span class="badge">live · ${s.coverage_pct}%</span>`;
      const asg = s.assigned_to ? ` · ${s.assigned_to}` : "";
      return `<li><button type="button" data-id="${s.id}" class="${s.id === state.activeId ? "active" : ""}">
        <span class="id">${s.id}</span>
        <span class="meta">${s.language_code || "—"} · ${s.turn_count} turns · ${ago(s.created_at)}${asg}</span>
        ${badge}
      </button></li>`;
    }).join("");
    ul.querySelectorAll("button[data-id]").forEach((btn) => {
      btn.onclick = () => openSession(btn.dataset.id);
    });
  }

  function renderFlags(packet) {
    const el = $("flags");
    const chips = [];
    if (packet.safety?.immediate_action_needed) chips.push(["urgent review", "danger"]);
    for (const f of packet.safety?.flags || []) chips.push([f, "danger"]);
    const cov = packet.questionnaire_completion;
    if (cov?.answered_count != null) chips.push([`${cov.answered_count} answers`, "soft"]);
    if (packet.pathway_suggestion?.next_scales?.length) {
      chips.push([packet.pathway_suggestion.next_scales.join(" · "), ""]);
    }
    if (packet.view_role) chips.push([`${packet.view_role} view`, ""]);
    if (!chips.length) {
      el.hidden = true;
      el.innerHTML = "";
      return;
    }
    el.hidden = false;
    el.innerHTML = chips.map(([t, c]) => `<span class="chip ${c}">${escapeHtml(t)}</span>`).join("");
  }

  async function loadAdminBoard() {
    if (state.user.role !== "admin") {
      $("adminBoard").hidden = true;
      return;
    }
    const stats = await api("/api/clinician/stats");
    $("adminBoard").hidden = false;
    $("statRow").innerHTML = [
      ["total", stats.total],
      ["complete", stats.complete],
      ["live", stats.live],
      ["urgent", stats.urgent],
    ].map(([k, v]) => `<div class="stat"><b>${v}</b><span>${k}</span></div>`).join("");
    $("userRow").innerHTML = (stats.users || []).map((u) =>
      `<span class="chip">${escapeHtml(u.name)} · ${u.role}</span>`
    ).join("");
  }

  function fillAssign() {
    const sel = $("assignSelect");
    sel.innerHTML = `<option value="">unassigned</option>` +
      state.clinicians.map((u) => `<option value="${u.id}">${u.name}</option>`).join("");
  }

  async function loadSessions() {
    const data = await api("/api/clinician/sessions");
    state.sessions = data.sessions || [];
    renderList();
    await loadAdminBoard();
  }

  async function openSession(id) {
    state.activeId = id;
    renderList();
    $("empty").hidden = true;
    $("paneTop").hidden = false;
    $("doc").hidden = false;
    $("askPanel").hidden = false;
    renderAskLog();
    $("sessionMeta").textContent = `session · ${id} · ${state.user.role}`;
    $("docTitle").textContent = "loading…";
    $("doc").innerHTML = "<p>fetching packet…</p>";

    const [md, packet] = await Promise.all([
      api(`/api/clinician/session/${id}/packet.md`),
      api(`/api/clinician/session/${id}/packet.json`),
    ]);
    state.markdown = typeof md === "string" ? md : String(md);
    $("docTitle").textContent = packet.title || "Packet";
    $("doc").innerHTML = mdToHtml(state.markdown);
    renderFlags(packet);

    const sess = state.sessions.find((s) => s.id === id);
    if (sess && !$("assignSelect").hidden) {
      $("assignSelect").value = sess.assigned_to || "";
    }

    $("btnMd").onclick = (e) => {
      e.preventDefault();
      downloadText(`karma-${id}.md`, state.markdown, "text/markdown");
    };
    $("btnJson").onclick = (e) => {
      e.preventDefault();
      downloadText(`karma-${id}.json`, JSON.stringify(packet, null, 2), "application/json");
    };

    const url = new URL(window.location.href);
    url.searchParams.set("s", id);
    history.replaceState(null, "", url);
  }

  function renderAskLog() {
    const log = $("askLog");
    const items = state.askLogs[state.activeId] || [];
    if (!items.length) {
      log.innerHTML = `<p class="ask-msg a">Ask anything about this patient's packet — I only answer from what's recorded.</p>`;
      return;
    }
    log.innerHTML = items.map((m) => {
      if (m.role === "q") return `<div class="ask-msg q">${escapeHtml(m.text)}</div>`;
      const cls = m.pending ? "a pending" : m.err ? "a err" : "a";
      return `<div class="ask-msg ${cls}">${mdToHtml(m.text)}</div>`;
    }).join("");
    log.scrollTop = log.scrollHeight;
  }

  async function askQuestion(question) {
    const id = state.activeId;
    if (!id || !question) return;
    const items = state.askLogs[id] || (state.askLogs[id] = []);
    items.push({ role: "q", text: question });
    const pending = { role: "a", text: "thinking…", pending: true };
    items.push(pending);
    renderAskLog();
    try {
      const res = await api(`/api/clinician/session/${id}/ask`, { method: "POST", json: { question } });
      pending.text = res.answer || "no answer";
      pending.pending = false;
    } catch (e) {
      pending.text = e.message || "couldn't reach the record";
      pending.pending = false;
      pending.err = true;
    }
    renderAskLog();
  }

  function downloadText(name, text, type) {
    const blob = new Blob([text], { type });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async function doLogin() {
    const username = $("loginUser").value;
    const password = $("loginPass").value;
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "login failed");
    state.token = data.token;
    state.user = data.user;
    localStorage.setItem(KEY, state.token);
    showApp();
    await bootApp();
  }

  async function bootApp() {
    const users = await api("/api/auth/users");
    state.clinicians = (users.users || []).filter((u) => u.role === "clinician");
    fillAssign();
    await loadSessions();
    const want = new URLSearchParams(location.search).get("s");
    if (want && state.sessions.some((s) => s.id === want)) openSession(want);
    else if (state.sessions[0]) openSession(state.sessions[0].id);
  }

  async function loadLoginUsers() {
    const res = await fetch("/api/auth/users");
    const data = await res.json();
    const sel = $("loginUser");
    sel.innerHTML = (data.users || []).map((u) =>
      `<option value="${u.id}">${u.name} · ${u.role}</option>`
    ).join("");
    const syncPass = () => {
      const id = sel.value;
      $("loginPass").value = DEMO[id] || "";
      $("credHint").textContent = `demo · ${id} / ${DEMO[id] || "?"}`;
    };
    sel.onchange = syncPass;
    syncPass();
  }

  $("btnLogin").onclick = () => doLogin().catch((e) => toast(e.message));
  $("loginPass").onkeydown = (e) => {
    if (e.key === "Enter") $("btnLogin").click();
  };
  $("btnLogout").onclick = () => logout(true);
  $("btnRefresh").onclick = () => loadSessions().catch((e) => toast(e.message));
  $("btnCopy").onclick = async () => {
    if (!state.markdown) return;
    try {
      await navigator.clipboard.writeText(state.markdown);
      toast("copied");
    } catch (_) {
      toast("copy failed");
    }
  };
  $("askForm").onsubmit = (e) => {
    e.preventDefault();
    const q = $("askInput").value.trim();
    if (!q) return;
    $("askInput").value = "";
    askQuestion(q).catch((err) => toast(err.message));
  };
  $("btnAssign").onclick = async () => {
    if (!state.activeId) return;
    try {
      await api(`/api/clinician/session/${state.activeId}/assign`, {
        method: "POST",
        json: { assigned_to: $("assignSelect").value || null },
      });
      toast("assigned");
      await loadSessions();
    } catch (e) {
      toast(e.message);
    }
  };

  (async () => {
    await loadLoginUsers();
    if (!state.token) {
      showLogin();
      return;
    }
    try {
      const me = await api("/api/auth/me");
      state.user = me.user;
      showApp();
      await bootApp();
    } catch (_) {
      logout(false);
    }
  })();
})();
