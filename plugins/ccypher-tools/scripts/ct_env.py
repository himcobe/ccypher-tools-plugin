#!/usr/bin/env python3
"""
ct_env.py -- Detect execution environment and locate the three source repos
(bb-tools, Pentest-tools, ccypher-watch) on disk.

Unlike a plugin wrapping installed CLI binaries, these "tools" are specific
Python/PowerShell scripts inside specific git repos. This machine has picked
up several stray duplicate folders over time (old clones, abandoned drafts)
with the same or similar names -- so resolution doesn't just check "does a
folder with this name exist", it verifies the folder actually contains every
script this plugin expects to find, and prefers a real git repo whose remote
matches the known GitHub URL.

Prints JSON: host OS, WSL availability, native Python identity (real install
vs Windows Store app-execution-alias stub), pwsh availability, and a
"repos" section with resolved path + backend location for each of the three
repos (or null + rejected_candidates if none qualified).
"""

import json
import os
import platform
import shutil
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
# plugin root: .../ccypher-tools-plugin/plugins/ccypher-tools/scripts -> up 3
PLUGIN_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DESKTOP_GUESS = os.path.dirname(PLUGIN_REPO_ROOT)  # sibling repos usually live here

REPO_SPECS = {
    "bb-tools": {
        "env_var": "CCYPHER_BBTOOLS_PATH",
        "github_remote_substr": "himcobe/bb-tools",
        "expected_files": [
            "jwt_decode.py", "graphql_enum.py", "idor_tester.py", "bb_recon.py",
            "ssrf_webhook_tester.py", "subdomain_takeover.py", "cors_scanner.py",
            "content_discovery.py", "security_headers.py",
        ],
        "windows_candidates": [os.path.join(DESKTOP_GUESS, "bb-tools")],
        "wsl_candidates": ["~/bb-tools"],
    },
    "pentest-tools": {
        "env_var": "CCYPHER_PENTESTTOOLS_PATH",
        "github_remote_substr": "himcobe/pentest-tools",
        "expected_files": [
            "revgen.py", "bruteforce.py", "recon.py", "osint.py", "vulnscan.py",
            "report.py", "idor_tester.py", "ssti_deser_scan.py", "subdomain_enum.py",
            "auth_session_tester.py",
        ],
        # This repo only lives in WSL on this machine -- there is no real native
        # Windows clone, just stray README-only folders left over from copy/paste.
        "windows_candidates": [],
        "wsl_candidates": ["~/Pentest-tools", "~/pentest-tools"],
    },
    "ccypher-watch": {
        "env_var": "CCYPHER_WATCH_PATH",
        "github_remote_substr": "himcobe/ccypher-watch",
        "expected_files": [
            "watch.py", "run_all.py", "internal_watch.py", "internal_scanner.py",
            "diff_engine.py", "internal_diff_engine.py", "report_generator.py",
            "billing.py", "wifi_bodyguard.py", "pc_check.ps1",
        ],
        "windows_candidates": [os.path.join(DESKTOP_GUESS, "ccypher-watch")],
        "wsl_candidates": ["~/ccypher-watch"],
    },
}


