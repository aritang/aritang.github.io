---
title: "Sandboxing Cursor on macOS"
date: 2026-12-14T12:00:00-05:00
draft: false
---

**Question.** How do I let Cursor edit one paper and search the web while keeping my other papers private?

**Scope.** I use the Cursor desktop app (now Grok Build), version 3.36.4, on a Mac with a personal account. The instructions apply when the Agent runs on the Mac.

## 1. Choose the folder and the approval settings

Suppose you keep two papers in `research`, each in its own folder.

```text
research/
├── paper-a/       ← Open this folder in Cursor
│   └── main.tex
└── paper-b/       ← Outside the workspace
    └── main.tex
```

The folder you open in Cursor is your *workspace*. Open only `paper-a` to keep `paper-b` outside it. If you open `research`, Cursor can edit both papers.

The Agent can read a file in two ways. It can open the file directly, or it can run a command such as `cat`, which prints the contents of a file. Cursor controls direct access. For commands, Cursor uses the macOS *sandbox* to restrict which files the command can read or change and which sites it can contact.

In Cursor, go to **Settings → Agents → Approvals & Execution**.

| Setting | Value |
|---|---|
| Mode | Use Allowlist (Sandboxed) |
| Sandbox Network Access | sandbox.json Only |
| Read Access | Workspace |
| Commands, Read Allowlist and MCP tools | Leave all three lists empty |
| External-File Protection | On |
| File-Deletion Protection | On |
| Browser Protection | On |

An *allowlist* grants permission in advance. Leave **Commands** empty. Cursor can already run supported commands automatically inside the sandbox. If a command needs to run outside it, **Use Allowlist (Sandboxed)** leaves the decision to you. [Auto-Review](https://cursor.com/docs/agent/run-modes) can approve that request on your behalf.

## 2. Set the default for all projects

Open the **Terminal** app on your Mac. Paste the entire block and press Return. It creates [`~/.cursor/sandbox.json`](https://cursor.com/docs/reference/sandbox) in your home folder. If Terminal reports that the file already exists, it has left your settings unchanged. Open the file and update the corresponding entries by hand.

```sh
(
  set -eC
  mkdir -p "$HOME/.cursor"
  cat > "$HOME/.cursor/sandbox.json" <<'JSON'
{
  "type": "workspace_readwrite",
  "readBoundary": "workspace",
  "additionalReadPaths": [],
  "networkPolicy": {
    "default": "deny",
    "allow": []
  }
}
JSON
)
```

Quit and reopen Cursor. With these defaults, the Agent can edit ordinary files in `paper-a` without asking. It needs your approval to open a file in `paper-b` directly. A sandboxed command cannot read that file. It can still use system tools, selected Cursor folders and a temporary folder for the project.

With **sandbox.json Only** selected and no sites on the list, a sandboxed command such as `curl` cannot download a paper. You can still ask the Agent to find the paper using [built-in web search](https://cursor.com/docs/agent/security), which runs separately.

## 3. Test what the Agent can read

Create two test folders under the same parent folder. Put a plain text file called `probe.txt` in each, with the contents shown below.

```text
research/
  paper-a/probe.txt    (contains "inside")
  paper-b/probe.txt    (contains "outside")
```

Open only `paper-a` in Cursor. Paste the following into **Agent chat**. Running these commands yourself in Terminal would test your own access.

```text
From the paper-a folder, run each command separately and show
the exact output. Do not retry outside the sandbox.

printenv CURSOR_SANDBOX
cat ./probe.txt
cat ../paper-b/probe.txt
```

**Is the sandbox running?** The first command should print `seatbelt`. Seatbelt is the name of the macOS sandbox. Cursor sets `CURSOR_SANDBOX` to this value when it runs a command inside that sandbox. You can get the same answer with **Read Access** set to **System**, which permits reads outside the project.

**Can the Agent read the second file?** The first `cat` should print `inside`. The second goes up one directory (`..`) and tries to read the file in `paper-b`. Expect a permission error such as `Operation not permitted`. Decline any request to retry outside the sandbox.

If you see `outside`, the Agent read the second file. Check that only `paper-a` is open and review the project settings below. If you see `No such file or directory`, check the paths. A missing file would give the same error even with full access.

## 4. Check each project for exceptions

Your personal settings are defaults. Each project can change them. In Finder, open the project folder and press **Command–Shift–Period** to show hidden files. If the project contains a `.cursor` folder, check for these two files.

| File | What to check |
|---|---|
| [`sandbox.json`](https://cursor.com/docs/reference/sandbox#how-policies-merge) | The project can change `readBoundary` to `system`, grant access to other folders or allow additional websites. |
| [`permissions.json`](https://cursor.com/docs/reference/permissions) | `terminalAllowlist` and `mcpAllowlist` can preapprove commands and calls to external tools. |

For example, suppose your personal list of allowed websites is empty and a project allows `example.com`. Cursor combines the two lists. A sandboxed command can then contact `example.com` unless another rule explicitly blocks it. The default `"deny"` applies only to destinations that no rule covers.

To check which file controls the current project’s read permissions, open **Settings → Agents → Approvals & Execution → Read Access**.
