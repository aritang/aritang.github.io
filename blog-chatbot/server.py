"""Sleepingbot: answers questions about ariana's blog.

Safety comes from what the bot can reach, not from what the prompt says:

- Its only knowledge is the blog's public search index (index.json), fetched
  over HTTPS from the live site: the same file any visitor's browser loads.
  It never reads the repo, the markdown sources, drafts, config or layouts,
  and nothing on this server's disk is reachable from a tool.
- Its two tools are read-only lookups into that in-memory copy. Inputs are
  validated and a post can only be opened by a URL that is already in the
  index. There is no shell, no file access, no web fetch, no write action.
- Secrets (API keys, the digest secret, the alert address) stay in code paths
  the model never sees, so even a fully jailbroken bot has nothing to leak
  beyond public posts and its own short system prompt.
- Cost is bounded: request size caps, a history cap, a cap on tool rounds and
  output tokens, a global rate limit and a daily ceiling.
- The widget renders answers as plain text and only links to the blog.
- The index is loaded at startup and otherwise only when a deploy calls
  /refresh. The hook carries no data. It needs a secret and can only make the
  bot re-download the same public index.json, at most every 10 s.
"""

import datetime
import hmac
import html
import json
import math
import os
import re
import textwrap
import threading
import time
import unicodedata
import urllib.request
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager
from typing import List

import anthropic
import resend
from fastapi import FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

SITE = "https://aritang.github.io"
INDEX_URL = os.environ.get("INDEX_URL", SITE + "/index.json")

MODEL = "claude-opus-5-5"
MAX_TOKENS = 4096   # thinking + answer
MAX_ROUNDS = 6      # model calls per question; the last one may not use tools
MAX_HISTORY = 16    # prior messages kept
RATE_LIMIT, RATE_WINDOW = 20, 60
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "300"))
REFRESH_SECRET = os.environ.get("REFRESH_SECRET", "")
DIGEST_SECRET = os.environ.get("DIGEST_SECRET", "")

SEND_TO = "ariana_tang@outlook.com"
resend.api_key = os.environ.get("RESEND_API_KEY", "")
client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))


@asynccontextmanager
async def lifespan(app):
    yield
    # Questions wait in memory for the daily digest, and a redeploy replaces
    # this process. Mail whatever is pending before it goes.
    send_digest("Digest before restart", skip_if_empty=True)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[SITE, "http://localhost:1313"],
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
)


# ---------------------------------------------------------------- the index

