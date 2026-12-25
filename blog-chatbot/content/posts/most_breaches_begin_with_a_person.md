---
title: "Most Breaches Begin with a Person"
date: 2026-12-22T12:00:00+08:00
draft: false
---

Security failures that make the news tend to sound sophisticated. Most begin with something ordinary. Verizon's [2026 Data Breach Investigations Report](https://www.verizon.com/business/resources/Td15/reports/2026-dbir-data-breach-investigations-report.pdf) found that 62% of breaches involved a person who made a mistake or was tricked. The largest IT outage on record was not an attack at all: in July 2024 a [faulty CrowdStrike update](https://www.cisa.gov/news-events/alerts/2024/07/19/widespread-it-outage-due-crowdstrike-update) crashed about 8.5 million Windows computers.

AI coding agents are a new place for the same kind of mistake. An agent that runs shell commands can read anything its user can read, and one careless approval is enough to expose a private folder. Asking the agent to behave does not help much. What helps is a boundary the operating system enforces: the agent gets one project folder, and everything else stays closed whether or not anyone is paying attention.

I wrote up how to set this up for three tools on macOS:

- [Sandboxing Claude Code System-Wide on macOS](/posts/claude_code_sandbox_macos/)
- [Sandboxing Cursor on macOS](/posts/sandboxing-cursor-on-macos/)
- [Sandboxing ChatGPT System-Wide on macOS](/posts/sandboxing-chatgpt-system-wide-on-macos/)

Claude Code and Codex release new versions often, sometimes several in a week. Settings get renamed, defaults change, and new features arrive with permissions of their own. A sandbox that passed its test last month may fail it today, so rerun the probe test from time to time, and always after a major update. That part is still up to a person.
