---
title: "Sleepingbot's Daily Digest Upgrade"
date: 2026-12-23T12:00:00+08:00
draft: false
summary: Making the digest survive restarts, moving its trigger off my laptop, and sending without Gmail.
---

Sleepingbot email is updated to fix a few bugs. The server keeps each question and answer in memory. If the server refresh during a day, the questions would be lost. Normally, once a day a scheduled request ask for the daily sleepingbot question digest to be send — it was from my local macbook and now it's done in github.

A few events skip the queue and email alerts at once (table below).

| | Before | After |
|---|---|---|
| Redeploy | pending questions lost | mailed from a shutdown handler before the process exits |
| Daily trigger | cron job on my laptop, only when it was awake | scheduled GitHub Actions workflow |
| Secret | in the URL query string, which can end up in access logs | in an `Authorization` header, like the index refresh hook |
| Failed email | questions dropped | kept for the next digest; the run fails and GitHub notifies me |
| Answers | first 200 characters | full text |
| Gmail | the first version's script logged in with an app password | retired, with the password; no Google credential on the server |

## Send out email before server restarts

The handler only helps if the process gets time to run it. Three settings line up:

- **FastAPI:** a lifespan shutdown handler mails whatever is pending.
- **Railway:** on redeploy it sends SIGTERM, then SIGKILL after the draining window. The window is zero unless set; it is now 30 s (`RAILWAY_DEPLOYMENT_DRAINING_SECONDS`).
- **Uvicorn:** it finishes in-flight requests before running the handler. A 10 s cap (`--timeout-graceful-shutdown`) keeps a slow answer from using up the window.

## Sender

Updated from gmail to resend for sercurity.