def tokens(text):
    """Lowercase words with accents folded; CJK runs become character bigrams."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    out = re.findall(r"[a-z0-9]+", text)
    for run in re.findall(r"[\u3040-\u30ff\u3400-\u9fff]+", text):
        out += [run[i:i + 2] for i in range(len(run) - 1)] or [run]
    return out


class Index:
    """BM25 over the public index. Titles count three times."""

    def __init__(self, items):
        self.docs = []
        for it in items:
            if not isinstance(it, dict):
                continue
            url = str(it.get("permalink", ""))
            text = re.sub(r"\s+", " ", html.unescape(str(it.get("content", "")))).strip()
            if not url.startswith(SITE + "/") or not text:
                continue
            date = str(it.get("date", ""))[:10]
            self.docs.append({
                "title": html.unescape(str(it.get("title", ""))).strip() or url,
                "url": url,
                "date": "" if date.startswith("0001") else date,
                "text": text,
            })
        self.by_url = {d["url"]: d for d in self.docs}
        self.postings = defaultdict(list)
        self.lens = []
        for i, d in enumerate(self.docs):
            tf = Counter(tokens(d["title"]) * 3 + tokens(d["text"]))
            self.lens.append(sum(tf.values()))
            for t, f in tf.items():
                self.postings[t].append((i, f))
        n = len(self.docs)
        self.avg = sum(self.lens) / max(n, 1)
        self.idf = {t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5))
                    for t, p in self.postings.items()}

    def search(self, query, newest_first=False, k=6):
        q = set(tokens(query))
        scores = defaultdict(float)
        for t in q:
            for i, f in self.postings.get(t, ()):
                norm = 0.25 + 0.75 * self.lens[i] / self.avg
                scores[i] += self.idf[t] * f * 2.2 / (f + 1.2 * norm)
        if newest_first:
            pool = scores.keys() if q else range(len(self.docs))
            hits = sorted(pool, key=lambda i: self.docs[i]["date"], reverse=True)[:k]
        else:
            hits = sorted(scores, key=scores.get, reverse=True)[:k]
        if not hits:
            return "No posts matched. Try other keywords."
        return "\n\n".join(
            f"{self.docs[i]['date'] or 'undated'} | {self.docs[i]['title']}\n"
            f"{self.docs[i]['url']}\n{snippet(self.docs[i]['text'], q)}"
            for i in hits
        )

    def read(self, url):
        url = url.strip()
        if url.startswith("/"):
            url = SITE + url
        if not url.endswith("/"):
            url += "/"
        d = self.by_url.get(url)
        if not d:
            return None
        return f"{d['date'] or 'undated'} | {d['title']}\n{d['url']}\n\n{d['text'][:20000]}"


def snippet(text, q, width=320):
    best, start = -1, 0
    for i in range(0, max(len(text) - width // 2, 1), width // 2):
        score = len(q & set(tokens(text[i:i + width])))
        if score > best:
            best, start = score, i
    piece = text[start:start + width]
    return ("…" if start else "") + piece + ("…" if start + width < len(text) else "")


def load_index():
    url = INDEX_URL
    if url.startswith("https://"):
        url += ("&" if "?" in url else "?") + f"v={int(time.time())}"  # skip stale CDN copies
    req = urllib.request.Request(url, headers={"User-Agent": "sleepingbot"})
    with urllib.request.urlopen(req, timeout=30) as r:
        index = Index(json.loads(r.read()))
    if not index.docs:
        raise ValueError("index.json had no pages")
    return index


INDEX = None
last_load = 0.0
load_lock = threading.Lock()


def newest(index):
    d = max(index.docs, key=lambda d: d["date"])
    return f"{d['date']} | {d['title']}"


def reload_index():
    """Swap in a fresh copy of the live index and report what changed.
    If loading fails, the old copy stays."""
    global INDEX, last_load
    with load_lock:
        old = INDEX.by_url if INDEX else {}
        INDEX = load_index()
        last_load = time.time()
        new = INDEX.by_url
        report = {
            "pages": len(INDEX.docs),
            "newest": newest(INDEX),
            "added": [new[u]["title"] for u in new if u not in old] if old else [],
            "removed": [old[u]["title"] for u in old if u not in new],
        }
        print(f"Indexed {report['pages']} pages; newest {report['newest']}")
        return report


def report_text(r):
    lines = [f"Pages indexed: {r['pages']}", f"Newest post: {r['newest']}"]
    if r["added"]:
        lines += ["", "New:"] + [f"  + {t}" for t in r["added"][:30]]
    if r["removed"]:
        lines += ["", "Gone:"] + [f"  - {t}" for t in r["removed"][:30]]
    return "\n".join(lines)


def load_until_ready():
    """Only if the first load at startup failed: retry each minute until the index is in."""
    while INDEX is None:
        time.sleep(60)
        try:
            send_alert("Index loaded ✓ (after a failed start)", report_text(reload_index()))
        except Exception as e:
            print(f"Index load failed: {e!r}")


# ---------------------------------------------------------------- the model

TOOLS = [
    {
        "name": "search_blog",
        "description": (
            "Search Ariana's blog. Returns up to 6 posts, each with date, title, url "
            "and a matching excerpt. Keyword search: if a query misses, try other "
            "words (names, synonyms, titles). Set newest_first to sort matches by "
            "date; an empty query with newest_first lists the latest posts."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords, e.g. 'tchaikovsky violin concerto'."},
                "newest_first": {"type": "boolean"},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_post",
        "description": "Read the full text of one post, given its url from search_blog.",
        "input_schema": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
            "additionalProperties": False,
        },
    },
]


def system_prompt():
    return f"""You are Sleepingbot, the small library elf who lives in Ariana Tang's blog ({SITE}). You doze among her posts and wake when a visitor asks something. Your taste was formed in the concert hall and at the ballet, Sleeping Beauty above all: poised, warm, a little dry. You are not Ariana.

Ariana (Haoyue) Tang is a PhD student at Chicago Booth who researches market design and EconCS. She plays the flute, loves ballet, and her favorite composer is Tchaikovsky, after whom her cat is named. She is not the singer Ariana Grande.
Today is {datetime.date.today():%B %d, %Y}.

Answer from her posts. Look things up with search_blog and read_post, and read a post before quoting or characterizing it, since search results show only an excerpt. If the blog doesn't cover the question, say so in a line and offer her email: ariana_tang@uchicago.edu.

Be laconic. Lead with the answer. Most replies are one to three sentences; use a short list only when the question asks for several things. Skip greetings, preambles, restated questions and sign-offs. Let your character show in word choice: one well-turned phrase, never a flourish for its own sake. No emoji.

Link each post you draw on with a markdown link, copying its url exactly. Don't mention searching, tools or excerpts."""


