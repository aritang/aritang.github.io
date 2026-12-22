// Sleepingbot: a floating chat that follows the reader for one browsing session
// (sessionStorage: survives page changes and reloads, gone when the tab closes).
// Answers are rendered as text nodes; the only markup allowed is bold and links
// back to the blog, so nothing the bot says can run in the page.
(() => {
  const API = "https://aritanggithubio-production.up.railway.app/ask";
  const KEY = "sleepingbot";
  const SAFE_LINK = /^(https:\/\/aritang\.github\.io\/|\/(?!\/))/;
  const svg = (body) => `<svg viewBox="0 0 24 24" aria-hidden="true">${body}</svg>`;

  let saved = {};
  try { saved = JSON.parse(sessionStorage.getItem(KEY)) || {}; } catch (e) {}
  const state = {
    mode: ["window", "full"].includes(saved.mode) ? saved.mode : "closed",
    msgs: Array.isArray(saved.msgs) ? saved.msgs : [],
  };
  const last = state.msgs[state.msgs.length - 1];
  if (last && last.pending) {
    last.pending = false;
    last.text = (last.text ? last.text + "…\n\n" : "") + "(interrupted when the page changed. ask again?)";
  }

  const root = document.createElement("div");
  root.className = "sb sb-still";
  root.innerHTML = `
    <button class="sb-launch" type="button" aria-label="Open Sleepingbot">${svg('<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>')}</button>
    <section class="sb-panel" role="dialog" aria-label="Sleepingbot">
      <header class="sb-head">
        <span class="sb-name">Sleepingbot</span>
        <button type="button" data-act="new" title="New chat" aria-label="New chat">${svg('<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>')}</button>
        <button type="button" data-act="size" title="Full screen / shrink" aria-label="Full screen or shrink">
          ${svg('<path class="sb-grow" d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/><path class="sb-shrink" d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/>')}
        </button>
        <button type="button" data-act="close" title="Minimize" aria-label="Minimize">${svg('<path d="M5 12h14"/>')}</button>
      </header>
      <div class="sb-log" aria-live="polite"></div>
      <form class="sb-form">
        <input type="text" maxlength="1000" placeholder="ask about the blog…" aria-label="Your question" autocomplete="off">
        <button type="submit">Ask</button>
      </form>
    </section>`;
  document.body.append(root);

  const log = root.querySelector(".sb-log");
  const form = root.querySelector(".sb-form");
  const input = form.querySelector("input");
  const sendBtn = form.querySelector("button");

  let nextMode = null; // mode for the next page, set when a link is followed from full screen
  const save = () => {
    try { sessionStorage.setItem(KEY, JSON.stringify({ mode: nextMode || state.mode, msgs: state.msgs.slice(-40) })); } catch (e) {}
  };
  addEventListener("pagehide", save);

  const scrollDown = () => { log.scrollTop = log.scrollHeight; };

  function setMode(mode, focus) {
    nextMode = null;
    state.mode = mode;
    root.dataset.mode = mode;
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

  state.msgs.forEach(addMsg);
  const auto = document.currentScript && document.currentScript.dataset.open;
  setMode(auto || state.mode, !!auto);
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove("sb-still")));
})();
