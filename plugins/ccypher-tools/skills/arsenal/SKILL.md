---
name: arsenal
description: CCypher Security's own toolbox -- 30 custom-built tools across bug bounty (GraphQL/IDOR/CORS/subdomain-takeover), homelab pentest (SSTI, deserialization, auth/session, recon), and continuous attack-surface monitoring (ccypher-watch). Use whenever the user asks to test a bug bounty target, audit a web app for SSTI/IDOR/CORS/auth issues, enumerate subdomains, run/manage a ccypher-watch client scan, or check a session/2FA/token for weaknesses. All tools are real Python/PowerShell scripts across three repos on this machine -- no Docker, no third-party binaries.
---

# CCypher Arsenal Skill

Your own tools, indexed and runnable through one interface. No Docker, no installing anyone else's binaries -- these are real scripts you wrote, each already proven against a real target this repo's history.

## Step 0 -- Preflight (run first, every session)

```bash
python ${CLAUDE_PLUGIN_ROOT}/scripts/ct_preflight.py
```

Read the `verdict`:

- **`ready`** -- all 3 repos resolved, state it in one sentence and start work.
- **`partial`** -- some repo/tool missing WSL or a native Python issue; tell the user what's in `recommendations`, offer reduced coverage.
- **`blocked`** -- a repo couldn't be located at all. Surface `rejected_candidates` (this machine has had stray duplicate folders before -- e.g. old `Pentest-tools` clones -- so a rejection often means "found a stale copy, not the real one," not "nothing exists").

## Tool-first defaults

| Ask | Default chain |
|-----|----------------|
| New bug bounty GraphQL target | `bb_tools.bb_recon --js --cors` -> `bb_tools.graphql_enum` -> `bb_tools.idor_tester` |
| General web recon on a new target | `pentest_tools.subdomain_enum` -> `bb_tools.content_discovery` -> `bb_tools.security_headers` -> `bb_tools.cors_scanner` |
| Webhook-creation feature found | `bb_tools.ssrf_webhook_tester full <endpoint>` |
| Any subdomain list in hand | `bb_tools.subdomain_takeover -i <list>` |
| SSTI / deserialization suspicion | `pentest_tools.ssti_deser_scan --all` |
| Session/auth/2FA audit | `pentest_tools.auth_session_tester` (pick subcommand: fixation / logout-reuse / enum-user / 2fa-probe / token-entropy) |
| Got RCE, need a shell | `pentest_tools.revgen <ip> <port> --type python` |
| Client wants external monitoring | `ccypher_watch.watch <domain> --report --email` (needs `authorizations/<domain>.txt` first) |
| Client wants internal/LAN monitoring | `ccypher_watch.internal_watch <client> <cidr>` (native, elevated, separate authorization file) |
| Onboarding a paying client | `ccypher_watch.billing <email> "<name>" --amount <n>` |

Anti-patterns: hand-writing a `for`-loop of `curl` calls when `bb_tools.content_discovery` or `pentest_tools.vulnscan` already does it with baseline/soft-404 handling; re-deriving subdomain enum logic when `pentest_tools.subdomain_enum` already does CT-log + wildcard-aware + zone-transfer; guessing whether a repo exists instead of running preflight first.

## The execution model

Every tool runs through `ct_run.py`, which:

1. Loads the tool's entry from `data/tools.json` (id, script, repo, backend, interpreter).
2. Resolves the tool's repo on disk via `ct_env.py` -- verifies the folder actually contains every expected script (not just a name match) and, where possible, that its git remote matches the real GitHub repo. This machine has picked up several stray duplicate/stale folders over time; resolution is built to reject those, not just find *a* folder.
3. Picks how to invoke based on the tool's `backend`:
   - `native` -- runs directly on Windows Python.
   - `wsl` -- runs via `wsl -e bash -lc '...'` (repo lives in WSL, or the tool needs a WSL-only binary like `dig`).
   - `native-elevated` -- native Windows, but the tool needs UAC elevation (nmap ARP/MAC resolution). If it fails with a permission-pattern error, `ct_run.py` returns a hint to re-run elevated rather than silently guessing.
   - `native-powershell` -- `pc_check.ps1`, run via `pwsh`/`powershell`.
4. Returns JSON: `status` (`ok`/`error`/`timeout`/`fallback`), `stdout`, `stderr`, `returncode`, `argv`, `tool`, `title`.

Two pre-blocks (bypass with `--force`):
- `interactive` tools invoked with no args (their no-args mode waits on stdin, which a captured pipe can't answer -- pass the value as an argument instead, per the tool's `example_usage`).
- `destructive` tools (currently only `ccypher_watch.wifi_bodyguard`) -- confirm with the user first, this cuts a real device off a real network.

## Bundled scripts

All at `${CLAUDE_PLUGIN_ROOT}/scripts/`. Emit JSON.

| Script | Purpose |
|---|---|
| `ct_preflight.py` | **Run first.** Repo/backend capability check. |
| `ct_search.py` | Query the index (`--q`, `--category`, `--tag`, `--repo`, `--backend`, `--capability`). |
| `ct_env.py` | Low-level repo discovery + backend detection. (Preflight wraps this.) |
| `ct_run.py` | Execute. `<tool_id> --args "..."`, `--force` to bypass interactive/destructive pre-blocks, `--timeout N`. |
| `ct_selftest.py` | Dev tool -- smoke-tests every indexed tool via `--help` through the real execution path. Run after adding a new tool to the index or changing `ct_run.py`'s backend logic. |

## Golden path

1. **Preflight** -- handle verdict per Step 0.
2. **Find tool ids** -- `ct_search.py --q "<keyword>"` or `--category bug_bounty|homelab|monitoring`. Don't guess ids; they're namespaced (`bb_tools.*`, `pentest_tools.*`, `ccypher_watch.*`).
3. **Check `notes` and `capabilities` in the search result** before running -- several tools have real caveats worth knowing (e.g. `pentest_tools.subdomain_enum`'s crt.sh 502s, `pentest_tools.auth_session_tester`'s Content-Type-header requirement for cURL templates, `bb_tools.idor_tester` vs `pentest_tools.idor_tester_curl` being two different implementations with the same script name).
4. **Execute** -- `ct_run.py <tool_id> --args "..."`.
5. **Parse status:** `ok` -> summarize; `error` -> read stderr, decide whether to retry (e.g. re-run elevated); `fallback` -> read the message, it already tells you exactly what's needed; `timeout` -> raise `--timeout` or narrow scope.
6. **Compose** -- e.g. `bb_recon -> graphql_enum -> idor_tester`, `subdomain_enum -> content_discovery -> security_headers -> cors_scanner`. Feed outputs forward.

## Two IDOR testers, same script name, different tools

`bb_tools.idor_tester` (session-set-based: `set a/b`, `run`, `idor`, `swap`) and `pentest_tools.idor_tester_curl` (cURL-file + FUZZ-marker, signature/similarity diffing) are genuinely different implementations that happen to share a filename. Use `ct_search.py --q idor` to see both side by side before picking one -- the cURL-driven one is generally the stronger choice for anything beyond a quick two-account check, since its VULNERABLE/BLOCKED/REVIEW classification is evidence-based rather than just status-code comparison.

## References

- `${CLAUDE_PLUGIN_ROOT}/skills/arsenal/reference/workflows.md` -- named playbooks
- `${CLAUDE_PLUGIN_ROOT}/skills/arsenal/reference/runtime-fallbacks.md` -- what to do per fallback reason
