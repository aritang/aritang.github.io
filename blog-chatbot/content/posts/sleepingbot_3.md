---
title: "Sleepingbot 3.0"
date: 2026-12-16T12:00:00+08:00
draft: false
summary: Lexical search over the site's own index, safety by construction, and a half rest for a logo.
---

Sleepingbot answers questions about this blog. Version 3.0 rebuilds how it finds posts, what it is allowed to touch, and how it sits on the page.

## finding the right post

[Version 2.0](/posts/sleepingbot_technical) worked in two stages. Claude picked up to four posts from a list of titles and then answered from the first 4,000 characters of each. A post whose title didn't hint at its content was never picked, and long posts were cut off before the part that mattered. The posts were also a copy synced into the server's repository, so a new post reached the bot only after a sync and a redeploy.

The source of truth is now the blog itself. Hugo already publishes `index.json` for the site search, with the title, URL and full text of every page, and I added the date. The server downloads that file and builds a BM25 index in memory. A document $d$ scores against a query $q$ as

$$\text{score}(q,d)=\sum_{t\in q}\text{IDF}(t)\cdot\frac{f(t,d)\,(k_1+1)}{f(t,d)+k_1\left(1-b+b\,\frac{|d|}{\text{avgdl}}\right)},$$

where $f(t,d)$ counts term $t$ in $d$, with $k_1=1.2$ and $b=0.75$. Titles count three times. Tokens are lowercased with accents folded, so "Dvořák" matches "dvorak", and Chinese or Japanese text is split into overlapping character bigrams because those scripts have no spaces between words. Over about 1,140 pages a query takes around 2 ms, with no embedding model or vector database. Questions about a personal blog usually name something specific (a composer, a paper, a city), and lexical matching handles that precisely.

The model runs the search itself. Claude (Opus 5.5, at low effort) gets two tools: `search_blog` returns the top six matches with date, title, URL and a snippet, and can sort by date so that "her latest concert" works; `read_post` returns one post in full. The prompt asks it to read a post before quoting or characterizing it, since a snippet is not the post. Each question gets at most six model calls. After the fifth call's lookups the server adds a note that the next call must answer, and the sixth call cannot use tools at all, so every question ends in an answer.

One bug from testing shaped that loop. Asked whether I like Wagner, the bot began its reply with "Need her reaction." That line was a note the model wrote to itself between tool calls, and the server had streamed it to the reader along with the answer. Intermediate rounds now stay on the server, and only the final round's text is sent.

## safety by construction

Instructions in a prompt can be talked around, so the safety rules are enforced by what the bot can reach rather than by what it is told. Sleepingbot knows the blog and nothing else, and it can only do things that are harmless even if a visitor persuades it to do them.

What it sees is the public `index.json`, the same text any reader can open. The repository, the server's files, its environment variables and its API keys never enter the model's context, so there is nothing about the site's infrastructure to extract. What it can do is call two read-only functions over that in-memory copy. `read_post` accepts only URLs that are in the index, so it cannot be used to fetch arbitrary pages. There is no web access, no code execution and no write path.

What it says is treated as untrusted. The widget builds each reply from text nodes, and the only markup it recognizes is bold and links that point back to this blog. A successful prompt injection could make the bot say something odd, but it cannot run script in the page or send a reader to another site.

The server around the model is narrow as well. The API docs and OpenAPI schema are disabled, CORS admits only the blog (and a local preview), and requests are bounded: a question is at most 1,000 characters and the history at most 40 turns. Cost has hard ceilings of 20 questions a minute across all visitors before a five-minute pause, 300 questions a day, six model calls per question, and a fixed token cap per call. A keyword filter for obvious abuse remains as a cheap first pass, but nothing depends on it.

## staying current

The index changes only when I publish, so that is the only time the server reloads it. The GitHub Actions workflow that deploys the site now ends with one more job: once the Pages deploy finishes, it sends `POST /refresh` with a bearer secret, and the server re-downloads `index.json` with a cache-busting query string. There is no polling schedule, and apart from that call the server loads the index only when it starts. The endpoint takes no input beyond the secret. Even with a leaked secret, the most a caller can do is make the bot re-read the same public file, at most once every ten seconds. If the download fails or comes back empty, the previous copy stays in place.

```
push ──▶ Actions ──▶ Pages deploy ──▶ POST /refresh ──▶ server re-reads index.json

reader ──▶ widget ──▶ /ask ──▶ Claude ⇄ search_blog, read_post ──▶ final answer only
```

## voice

The persona is a small library elf who lives in the blog, with taste formed in the concert hall and at the ballet, Sleeping Beauty above all. The instructions that matter most are about length: lead with the answer, usually in one to three sentences, with no greetings, sign-offs or emoji, and link every post it draws on. If the blog doesn't cover a question, it says so in a line and offers my email.

## on the page

The chat is a single script of about 3 KB gzipped that floats on every page. Its state lives in `sessionStorage`, so the conversation follows the reader across pages and reloads within a tab and disappears when the tab closes. It has three modes: a launcher, a window and full screen. Opening and closing animate only `transform` and `opacity`, which the browser composites cheaply, while switching between window and full screen eases the box itself. The window can be dragged by its header and resized from any corner, and its geometry is stored relative to the bottom-right corner and refitted whenever the viewport changes. Following a link from full screen lands on the post with the chat shrunk to a window, so the post is actually visible.

The logo is a half rest, the notation for a short silence, sitting on its staff line. On the launcher its eyes are two closed slits. When the chat opens they become dots, and they blink now and then. I also tried a fermata drawn from Bravura, the reference font of the SMuFL music-notation standard. It was elegant, but the rest reads as "sleeping bot" more directly. The launcher's gradient runs from sky blue to lavender. Browsers interpolate gradients in sRGB, where that pair passes through a duller, greyer middle, so the intermediate stops are computed in OKLCH instead. At night the gradient runs from midnight blue to dusk indigo.

Its logo is a rest, which is also the brief: say little, and only what's written.
