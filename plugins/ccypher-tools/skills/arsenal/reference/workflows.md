# Workflows

Named playbooks for common asks against this toolbox. All tool ids come from `data/tools.json` -- use `ct_search.py` to confirm an id/capability before running rather than guessing.

---

## 1. New bug bounty target (GraphQL API)

**Input:** a target domain with a GraphQL API

1. Recon: `bb_tools.bb_recon <domain> --js --cors -o recon.json` -- finds the endpoint, detects WAF, mines JS bundles for operation names
2. If you have a session: `bb_tools.jwt_decode <token>` -- check expiry before it burns your window
3. Map the schema: `bb_tools.graphql_enum <endpoint> --cookie "..." --mutations -o schema.json`
4. Two-account IDOR: `bb_tools.idor_tester set a <token-a>` / `set b <token-b>` / `idor <url> "<query>" --vars-a ... --vars-b ...`
5. If a webhook-creation mutation exists: `bb_tools.ssrf_webhook_tester full <endpoint>`

---

## 2. New bug bounty target (general web recon, no GraphQL)

**Input:** a target domain

1. Subdomain discovery: `pentest_tools.subdomain_enum <domain> -o subs.json` -- CT logs + wildcard-aware + zone-transfer check
2. Takeover check on everything found: `bb_tools.subdomain_takeover -i subs.txt -o takeover.json`
3. Content discovery: `bb_tools.content_discovery https://target.com -o found.json`
4. Baseline headers: `bb_tools.security_headers https://target.com`
5. CORS on any API endpoints found: `bb_tools.cors_scanner https://api.target.com/...`
6. If parameters exist anywhere: `pentest_tools.vulnscan '<url-with-params>' --all -o vuln.json`

---

## 3. SSTI / deserialization suspicion

**Input:** a URL with query parameters, ideally on an app you know renders user input into templates

1. `pentest_tools.ssti_deser_scan '<url>' --all -o ssti.json`
2. If SSTI hits: pivot to RCE payloads for the identified engine manually (this tool proves the injection, it doesn't weaponize it)
3. If a Java-serialized blob fingerprint hits: flag for manual `ysoserial` follow-up, this is a lead not a confirmed exploit

---

## 4. Auth / session / account-takeover audit

**Input:** an app with login + session cookies (capture pre/post-login cookies from browser dev tools first)

1. Session fixation: `pentest_tools.auth_session_tester fixation --pre-cookie "..." --post-cookie "..." --cookie-name SESSIONID --verify-url <protected-url>`
2. Logout invalidation: `pentest_tools.auth_session_tester logout-reuse "<cookie>" <protected-url> <logout-url> --auth-indicator "<string only shown when logged in>"`
3. Username enumeration (need a cURL template with FUZZ in the username field, real `Content-Type` header included): `pentest_tools.auth_session_tester enum-user request.txt --valid admin --invalid randomuser123`
4. 2FA weak-code sweep (cURL template with FUZZ in the code field): `pentest_tools.auth_session_tester 2fa-probe request.txt --known-invalid 999999 --success-indicator "..."`
5. Any captured reset/session tokens: `pentest_tools.auth_session_tester token-entropy <token1> <token2> ...` -- offline, no requests made

---

## 5. Got RCE, need a shell

**Input:** confirmed command injection or RCE, attacker IP + listener port ready

1. `pentest_tools.revgen <ip> <port> --type python` (or `--type nc`/`bash`/`php`/`perl` depending on what's available on target)
2. Start your own listener first (`nc -lvnp <port>`) -- the tool reminds you but doesn't start it for you
3. Once caught: pivot to Metasploit or manual post-exploitation as appropriate

---

## 6. Brute-forcing a login form (authorized homelab/CTF only)

**Input:** a login form URL + session cookie

1. `pentest_tools.bruteforce --cookie <PHPSESSID> --user <username> --wordlist <file>`

---

## 7. Onboarding a new ccypher-watch client (external monitoring)

**Input:** a client's domain, written authorization to scan it

1. Save their confirmation to `authorizations/<domain>.txt` in the ccypher-watch repo (no file = no scan, enforced not just documented)
2. Add them to `targets.json` with their alert email
3. First run establishes baseline: `ccypher_watch.watch <domain>`
4. Set up billing: `ccypher_watch.billing <email> "<business name>" --amount <monthly>`
5. Demo the dashboard if useful: `ccypher_watch.dashboard --port 8080`
6. Ongoing: `ccypher_watch.run_all --email` runs on the existing Windows Task Scheduler daily job automatically -- no per-client action needed once added to `targets.json`

---

## 8. Onboarding a new ccypher-watch client (internal/LAN monitoring)

**Input:** a client site visit or VPN session, written authorization naming the exact CIDR range(s)

1. Save their sign-off to `authorizations/<client_id>.internal.txt` (separate from external authorization -- see the template in that directory)
2. Run elevated (UAC) for MAC/vendor resolution: `ccypher_watch.internal_watch <client_id> <cidr>`
3. Optional: add `--dhcp-hostnames --router-url <router-ip>` via `ccypher_watch.internal_scanner` for friendly device names
4. This is manual/on-demand, not scheduled -- it touches live client infrastructure directly

---

## 9. Own-network PC/WiFi check (not a client engagement)

**Input:** nothing, or your own home network CIDR

1. PC security: `ccypher_watch.pc_check` -- Defender, firewall, RDP, startup programs
2. LAN device inventory: `ccypher_watch.internal_scanner home-network 192.168.1.0/24` (elevated)
3. If a device needs bumping off temporarily: `ccypher_watch.wifi_bodyguard` -- destructive-flagged, confirm with the user first, own-LAN only

---

## Chaining convention

Write intermediate JSON files with a predictable prefix so a session stays reproducible:

```
./ct-<date>/<workflow>-<step>.json
```

Example:
```
./ct-2026-07-16/bugbounty-recon.json
./ct-2026-07-16/bugbounty-schema.json
```