def _has(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def _detect_host() -> str:
    s = platform.system().lower()
    if s == "darwin":
        return "macos"
    if s in ("linux", "windows"):
        return s
    return "unknown"


def _wsl_available() -> tuple[bool, list[str]]:
    if not _has("wsl"):
        return False, []
    try:
        r = subprocess.run(["wsl", "-l", "-q"], capture_output=True, timeout=5)
        if r.returncode != 0:
            return False, []
        try:
            text = r.stdout.decode("utf-16")
        except UnicodeDecodeError:
            text = r.stdout.decode("utf-8", errors="replace")
        text = text.replace("\x00", "")
        distros = [ln.strip() for ln in text.splitlines() if ln.strip()]
        real = [d for d in distros if "docker-desktop" not in d.lower()
                and "rancher-desktop" not in d.lower() and "podman-machine" not in d.lower()]
        return bool(real), real
    except (subprocess.TimeoutExpired, OSError):
        return False, []


def _wsl_run(bash_cmd: str, timeout: int = 25) -> tuple[int, str]:
    try:
        r = subprocess.run(["wsl", "-e", "bash", "-lc", bash_cmd],
                           capture_output=True, timeout=timeout)
        out = r.stdout.decode("utf-8", errors="replace") + r.stderr.decode("utf-8", errors="replace")
        return r.returncode, out
    except (subprocess.TimeoutExpired, OSError) as e:
        return 1, str(e)


def _windows_python_identity() -> dict:
    """Distinguish a real Python install from the Windows Store
    app-execution-alias stub, which silently no-ops on real work."""
    path = shutil.which("python")
    if not path:
        return {"found": False, "path": None, "is_store_stub": None}
    is_stub = "windowsapps" in path.lower()
    return {"found": True, "path": path, "is_store_stub": is_stub}


def _check_windows_repo(path: str, spec: dict) -> dict:
    if not os.path.isdir(path):
        return {"ok": False, "reason": "not a directory"}
    missing = [f for f in spec["expected_files"] if not os.path.isfile(os.path.join(path, f))]
    if missing:
        return {"ok": False, "reason": f"missing expected files: {missing}"}
    remote = ""
    try:
        r = subprocess.run(["git", "-C", path, "remote", "get-url", "origin"],
                           capture_output=True, timeout=5, text=True)
        remote = r.stdout.strip()
    except (subprocess.TimeoutExpired, OSError, FileNotFoundError):
        pass
    if remote and spec["github_remote_substr"].lower() not in remote.lower():
        return {"ok": False, "reason": f"git remote does not match ({remote})"}
    return {"ok": True, "remote": remote}


def _check_wsl_repo(wsl_path: str, spec: dict, wsl_available: bool) -> dict:
    if not wsl_available:
        return {"ok": False, "reason": "WSL not available"}
    ls_cmd = f"ls {wsl_path} 2>/dev/null"
    rc, out = _wsl_run(ls_cmd)
    present = set(out.split())
    missing = [f for f in spec["expected_files"] if f not in present]
    if missing:
        return {"ok": False, "reason": f"missing expected files: {missing}"}
    rc, remote = _wsl_run(f"cd {wsl_path} && git remote get-url origin 2>/dev/null")
    remote = remote.strip()
    if remote and spec["github_remote_substr"].lower() not in remote.lower():
        return {"ok": False, "reason": f"git remote does not match ({remote})"}
    return {"ok": True, "remote": remote}


def resolve_repo(name: str, spec: dict, wsl_available: bool) -> dict:
    rejected = []

    env_override = os.environ.get(spec["env_var"])
    if env_override:
        check = _check_windows_repo(env_override, spec)
        if check["ok"]:
            return {"found": True, "path": env_override, "location": "windows",
                   "source": "env_var", "rejected_candidates": rejected}
        rejected.append({"path": env_override, "location": "windows (env override)", **check})

    for cand in spec["windows_candidates"]:
        check = _check_windows_repo(cand, spec)
        if check["ok"]:
            return {"found": True, "path": cand, "location": "windows",
                   "source": "windows_candidate", "rejected_candidates": rejected}
        rejected.append({"path": cand, "location": "windows", **check})

    for cand in spec["wsl_candidates"]:
        check = _check_wsl_repo(cand, spec, wsl_available)
        if check["ok"]:
            return {"found": True, "path": cand, "location": "wsl",
                   "source": "wsl_candidate", "rejected_candidates": rejected}
        rejected.append({"path": cand, "location": "wsl", **check})

    return {"found": False, "path": None, "location": None, "rejected_candidates": rejected}


def describe() -> dict:
    host = _detect_host()
    wsl_ok, wsl_distros = _wsl_available()
    py = _windows_python_identity() if host == "windows" else {"found": _has("python3"), "path": shutil.which("python3"), "is_store_stub": False}
    pwsh = _has("pwsh") or _has("powershell")

    repos = {name: resolve_repo(name, spec, wsl_ok) for name, spec in REPO_SPECS.items()}

    return {
        "host": host,
        "arch": platform.machine(),
        "wsl_available": wsl_ok,
        "wsl_distros": wsl_distros,
        "native_python": py,
        "pwsh_available": pwsh,
        "repos": repos,
    }


if __name__ == "__main__":
    json.dump(describe(), sys.stdout, indent=2)
    sys.stdout.write("\n")
