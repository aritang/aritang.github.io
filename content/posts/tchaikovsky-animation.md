---
title: "Site update: the Tchaikovsky animation"
date: 2026-12-25
draft: false
tags: ["blog", "hugo", "javascript"]
summary: "What the cat animation changes in this site's code, how it works, and how to remove it."
ShowToc: false
tchaikovsky: true
---

Merry Christmas!

This update adds an animated cat, Tchaikovsky, to the homepage and the Sleepingbot chat window. This post records what changed in the code, for later reference.

The animation adds one new folder and inserts code into four existing files. No existing line is removed.

| Path | Change |
| --- | --- |
| `static/tchaikovsky/` | New: `visit.js`, six PNG files, a README |
| `layouts/_partials/home_info.html` | 1 line: loads `visit.js` on the homepage |
| `layouts/_partials/extend_head.html` | 6 lines: loads `visit.js` on About and on posts that opt in |
| `assets/css/extended/sleepingbot.css` | 41 lines: draws the cat on the chat window |
| `assets/js/sleepingbot.js` | About 40 lines: decides whether the chat shows the cat |

Loading is decided when Hugo builds the site. The condition in `extend_head.html` is:

```go-html-template
{{- $catPost := and (eq .Section "posts") (eq .Params.tchaikovsky true) }}
{{- if and .IsPage .File (or $catPost (eq .File.Path "about.md")) }}
<script src="{{ "tchaikovsky/visit.js" | relURL }}" defer></script>
{{- end }}
```

A post therefore has no page animation unless its front matter contains `tchaikovsky: true`, as this one does. On About and opted-in posts, the script has a 40% chance of attempting one visit of about five seconds, and cancels it if the margin is too narrow or the reader is typing. The next eligible time is kept in `sessionStorage`.

Each motion is a PNG sprite sheet, a vertical strip of 176 × 152 frames, which `visit.js` draws onto a `<canvas>`. The frames have unequal durations, so each sheet has an array giving the number of 60 Hz ticks for which each drawing is held. Walking also needs a table of `[tick, distance]` pairs, so that the horizontal movement matches the drawn steps and the feet do not slide. On the homepage, an asynchronous loop alternates tail movement, walking, turning and occasional stretching. It requests no animation frames while the cat is resting or off screen.

The chat window uses a CSS animation instead, on a `::before` element that appears when the chat has the class `sb-cat`. Since the homepage already has a cat, `sleepingbot.js` must know whether the homepage is open, possibly in another tab. It uses a `BroadcastChannel`: an opening chat sends `check`, an open homepage answers `home`, and the chat adds its own cat only if no answer arrives within 160 ms. A homepage sends `left` when it closes, and open chats check again.

If the browser requests reduced motion, the homepage and chat show a still image and visits are disabled.

The installer applies the four edits with `git apply` and stops without changes if the files do not match the patch. It does not commit or push. I had Claude Code review it before use: it found no network requests or tracking in the code, and in mock repositories `--undo` restored every file exactly. Before staging, the update can be removed with `install.sh --undo`; after committing, with `git revert`.

One rule to check if the chat header looks different: `.sb .sb-name { order: -1; }` places the name first in the header, and it applies even when the cat is absent.
