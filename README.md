![ccypher-tools](assets/banner.png)

# ccypher-tools — Claude Code plugin

**30 of your own tools, one interface.** Wraps CCypher Security's real, hand-built arsenal — bug bounty tooling (`bb-tools`), homelab/pentest tooling (`Pentest-tools`), and a continuous attack-surface-monitoring product (`ccypher-watch`) — across three separate repos, into a single Claude Code skill.

No Docker. No third-party binaries. Every tool here is a real script you wrote, already proven against real targets (DVWA, live bug bounty programs, your own home network).

Modeled on [AriaCodez's hackingtool plugin](https://github.com/AKCODEZ/hackingtool-plugin) (which wraps the public [Z4nzu/hackingtool](https://github.com/Z4nzu/hackingtool) 183-tool collection) — same shape (environment detection → indexed tools → search/run scripts → a skill that ties it together), but pointed at tools you actually own instead of a generic public toolkit.

---

## Install

```
/plugin marketplace add himcobe/ccypher-tools-plugin
/plugin install ccypher-tools@ccypher-tools-marketplace
```

Then just ask Claude:

```
"recon this bug bounty target: example.com"
"check this session for fixation issues"
"scan my home network"
"onboard acme-corp for external monitoring"
```

---

## How it works

Every tool invocation goes through `ct_run.py`, which:

1. Loads the tool's entry from `data/tools.json`.
2. Resolves the tool's repo on disk via `ct_env.py` — verifies the folder actually contains every expected script (not just a name match) and checks its git remote where possible. This machine has accumulated several stray duplicate folders over time (old clones, abandoned drafts); resolution is built to reject those automatically rather than picking whichever folder matches by name first.
3. Picks how to run it based on where each tool actually needs to execute:

   | Backend | When | Example tools |
   |---|---|---|
   | `native` | Windows-native Python, repo lives on disk directly | most of `bb-tools` |
   | `wsl` | Repo only exists in WSL, or needs a WSL-only binary (`dig`) | all of `Pentest-tools`, `ccypher-watch`'s external side |
   | `native-elevated` | Native Windows but needs UAC (ARP/MAC resolution) | `internal_watch`, `internal_scanner`, `wifi_bodyguard` |
   | `native-powershell` | PowerShell script | `pc_check.ps1` |

4. Executes, classifies failures (permission-denied → elevation hint, repo-not-found → shows rejected candidates and why), returns structured JSON.

---

## Tool inventory (30 tools across 3 repos)

### 🎯 Bug Bounty — `bb-tools` (9 tools)

| Tool | What it does |
|---|---|
| `bb_tools.jwt_decode` | Decodes JWT claims + expiry countdown |
| `bb_tools.graphql_enum` | Maps GraphQL schema fields via validation-error probing, works with introspection off |
| `bb_tools.idor_tester` | Two-account session manager, fires queries as either account |
| `bb_tools.bb_recon` | Finds GraphQL endpoints, detects WAF, mines JS bundles for op names |
| `bb_tools.ssrf_webhook_tester` | Webhook.site catcher + cloud-metadata payload sweep, confirms live delivery |
| `bb_tools.subdomain_takeover` | Finds dangling CNAMEs (GitHub Pages, S3, Heroku, Netlify, etc.) |
| `bb_tools.cors_scanner` | Flags reflected/wildcard ACAO + credentials:true |
| `bb_tools.content_discovery` | ffuf-style path brute force with soft-404 filtering |
| `bb_tools.security_headers` | Missing HSTS/CSP/cookie-flag checker |

### 🛠️ Homelab / Pentest — `Pentest-tools` (10 tools)

| Tool | What it does |
|---|---|
| `pentest_tools.revgen` | Reverse shell payload generator (bash/python/nc/php/perl) |
| `pentest_tools.bruteforce` | HTTP login brute forcer |
| `pentest_tools.recon` | Subdomain/port/tech recon (80-word list) |
| `pentest_tools.osint` | Username/email OSINT across 25 platforms |
| `pentest_tools.vulnscan` | Auto SQLi/XSS/LFI scanner |
| `pentest_tools.report` | PDF pentest report generator |
| `pentest_tools.idor_tester_curl` | cURL-driven cross-account IDOR tester with VULNERABLE/BLOCKED/REVIEW classification |
| `pentest_tools.ssti_deser_scan` | SSTI (6 engines) + insecure deserialization scanner |
| `pentest_tools.subdomain_enum` | CT-log + wildcard-aware + zone-transfer subdomain enum |
| `pentest_tools.auth_session_tester` | Fixation / logout-reuse / username-enum / 2FA-probe / token-entropy |

### 📡 Monitoring — `ccypher-watch` (11 tools)

| Tool | What it does |
|---|---|
| `ccypher_watch.watch` | External recon + diff for one domain |
| `ccypher_watch.run_all` | Scheduled multi-client external monitoring |
| `ccypher_watch.internal_watch` | Internal LAN monitoring, one client |
| `ccypher_watch.internal_scanner` | Standalone LAN scan + DHCP hostname enrichment |
| `ccypher_watch.diff_engine` | Standalone external snapshot diff |
| `ccypher_watch.internal_diff_engine` | Standalone internal snapshot diff |
| `ccypher_watch.report_generator` | Plain-English report via Claude API |
| `ccypher_watch.dashboard` | Demo/pitch Flask dashboard |
| `ccypher_watch.billing` | Stripe subscription setup |
| `ccypher_watch.wifi_bodyguard` | ARP-spoof a device off your own LAN (destructive-flagged) |
| `ccypher_watch.pc_check` | Native Windows PC security check |

---

## Directory layout

```
ccypher-tools-plugin/
├── .claude-plugin/
│   └── marketplace.json
├── README.md
└── plugins/ccypher-tools/
    ├── .claude-plugin/plugin.json
    ├── data/tools.json
    ├── scripts/
    │   ├── ct_env.py         # repo discovery + backend detection
    │   ├── ct_run.py         # backend-aware tool runner
    │   ├── ct_search.py      # query the index
    │   ├── ct_preflight.py   # capability check
    │   └── ct_selftest.py    # (dev) smoke-test every indexed tool via --help
    └── skills/arsenal/
        ├── SKILL.md
        └── reference/
            ├── workflows.md
            └── runtime-fallbacks.md
```

---

## Updating the index

`data/tools.json` is hand-curated (30 tools is small enough that an auto-generating indexer like the upstream project's `ht_index.py` isn't worth the complexity yet). When you add a new tool to `bb-tools`/`Pentest-tools`/`ccypher-watch`, add its entry here too — id format is `<repo_short>.<script_name>`, matching the pattern already in the file.

**Run `python scripts/ct_selftest.py` after adding a tool or touching `ct_run.py`.** It smoke-tests every indexed tool through the real execution path with `--help`, catching exactly the class of bugs this repo already hit once: wrong interpreter/venv, repo-path resolution failures, shell-quoting issues. All 28 non-denylisted tools currently pass.

## Limitations

- **This machine's paths are baked into `ct_env.py`'s candidate lists** (Desktop for bb-tools/ccypher-watch, WSL home for Pentest-tools). Override via `CCYPHER_BBTOOLS_PATH` / `CCYPHER_PENTESTTOOLS_PATH` / `CCYPHER_WATCH_PATH` env vars on a different machine.
- **`native-elevated` tools need a UAC-elevated terminal.** `ct_run.py` doesn't self-elevate — it tries unelevated first and returns a hint on permission-denied.
- **No Docker fallback, on purpose.** These are your own scripts; if a repo isn't found, the fix is locating/cloning it, not pulling a container.

> **For authorized security testing, bug bounty, and your own infrastructure only.**
