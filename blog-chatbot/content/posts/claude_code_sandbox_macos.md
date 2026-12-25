---
title: "Sandboxing Claude Code System-Wide on macOS"
date: 2026-12-17T12:00:00-05:00
draft: false
---

Suppose I keep two papers in separate folders under `~/research`. Each has a file called `main.tex`. I want Claude Code to edit the first paper without asking me to approve each change. I also want to keep it from reading the second.

Claude can replace a variable name in `main.tex` with its `Edit` tool. It can make precisely the same change by running `sed` in a shell. The [write restriction](https://code.claude.com/docs/en/settings-reference#permissions-blockwritesoutsideworkingdirectories) on `Edit` has no effect on `sed`, so I need a separate restriction on the shell.

On macOS, both restrictions go in the same [system-wide settings file](https://code.claude.com/docs/en/managed-settings#deploy-a-managed-settings-file), which takes precedence over personal and project settings. The write restriction requires Claude Code 2.1.314 or later. The following command creates the file from Terminal. If the file already exists, the command stops and the settings have to be merged by hand.

```sh
sudo /bin/sh -c '
set -eC
umask 022
mkdir -p "/Library/Application Support/ClaudeCode"
cat > "/Library/Application Support/ClaudeCode/managed-settings.json"
' <<'JSON'
{
  "sandbox": {
    "enabled": true,
    "allowUnsandboxedCommands": false,
    "failIfUnavailable": true
  },
  "permissions": {
    "blockReadsOutsideWorkingDirectories": true,
    "blockWritesOutsideWorkingDirectories": true,
    "disableBypassPermissionsMode": "disable"
  }
}
JSON
```

The `sandbox` settings tell Claude Code to run shell commands in a sandbox and refuse requests to retry them outside it. If the sandbox fails its initial checks, Claude Code exits. The `permissions` settings confine Claude’s file tools to the working directories, with a few exceptions for Claude’s own files, and disable the option to bypass permission checks.

[Web search](https://code.claude.com/docs/en/sandbox-reference#what-runs-outside-the-sandbox) remains available because it runs outside the shell sandbox. This distinction also matters for programs that can reach local files. Hooks, local MCP servers and commands explicitly excluded from the sandbox can still have wider access.

I can now start a new session in the first paper’s folder with [automatic approval for ordinary edits](https://code.claude.com/docs/en/settings-reference#permissions-defaultmode).

```sh
cd ~/research/paper-a && claude --permission-mode acceptEdits
```

Inside Claude Code, `/status` should list `Enterprise managed settings (file)`. The message from `/sandbox` saying that higher-priority settings prevent changes is expected. To test the restriction, I can ask Claude to run `touch ~/sandbox-probe` in Bash, using a filename that does not already exist. Even if I approve the command, macOS should refuse to create the file and report `Operation not permitted`.

The policy applies across the Mac, but the choice of working directory determines which papers Claude can edit. If I start it one level up, in `~/research`, I have given it access to both papers. In `acceptEdits` mode that includes permission to delete ordinary files in either folder without asking.

**Sources**  
Anthropic, [Managed settings](https://code.claude.com/docs/en/managed-settings), [Settings reference](https://code.claude.com/docs/en/settings-reference) and [Bash sandboxing reference](https://code.claude.com/docs/en/sandbox-reference).