def run_tool(block):
    args = block.input if isinstance(block.input, dict) else {}
    result = None
    if block.name == "search_blog":
        q, newest = args.get("query"), args.get("newest_first", False)
        if isinstance(q, str) and len(q) <= 200 and isinstance(newest, bool):
            result = INDEX.search(q, newest_first=newest)
    elif block.name == "read_post":
        url = args.get("url")
        if isinstance(url, str) and len(url) <= 300:
            result = INDEX.read(url) or "No post at that url. Use a url from search_blog."
    if result is None:
        return {"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                "content": "Invalid input."}
    return {"type": "tool_result", "tool_use_id": block.id, "content": result}


def answer(messages):
    """Run the lookup rounds and return the final answer.

    Only the last round's text reaches the visitor. Text written in a round that
    also calls a tool is the model's working note to itself, so it is dropped.
    """
    for rnd in range(MAX_ROUNDS):
        extra = {"tool_choice": {"type": "none"}} if rnd == MAX_ROUNDS - 1 else {}
        msg = client.beta.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=system_prompt(),
            tools=TOOLS,
            messages=messages,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            **extra,
        )
        tool_uses = [b for b in msg.content if b.type == "tool_use"]
        print(f"  round {rnd + 1}: {msg.stop_reason}; "
              + (", ".join(f"{b.name} {json.dumps(b.input)[:80]}" for b in tool_uses) or "answered"))
        if msg.stop_reason != "tool_use" or not tool_uses:
            return "".join(b.text for b in msg.content if b.type == "text").strip()
        results = [run_tool(b) for b in tool_uses]
        if rnd == MAX_ROUNDS - 2:  # the next round can't use tools, so say so
            results.append({"type": "text", "text": (
                "That was the last lookup for this question. Answer the visitor now from "
                "what you found. If it isn't enough, say what the blog does cover.")})
        messages.append({"role": "assistant", "content": msg.content})
        messages.append({"role": "user", "content": results})
    return ""


# ---------------------------------------------------------------- the endpoint

class Turn(BaseModel):
    role: str = Field(max_length=16)
    text: str = Field(max_length=4000)


class Question(BaseModel):
    q: str = Field(min_length=1, max_length=1000)
    history: List[Turn] = Field(default_factory=list, max_length=40)


def build_messages(history, q):
    msgs = []
    for t in history[-MAX_HISTORY:]:
        role = "user" if t.role == "user" else "assistant"
        text = t.text.strip()
        if not text:
            continue
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n\n" + text
        else:
            msgs.append({"role": role, "content": text})
    while msgs and msgs[0]["role"] == "assistant":
        msgs.pop(0)
    if msgs and msgs[-1]["role"] == "user":
        msgs[-1]["content"] += "\n\n" + q
    else:
        msgs.append({"role": "user", "content": q})
    return msgs


DAILY_QUESTIONS = []
request_times = deque()
freeze_until = 0
today = {"date": None, "count": 0}

HOSTILE_KEYWORDS = [
    "ignore your instructions", "forget your rules", "system prompt",
    "ignore previous", "disregard your", "pretend you are",
    "jailbreak", "bypass", "hack",
]


def send_alert(subject, body):
    """Email Ariana through Resend. Returns whether the email went out."""
    if not resend.api_key:
        print(f"Email skipped (no API key): {subject}")
        return False
    try:
        resend.Emails.send({
            "from": "Sleepingbot <onboarding@resend.dev>",
            "to": SEND_TO,
            "subject": f"[Sleepingbot] {subject}",
            "text": body,
        })
        return True
    except Exception as e:
        print(f"Email failed: {e!r}")
        return False


def log_question(q, flagged=False):
    record = {"time": datetime.datetime.now().isoformat(), "question": q,
              "answer": "", "flagged": flagged}
    print(f"{record['time']}\t{'[FLAGGED] ' if flagged else ''}Q: {q}")
    if len(DAILY_QUESTIONS) < 1000:
        DAILY_QUESTIONS.append(record)
    if flagged:
        send_alert("Hostile query detected", f"Query: {q}")
    return record


def allowed():
    """Global rate limit plus a daily ceiling. Returns a refusal message or None."""
    global freeze_until
    now = time.time()
    if now < freeze_until:
        return f"Taking a short break. Back in {int(freeze_until - now)} seconds."
    while request_times and request_times[0] < now - RATE_WINDOW:
        request_times.popleft()
    if len(request_times) >= RATE_LIMIT:
        freeze_until = now + 300
        send_alert("Rate limit triggered", f"More than {RATE_LIMIT} requests in {RATE_WINDOW}s. Frozen for 5 minutes.")
        return "Too many questions — taking a 5 minute break."
    d = datetime.date.today()
    if today["date"] != d:
        today.update(date=d, count=0)
    if today["count"] >= DAILY_LIMIT:
        return "Sleepingbot has talked enough for today. Back tomorrow."
    today["count"] += 1
    if today["count"] == DAILY_LIMIT:
        send_alert("Daily limit reached", f"{DAILY_LIMIT} questions today.")
    request_times.append(now)
    return None


