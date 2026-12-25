# Tchaikovsky · 小柴

A small ink cat for the blog. Everything runs locally in the browser, with no third-party code, tracking or additional build step.

| Surface | Behavior |
| --- | --- |
| First homepage | Always on the top edge of the first article card. He sits, swishes his tail, takes a few steps and turns to walk back. He occasionally stretches. |
| About | A chance of one short visit in a clear side margin. |
| A blog post | The same brief visit, only when the post opts in. |
| Sleepingbot introduction, later home pages, archives and other lists | No page mascot. |
| Sleepingbot chat on any page | On the top rim unless the homepage already has Tchaikovsky. In full screen or with little space above, he sits inside the header. Closing the chat removes him. |

## Enable one post

Add this line to the existing YAML front matter under `content/posts/`.

```yaml
tchaikovsky: true
```

Use a boolean. Remove the line or set it to `false` to disable the visit. The open chat is independent of this flag.

## How it works

- `layouts/_partials/home_info.html` loads `visit.js` on the first homepage. The canvas belongs to the first `.post-entry`, follows the page when scrolling, and ignores pointer events. It shrinks to fit the space below the social icons. Walking alternates between short, randomly chosen distances. The player stops requesting animation frames during rests and when out of view.
- `layouts/_partials/extend_head.html` checks About and the post flag outside the shared footer cache. On eligible pages the probability is 40% after 5–24 seconds. A visit lasts under five seconds. A tab stores only the next eligible time in `sessionStorage`, with a 2–5 minute cooldown. Without storage the limit is once per page load. A narrow margin, typing, an open dialog or chat, or a hidden tab can prevent a visit.
- The final block of `assets/css/extended/sleepingbot.css` draws the same tail animation on the open chat. The `sb-cat` class enables him only when the chat is open and there is no homepage cat. For draggable chats, `sb-at-top` in `assets/js/sleepingbot.js` tracks the top of the viewport. The closed launcher has no cat. The chat uses root-relative image URLs, like the blog’s other Sleepingbot links.
- The homepage and open chats use `BroadcastChannel` on the same origin. The homepage takes priority. Chat waits 160 ms for replies and checks again when a homepage leaves. No polling or stored tab IDs. Without this browser feature, priority still works within the page.
- Reduced motion keeps the homepage and chat cats still and suppresses visits. Browser data saving also disables page animation where available. The homepage starts with a 4 KB seated drawing. Motion sheets load on demand at low priority. A visit requests only its chosen sheet.

## Artwork and timing

Transparent indexed PNGs are vertical strips of 176 × 152 drawings, with a resting size of up to 88 × 76 CSS pixels. The homepage scales the rise and walk together around the paw line. The player holds each painted drawing for its own number of 60 Hz ticks. Only the tail swish blends adjacent frames. Short visits fit the chosen motion into the three seconds between sliding in and out.

| File | Drawings | Purpose |
| --- | ---: | --- |
| `rest.png` | 1 | First drawing of the tail loop |
| `sway.png` | 60 | Three-second swish with a broad, ringed tip |
| `sit.png` | 30 | From rest (0–7) or after turning (22–29), continue through 8–21 to walk. Reverse 21–0 to sit |
| `walk.png` | 40 | One step cycle (154 ticks). The gait table pairs each drawing with its start time and distance. The last pair marks the loop boundary |
| `turn.png` | 48 | Turn and look back (237 ticks). The homepage changes direction at frame 18 (zero-based), with the tail upright |
| `stretch.png` | 60 | Four poses connect sitting to the loaf on the homepage. The 56-frame stretch (276 ticks) starts at index 4 and returns to the loaf |

## Verify or remove

With `hugo server`, check the first card, open and resize the chat, and compare the page source for About, Sleepingbot and an unflagged post. Only About should include `tchaikovsky/visit.js` among those three. Open chat styling is bundled in the existing CSS.

To remove an uncommitted installation, follow the undo instructions in the migration kit. For a published installation, revert the dedicated Tchaikovsky commit.
