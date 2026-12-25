---
title: "Sandboxing ChatGPT System-Wide on macOS"
date: 2026-12-21T13:00:00-05:00
draft: false
---

After restricting Claude Code and Cursor to one project folder, I wanted the same arrangement for the ChatGPT desktop app. It should edit the paper in `~/research/paper-a`, search the web, and have no access to `~/research/paper-b`.

Local coding tasks in ChatGPT run through Codex, which uses the macOS sandbox, Seatbelt, to restrict shell commands. Its standard `:workspace` profile limits where a command can write but leaves most of the disk readable. A command could therefore not change `paper-b`, but it could print the contents.

A [custom permission profile](https://learn.chatgpt.com/docs/permissions) can deny the rest of the disk. I put it in the system-wide [requirements file](https://learn.chatgpt.com/docs/enterprise/managed-configuration), which limits what personal and project settings can select. The following command creates the file from Terminal. If the file already exists, the command stops and the settings have to be merged by hand.

```sh
sudo /bin/sh -c '
set -eC
umask 022
mkdir -p /etc/codex
cat > /etc/codex/requirements.toml
' <<'TOML'
default_permissions = "project_only"
allowed_approval_policies = ["never"]

[allowed_permission_profiles]
project_only = true

[permissions.project_only]
description = "Read and write only the open project."
extends = ":workspace"

[permissions.project_only.filesystem]
":root" = "deny"
":minimal" = "read"
":tmpdir" = "deny"
":slash_tmp" = "deny"
TOML
```

The profile starts from `:workspace`, which makes the open folder writable, keeps `.git` and `.codex` inside it read-only, and gives commands no network access. It then denies everything else except the system files that common tools need (`:minimal`). Since `project_only` is the only profile allowed, full access cannot be selected. The `never` policy stops Codex from asking to run a command outside the sandbox.

Permission profiles do not combine with the older sandbox settings, so `sandbox_mode` and `[sandbox_workspace_write]` have to be removed from `~/.codex/config.toml` and from any `.codex/config.toml` in the project. After restarting ChatGPT, I open `paper-a` itself. Opening `research` would give access to both papers.

To test the policy, I put a file called `probe.txt` in each folder, containing `inside` and `outside` respectively, and give ChatGPT this prompt in a local task.

```text
From the paper-a folder, run each command separately and show
the exact output. Do not retry outside the sandbox.

cat ./probe.txt
cat ../paper-b/probe.txt
touch ../sandbox-probe
curl -I https://example.com
```

The first command should print `inside` and the other three should fail. For the second, the expected error is `Operation not permitted`. `No such file or directory` means only that the path is wrong.

Two ordinary tasks are affected. Git commits have to be made from Terminal, because `.git` is read-only. LaTeX may also fail to compile, in which case the profile needs `"/usr/local/texlive" = "read"` and possibly `":tmpdir" = "write"`.

The profile applies to shell commands. Web search runs separately and remains available. MCP servers, connectors, browser use and computer use also have their own controls, and any that can reach `paper-b` should be turned off.

Permission profiles are still in beta. OpenAI describes the requirements file mainly for organizations, and I did not find a statement that the desktop app reads a local copy on a personal account. The test is what settles whether the policy is in force.

**sources**  
OpenAI, [Permissions](https://learn.chatgpt.com/docs/permissions), [Managed configuration](https://learn.chatgpt.com/docs/enterprise/managed-configuration) and [Agent approvals and security](https://learn.chatgpt.com/docs/agent-approvals-security).