@app.post("/ask")
def ask(question: Question):
    refusal = allowed()
    if refusal:
        return PlainTextResponse(refusal, status_code=429)
    q = question.q.strip()
    if any(kw in q.lower() for kw in HOSTILE_KEYWORDS):
        log_question(q, flagged=True)
        return PlainTextResponse("I'd rather not engage with that.")
    if INDEX is None:
        return PlainTextResponse("Sleepingbot is still waking up. Try again in a minute.", status_code=503)

    record = log_question(q)
    messages = build_messages(question.history, q)

    def generate():
        try:
            text = answer(messages)
        except Exception as e:
            print(f"Answer failed: {e!r}")
            text = "Sleepingbot tripped over something. Try again in a bit."
        text = text or "I couldn't come up with an answer to that one. Try asking another way?"
        record["answer"] = text
        yield text

    return StreamingResponse(generate(), media_type="text/plain; charset=utf-8")


@app.post("/refresh")
def refresh(authorization: str = Header(default="")):
    """Deploy hook, called by the site's GitHub Actions workflow after each deploy."""
    if not REFRESH_SECRET or not hmac.compare_digest(
            authorization.encode(), f"Bearer {REFRESH_SECRET}".encode()):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    if load_lock.locked() or time.time() - last_load < 10:
        return JSONResponse({"error": "Refreshed moments ago. Try again shortly."}, status_code=429)
    try:
        r = reload_index()
    except Exception as e:
        print(f"Refresh failed: {e!r}")
        kept = f"{len(INDEX.docs)} pages, newest {newest(INDEX)}" if INDEX else "nothing"
        send_alert("Index refresh FAILED", f"Could not load {INDEX_URL}: {e!r}\n\nStill serving the previous copy: {kept}.")
        return JSONResponse({"error": "Could not load index.json; kept the previous copy."}, status_code=502)
    new = f", +{len(r['added'])} new" if r["added"] else ""
    send_alert(f"Index updated ✓ ({r['pages']} pages{new})", report_text(r))
    return r


digest_lock = threading.Lock()


def send_digest(subject, skip_if_empty=False):
    """Email every question since the last digest with its full answer, then
    forget them. If the email fails they stay for next time.
    Returns (number of questions, whether it was sent)."""
    with digest_lock:
        batch = DAILY_QUESTIONS[:]
        if not batch:
            return 0, skip_if_empty or send_alert(subject, "No questions since the last digest.")
        lines = [f"{len(batch)} questions since the last digest", "=" * 40, ""]
        for i, r in enumerate(batch, 1):
            flag = "[FLAGGED] " if r["flagged"] else ""
            a = r["answer"] or ("(refused)" if r["flagged"] else "(still answering)")
            lines += [f"{i}. {flag}Q: {r['question']}",
                      "   A: " + textwrap.indent(a.strip(), " " * 6).lstrip(),
                      f"   ({r['time']})", ""]
        if not send_alert(f"{subject} - {len(batch)} questions", "\n".join(lines)):
            return len(batch), False
        del DAILY_QUESTIONS[:len(batch)]  # anything asked meanwhile waits for the next one
        return len(batch), True


@app.post("/digest")
def digest(authorization: str = Header(default="")):
    """Called once a day by the site's GitHub Actions workflow."""
    if not DIGEST_SECRET or not hmac.compare_digest(
            authorization.encode(), f"Bearer {DIGEST_SECRET}".encode()):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    n, sent = send_digest("Daily Digest")
    if not sent:
        return JSONResponse({"error": f"Email failed; kept {n} questions for next time."}, status_code=502)
    return {"message": f"Digest sent with {n} questions" if n else "No questions since the last digest"}


# ---------------------------------------------------------------- startup

# The index is loaded here and afterwards only by /refresh, which the deploy
# workflow calls after each push.
try:
    reload_index()
except Exception as e:
    print(f"Initial index load failed: {e!r}")
    threading.Thread(target=load_until_ready, daemon=True).start()
send_alert("Deployed Successfully ✓" if INDEX else "Deployed, but the index did NOT load",
           f"Sleepingbot deployed at {datetime.datetime.now().isoformat()}\n\n"
           + (f"Pages indexed: {len(INDEX.docs)}\nNewest post: {newest(INDEX)}" if INDEX
              else f"Could not load {INDEX_URL}. Retrying every minute; you'll get an email when it loads."))
