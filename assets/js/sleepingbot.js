// Sleepingbot: a floating chat that follows the reader for one browsing session
// (sessionStorage: survives page changes and reloads, gone when the tab closes).
// Answers are rendered as text nodes; the only markup allowed is bold and links
// back to the blog, so nothing the bot says can run in the page.
(() => {
  const API = "https://aritanggithubio-production.up.railway.app/ask";
  const KEY = "sleepingbot";
  const SAFE_LINK = /^(https:\/\/aritang\.github\.io\/|\/(?!\/))/;
  const svg = (body) => `<svg viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;
  // A half rest asleep on its staff line, eyes shut. In the open panel it wakes:
  // the eyes open and now and then blink. Rest and line are one shape, so no seam.
  const REST = "M1.2 24.3H30.8V23.1H28V12.3a1.2 1.2 0 0 0-1.2-1.2H5.2a1.2 1.2 0 0 0-1.2 1.2V23.1H1.2z";
  const logo = (body) => `<svg class="sb-logo" viewBox="0 1.7 32 32" aria-hidden="true">${body}</svg>`;
  const ASLEEP = logo(`<path fill-rule="evenodd" d="${REST}M9.925 16.375h2.55a.725 .725 0 0 1 0 1.45h-2.55a.725 .725 0 0 1 0-1.45zM19.525 16.375h2.55a.725 .725 0 0 1 0 1.45h-2.55a.725 .725 0 0 1 0-1.45z"/>`);
  const AWAKE = logo(`<path d="${REST}"/><circle class="sb-eye" cx="11.2" cy="17.1" r="1.7"/><circle class="sb-eye" cx="20.8" cy="17.1" r="1.7"/>`);

  let saved = {};
  try { saved = JSON.parse(sessionStorage.getItem(KEY)) || {}; } catch (e) {}
  const state = {
    mode: ["window", "full"].includes(saved.mode) ? saved.mode : "closed",
    msgs: Array.isArray(saved.msgs) ? saved.msgs : [],
    geo: saved.geo && ["w", "h", "r", "b"].every((k) => Number.isFinite(saved.geo[k])) ? saved.geo : null,
  };
  const last = state.msgs[state.msgs.length - 1];
  if (last && last.pending) {
    last.pending = false;
    last.text = (last.text ? last.text + "…\n\n" : "") + "(interrupted when the page changed. ask again?)";
  }

  const root = document.createElement("div");
  root.className = "sb sb-still";
  root.innerHTML = `
    <button class="sb-launch" type="button" aria-label="Open Sleepingbot" title="Sleepingbot">${ASLEEP}</button>
    <section class="sb-panel" role="dialog" aria-label="Sleepingbot">
      <header class="sb-head">
        <a class="sb-name" href="/sleepingbot/" title="About Sleepingbot">${AWAKE}Sleepingbot</a>
        <button type="button" data-act="new" title="New chat" aria-label="New chat">${svg('<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>')}</button>
        <button type="button" data-act="size" title="Full screen / shrink" aria-label="Full screen or shrink">
          ${svg('<path class="sb-grow" d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/><path class="sb-shrink" d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>')}
        </button>
        <button type="button" data-act="close" title="Minimize" aria-label="Minimize">${svg('<path d="M5 12h14"/>')}</button>
      </header>
      <div class="sb-log" aria-live="polite"></div>
      <form class="sb-form">
        <input type="text" maxlength="1000" placeholder="ask about the blog…" aria-label="Your question" autocomplete="off">
        <button type="submit" title="Send (Enter)" aria-label="Send">${svg('<path d="M20 4v7a4 4 0 0 1-4 4H4"/><path d="m9 10-5 5 5 5"/>')}</button>
      </form>
      <i class="sb-grip" data-edge="nw"></i><i class="sb-grip" data-edge="ne"></i><i class="sb-grip" data-edge="sw"></i><i class="sb-grip" data-edge="se"></i>
    </section>`;
  document.body.append(root);

  const panel = root.querySelector(".sb-panel");
  const log = root.querySelector(".sb-log");
  const form = root.querySelector(".sb-form");
  const input = form.querySelector("input");
  const sendBtn = form.querySelector("button");

  let nextMode = null; // mode for the next page, set when a link is followed from full screen
  const save = () => {
    try { sessionStorage.setItem(KEY, JSON.stringify({ mode: nextMode || state.mode, msgs: state.msgs.slice(-40), geo: state.geo })); } catch (e) {}
  };
  addEventListener("pagehide", save);

  const scrollDown = () => { log.scrollTop = log.scrollHeight; };

  // Only the resident and open chats listen. No polling or persistent tab IDs.
  const resident = document.querySelector("main > .home-info ~ .post-entry > canvas");
  let cats, replyTimer;
  function leave() {
    clearTimeout(replyTimer);
    root.classList.remove("sb-cat");
    if (resident) cats?.postMessage("left");
    cats?.close();
    cats = null;
  }
  function syncCat() {
    if (!resident && state.mode === "closed") return leave();
    if (cats) return;
    try { cats = new BroadcastChannel("tchaikovsky.home"); }
    catch { root.classList.toggle("sb-cat", !resident); return; }

    if (resident) {
      cats.onmessage = e => { if (e.data === "check") cats.postMessage("home"); };
      cats.postMessage("home");
      return;
    }
    function check() {
      clearTimeout(replyTimer);
      cats.postMessage("check");
      // Keep the rim empty while other tabs reply, including after a homepage closes.
      replyTimer = setTimeout(() => root.classList.add("sb-cat"), 160);
    }
    cats.onmessage = e => {
      if (e.data === "left") return check();
      if (e.data === "home") {
        clearTimeout(replyTimer);
        root.classList.remove("sb-cat");
      }
    };
    check();
  }
  addEventListener("pagehide", leave);
  addEventListener("pageshow", syncCat);

  function setMode(mode, focus) {
    root.classList.toggle("sb-woke", root.dataset.mode === "closed" && mode !== "closed"); // eyes open on a real open, not on restore
    nextMode = null;
    state.mode = mode;
    root.dataset.mode = mode;
    syncCat();
    document.documentElement.classList.toggle("sb-lock", mode === "full");
    save();
    if (mode !== "closed") {
      scrollDown();
      if (focus) input.focus({ preventScroll: true });
    }
  }

  function renderText(el, text) {
    el.textContent = "";
    for (const para of text.split(/\n{2,}/)) {
      const p = document.createElement("p");
      const re = /\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*/g;
      let i = 0, m;
      while ((m = re.exec(para))) {
        p.append(para.slice(i, m.index));
        if (m[3]) {
          const b = document.createElement("strong");
          b.textContent = m[3];
          p.append(b);
        } else if (SAFE_LINK.test(m[2])) {
          const a = document.createElement("a");
          a.href = m[2];
          a.textContent = m[1];
          p.append(a);
        } else {
          p.append(m[1]);
        }
        i = re.lastIndex;
      }
      p.append(para.slice(i));
      el.append(p);
    }
  }

  function addMsg(msg) {
    const el = document.createElement("div");
    el.className = "sb-msg " + (msg.role === "user" ? "user" : "bot");
    if (msg.text) renderText(el, msg.text);
    else el.innerHTML = '<div class="sb-dots"><i></i><i></i><i></i></div>';
    log.append(el);
    return el;
  }

  async function ask(q) {
    const history = state.msgs
      .filter((m) => m.text)
      .slice(-16)
      .map((m) => ({ role: m.role, text: m.text.slice(0, 4000) }));
    const bot = { role: "bot", text: "", pending: true };
    state.msgs.push({ role: "user", text: q }, bot);
    addMsg(state.msgs[state.msgs.length - 2]);
    const el = addMsg(bot);
    scrollDown();
    save();
    sendBtn.disabled = true;

    // Reveal the stream at a steady pace instead of in network-sized lumps.
    let got = "", shown = 0, done = false;
    const finished = new Promise((resolve) => {
      const tick = () => {
        if (shown < got.length) {
          shown = Math.min(got.length, shown + Math.max(2, Math.ceil((got.length - shown) / 12)));
          bot.text = got.slice(0, shown);
          renderText(el, bot.text);
          scrollDown();
        }
        if (done && shown >= got.length) resolve();
        else requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });

    try {
      const res = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ q, history }),
      });
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      for (;;) {
        const { done: end, value } = await reader.read();
        if (end) break;
        got += decoder.decode(value, { stream: true });
      }
    } catch (e) {
      if (!got) got = "Sleepingbot is offline right now.";
    }
    if (!got.trim()) got = "Sleepingbot is offline right now.";
    done = true;
    await finished;
    bot.text = got;
    bot.pending = false;
    renderText(el, got);
    save();
    sendBtn.disabled = false;
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = input.value.trim();
    if (!q || sendBtn.disabled) return;
    input.value = "";
    ask(q);
  });

  root.querySelector(".sb-launch").addEventListener("click", () => setMode("window", true));
  root.querySelector(".sb-head").addEventListener("click", (e) => {
    const act = e.target.closest("button")?.dataset.act;
    if (act === "close") setMode("closed");
    if (act === "size") setMode(state.mode === "full" ? "window" : "full", true);
    if (act === "new" && !sendBtn.disabled) {
      state.msgs = [];
      log.textContent = "";
      save();
      input.focus({ preventScroll: true });
    }
  });
  root.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setMode(state.mode === "full" ? "window" : "closed");
  });
  // Following a link from full screen: land on the post with the chat as a window.
  log.addEventListener("click", (e) => {
    if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // new tab: stay put
    if (e.target.closest("a") && state.mode === "full") {
      nextMode = "window";
      save();
    }
  });
  document.querySelectorAll("[data-sb-open]").forEach((b) =>
    b.addEventListener("click", () => setMode(b.dataset.sbOpen || "window", true))
  );

  // The window can be dragged by its header and resized from any corner. Its
  // geometry is kept as distances from the bottom right, like the default, and
  // always fitted inside the viewport. Not on phones, where it is a fixed sheet.
  const small = matchMedia("(max-width: 600px)");
  const MIN_W = 300, MIN_H = 320, M = 8;
  const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
  const place = () => {
    if (!state.geo) return;
    const vw = innerWidth, vh = innerHeight, g = state.geo;
    const w = clamp(g.w, MIN_W, vw - 2 * M), h = clamp(g.h, MIN_H, vh - 2 * M);
    state.geo = { w, h, r: clamp(g.r, M, vw - w - M), b: clamp(g.b, M, vh - h - M) };
    root.classList.toggle("sb-at-top", !small.matches && vh - state.geo.b - h < 60);
    for (const k in state.geo) root.style.setProperty("--sb-" + k, state.geo[k] + "px");
  };
  let drag = null, dragged = false;
  panel.addEventListener("pointerdown", (e) => {
    const edge = e.target.dataset.edge || (e.target.closest(".sb-head") && !e.target.closest("button") && "move");
    if (!edge || e.button || state.mode !== "window" || small.matches) return;
    const r = panel.getBoundingClientRect();
    drag = { edge, id: e.pointerId, x: e.clientX, y: e.clientY, l: r.left, t: r.top, w: r.width, h: r.height,
             cursor: edge === "move" ? "grabbing" : getComputedStyle(e.target).cursor };
    dragged = false;
    e.preventDefault(); // no text selection while dragging
  });
  panel.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!dragged) {
      if (Math.abs(dx) + Math.abs(dy) < 4) return; // still a click
      dragged = true;
      panel.setPointerCapture?.(drag.id);
      panel.style.cursor = drag.cursor;
      root.classList.add("sb-drag");
    }
    let { l, t, w, h, edge } = drag;
    if (edge === "move") { l += dx; t += dy; }
    else {
      if (edge.includes("w")) { const nw = clamp(w - dx, MIN_W, l + w - M); l += w - nw; w = nw; }
      if (edge.includes("e")) w = clamp(w + dx, MIN_W, innerWidth - M - l);
      if (edge.includes("n")) { const nh = clamp(h - dy, MIN_H, t + h - M); t += h - nh; h = nh; }
      if (edge.includes("s")) h = clamp(h + dy, MIN_H, innerHeight - M - t);
    }
    state.geo = { w, h, r: innerWidth - l - w, b: innerHeight - t - h };
    place();
  });
  const endDrag = () => {
    if (!drag) return;
    drag = null;
    panel.style.cursor = "";
    root.classList.remove("sb-drag");
    if (dragged) save();
    setTimeout(() => { dragged = false; }); // after the click that ends a drag
  };
  panel.addEventListener("pointerup", endDrag);
  panel.addEventListener("pointercancel", endDrag);
  // The name leads to the intro page; land there with the chat tucked away.
  root.querySelector(".sb-name").addEventListener("click", (e) => {
    if (dragged) return e.preventDefault();
    if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; // new tab: stay put
    nextMode = "closed";
    save();
  });
  addEventListener("resize", place);
  place();

  state.msgs.forEach(addMsg);
  const auto = document.currentScript && document.currentScript.dataset.open;
  setMode(auto || state.mode, !!auto);
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove("sb-still")));
})();
