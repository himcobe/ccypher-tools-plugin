# Runtime fallbacks

`ct_run.py` tries the real invocation first. When it can't proceed, it returns `status: "fallback"` with a `reason` and a `message` that already says what to do -- read `message` to the user rather than re-deriving advice.

---

## Pattern: repo_not_found

The tool's repo wasn't found at any known candidate path (or an env var override wasn't set).

```
──── <tool title>: repo not found ─────────────
Couldn't locate the '<repo>' repo. Rejected candidates:
  <path> -- <reason>
  <path> -- <reason>

This machine has picked up stray duplicate folders before (old clones,
abandoned drafts with the same name but missing files) -- a rejection
usually means "found something, but not the real thing," not "nothing
exists." Check the rejected paths' reasons before assuming the repo is
actually missing.

Fix: set the environment variable named in the recommendation, or
re-clone the repo to one of the candidate paths.
─────────────────────────────────────────────────
```

---

## Pattern: wrong_location

A tool is marked `native` or `native-elevated` but its repo was only found via WSL.

```
──── <tool title>: wrong location ─────────────
This tool needs to run natively on Windows, but its repo only exists
in WSL right now. Likely the Windows-side clone is missing or the tool
was mis-tagged in tools.json.

Fix: clone/copy the repo to a Windows-native path, or if this tool
genuinely doesn't need anything Windows-specific, it may be
mis-classified -- consider re-tagging it 'wsl' in tools.json.
─────────────────────────────────────────────────
```

---

## Pattern: interactive

Tool was invoked with no `--args` and is flagged `interactive` (its no-args mode waits on stdin).

```
──── <tool title>: needs an argument, not stdin ──
This tool's no-args mode waits on a pasted value, which a captured
pipe can't answer. Pass the value as an argument instead -- see the
tool's example_usage from ct_search.py -- or pass --force to attempt
the no-args run anyway (it will likely hang/timeout).
─────────────────────────────────────────────────
```

---

## Pattern: destructive

Tool is flagged `destructive` (currently only `ccypher_watch.wifi_bodyguard`) and `--force` wasn't passed.

```
──── <tool title>: confirm before running ────
This tool takes a real action against a real device on a real
network (ARP-spoofing a device off Wi-Fi). Confirm with the user
first -- who, and that it's their own network -- then re-run with
--force.
─────────────────────────────────────────────────
```

**Don't bypass this pre-block on your own judgment.** It exists specifically so a destructive action never fires without the user explicitly saying so in this conversation.

---

## Pattern: permission_denied (native-elevated tools)

A `native-elevated` tool (`internal_watch`, `internal_scanner`, `wifi_bodyguard`) ran but failed with a permission-pattern error. `ct_run.py` attaches a `hint` field rather than retrying automatically -- there's no safe non-interactive way to self-elevate a UAC prompt.

```
──── <tool title>: needs admin elevation ──────
<hint field verbatim>

Ask the user to re-run Claude Code (or just this command) from an
elevated terminal, then retry.
─────────────────────────────────────────────────
```

---

## Pattern: timeout

The command ran past `--timeout` (default 180s). Partial stdout/stderr may still be present -- summarize what's there.

Options:
1. Raise it: `ct_run.py <tool_id> --args "..." --timeout 900`
2. Narrow scope (fewer hosts/paths/wordlist entries)
3. For `ccypher_watch.internal_scanner`/`internal_watch` specifically: a single `-sV` pass across a full `/24` is known to time out even elevated -- this is why the tool does two-phase discovery-then-scan internally; if it's still timing out, the live-host count is unusually high for this network.

---

## Pattern: unclassified error

`ct_run.py` surfaces the raw `stdout`/`stderr`/`returncode` when it can't classify the failure. Read the actual stderr line rather than guessing -- most of these tools print a clear reason (missing `dig`, a dependency not installed in the WSL venv, a malformed cURL template missing `FUZZ`, etc.).

---

## Anti-patterns -- don't do these

- **Don't pre-emptively bail based on `capabilities` flags alone.** Try the run first; only surface a fallback block when `ct_run.py` actually returns `status: fallback` or a permission-pattern error.
- **Don't paraphrase the command.** Quote the exact `argv`/command from the JSON result.
- **Don't silently retry a `destructive`-flagged tool with `--force`** on your own judgment -- that pre-block exists so the user explicitly says go.
- **Don't assume a `repo_not_found` means the repo is gone.** Read `rejected_candidates` first -- it's very likely a stray duplicate got picked instead, not that the real thing vanished.
