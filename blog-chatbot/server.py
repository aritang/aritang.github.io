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
- The deploy hook (/refresh) carries no data. It needs a secret and can only
  make the bot re-download the same public index.json, at most every 10 s.
"""

import datetime
import hmac
import html
import json
import math
import os
import re
import threading
import time
import unicodedata
import urllib.request
from collections import Counter, defaultdict, deque
from typing import List

import anthropic
import resend
from fastapi import FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

SITE = "https://aritang.github.io"
INDEX_URL = os.environ.get("INDEX_URL", SITE + "/index.json")
REFRESH_SECONDS = 3600

MODEL = "claude-opus-5-5"
MAX_TOKENS = 4096   # thinking + answer
MAX_ROUNDS = 4      # model calls per question; the last one may not use tools
MAX_HISTORY = 16    # prior messages kept
RATE_LIMIT, RATE_WINDOW = 20, 60
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "300"))
REFRESH_SECRET = os.environ.get("REFRESH_SECRET", "")

SEND_TO = "ariana_tang@outlook.com"
resend.api_key = os.environ.get("RESEND_API_KEY", "")
client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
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


def reload_index():
    """Swap in a fresh copy of the live index. If loading fails, the old copy stays."""
    global INDEX, last_load
    with load_lock:
        INDEX = load_index()
        last_load = time.time()
        print(f"Indexed {len(INDEX.docs)} pages")
        return len(INDEX.docs)


def refresh_forever():
    while True:
        try:
            reload_index()
            time.sleep(REFRESH_SECONDS)
        except Exception as e:
            print(f"Index refresh failed: {e!r}")
            time.sleep(300)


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
        "eager_input_streaming": True,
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
        "eager_input_streaming": True,
        "input_schema": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
            "additionalProperties": False,
        },
    },
]


def system_prompt():
    return f"""You are Sleepingbot, the assistant on Ariana Tang's blog ({SITE}). You are not Ariana.
Ariana (Haoyue) Tang is a PhD student at Chicago Booth researching market design and EconCS. She is not the singer Ariana Grande.
Today is {datetime.date.today():%B %d, %Y}.

Find answers with search_blog and read_post, and answer only from what the posts say. If the blog doesn't cover the question, say so and offer her email: ariana_tang@uchicago.edu.
Link each post you draw on with a markdown link, copying its url exactly.
A few sentences is usually enough. Be crisp and subtly whimsical; earn it, don't perform it."""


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
    """Yield the answer text as it streams, running tools between rounds."""
    gap = False
    for rnd in range(MAX_ROUNDS):
        extra = {"tool_choice": {"type": "none"}} if rnd == MAX_ROUNDS - 1 else {}
        spoke = False
        try:
            with client.beta.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=system_prompt(),
                tools=TOOLS,
                messages=messages,
                output_config={"effort": "low"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                **extra,
            ) as stream:
                for text in stream.text_stream:
                    if gap and not spoke:
                        yield "\n\n"
                    spoke = True
                    yield text
                msg = stream.get_final_message()
        except ValueError:  # tool input the SDK couldn't parse: redo the round
            continue
        tool_uses = [b for b in msg.content if b.type == "tool_use"]
        if msg.stop_reason != "tool_use" or not tool_uses:
            return
        gap = gap or spoke
        messages.append({"role": "assistant", "content": msg.content})
        messages.append({"role": "user", "content": [run_tool(b) for b in tool_uses]})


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
    if not resend.api_key:
        print(f"Email skipped (no API key): {subject}")
        return
    try:
        resend.Emails.send({
            "from": "Sleepingbot <onboarding@resend.dev>",
            "to": SEND_TO,
            "subject": f"[Sleepingbot] {subject}",
            "text": body,
        })
    except Exception as e:
        print(f"Email failed: {e!r}")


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
        parts = []
        try:
            for piece in answer(messages):
                parts.append(piece)
                yield piece
        except Exception as e:
            print(f"Answer failed: {e!r}")
            parts.append(("\n\n" if parts else "") + "Sleepingbot tripped over something. Try again in a bit.")
            yield parts[-1]
        if not parts:
            parts.append("I couldn't come up with an answer to that one. Try asking another way?")
            yield parts[-1]
        record["answer"] = "".join(parts)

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
        return {"pages": reload_index()}
    except Exception as e:
        print(f"Refresh failed: {e!r}")
        return JSONResponse({"error": "Could not load index.json; kept the previous copy."}, status_code=502)


@app.get("/digest")
def send_digest(secret: str = ""):
    expected = os.environ.get("DIGEST_SECRET", "")
    if not expected or not hmac.compare_digest(secret.encode(), expected.encode()):
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    if not DAILY_QUESTIONS:
        send_alert("Daily Digest", "No questions today!")
        return {"message": "No questions today"}
    body = f"Daily Digest: {len(DAILY_QUESTIONS)} conversations\n\n" + "=" * 40 + "\n\n"
    for i, q in enumerate(DAILY_QUESTIONS, 1):
        flag = "[FLAGGED] " if q["flagged"] else ""
        body += f"{i}. {flag}Q: {q['question']}\n   A: {(q['answer'] or 'No answer')[:200]}...\n   ({q['time']})\n\n"
    send_alert(f"Daily Digest - {len(DAILY_QUESTIONS)} questions", body)
    count = len(DAILY_QUESTIONS)
    DAILY_QUESTIONS.clear()
    return {"message": f"Digest sent with {count} questions"}


# ---------------------------------------------------------------- startup

try:
    reload_index()
except Exception as e:
    print(f"Initial index load failed: {e!r}")


def _refresh_later():
    time.sleep(REFRESH_SECONDS if INDEX else 60)
    refresh_forever()


threading.Thread(target=_refresh_later, daemon=True).start()
send_alert("Deployed Successfully ✓",
           f"Sleepingbot deployed at {datetime.datetime.now().isoformat()}\n\n"
           f"Indexed {len(INDEX.docs) if INDEX else 0} pages from {INDEX_URL}")
