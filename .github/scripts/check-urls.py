#!/usr/bin/env python3
"""Check that pinned downloads exist, from state.show_sls JSON renders.

Usage: check-urls.py RENDER_DIR [ALLOWLIST]

- Every http(s) `source`, `source_hash` and `sources` URL must answer `curl -fsIL`
  (falls back to a ranged GET for servers that reject HEAD).
- Every `pkg.installed` version pin in a module that has an apt `pkgrepo.managed`
  must exist in that repository's amd64 Packages index.
Prints one line per check and exits 1 on any miss.

ALLOWLIST (default: url-allowlist.txt next to this script) lists known broken pins as
"<module> <url>" or "<module> apt:<package>=<version>". A listed miss is reported in a
separate "known broken" section instead of failing; the entry stops matching once the
pin changes. A listed pin that now resolves prints a warning asking to remove the entry.
When GITHUB_STEP_SUMMARY is set, the sections are also written to the job summary.
"""
import fnmatch
import glob
import gzip
import json
import os
import subprocess
import sys
import urllib.request

ARCH = "amd64"


def curl_ok(url):
    for args in (["-fsIL"], ["-fsL", "-r", "0-0", "-o", os.devnull]):
        cmd = ["curl", *args, "--retry", "3", "--retry-all-errors", "--max-time", "60", url]
        if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            return True
    return False


def urls_in(value):
    if isinstance(value, str):
        if value.startswith(("http://", "https://")):
            yield value
    elif isinstance(value, list):
        for item in value:
            yield from urls_in(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from urls_in(item)


def states(render):
    """Yield (state_id, module, function, kwargs) from one show_sls render."""
    for sid, body in render.items():
        if not isinstance(body, dict):
            continue
        for mod, args in body.items():
            if mod.startswith("__") or not isinstance(args, list):
                continue
            fun = next((a for a in args if isinstance(a, str)), "")
            kwargs = {}
            for a in args:
                if isinstance(a, dict):
                    kwargs.update(a)
            yield sid, mod, fun, kwargs


def apt_indexes(line):
    """Return Packages index URLs for a one-line `deb [opts] URI SUITE [COMP...]`."""
    urls = []
    for entry in line.splitlines():
        words = entry.split()
        if not words or words[0] != "deb":
            continue
        words = words[1:]
        if words and words[0].startswith("["):
            while not words[0].endswith("]"):
                words.pop(0)
            words.pop(0)
        uri, suite, comps = words[0].rstrip("/"), words[1], words[2:]
        uri = uri.replace("$(ARCH)", ARCH)
        if suite.endswith("/"):
            urls.append(f"{uri}/{suite.strip('/')}/Packages".replace("//Packages", "/Packages"))
        for comp in comps:
            urls.append(f"{uri}/dists/{suite}/{comp}/binary-{ARCH}/Packages")
    return urls


_index_cache = {}


def packages(index):
    """Return {package: [versions]} for a Packages index URL ('' when unreachable)."""
    if index in _index_cache:
        return _index_cache[index]
    result = None
    for suffix, opener in ((".gz", gzip.decompress), ("", lambda b: b)):
        try:
            with urllib.request.urlopen(index + suffix, timeout=120) as resp:
                text = opener(resp.read()).decode("utf-8", "replace")
        except Exception:
            continue
        result = {}
        name = None
        for line in text.splitlines():
            if line.startswith("Package:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("Version:") and name:
                result.setdefault(name, []).append(line.split(":", 1)[1].strip())
        break
    _index_cache[index] = result
    return result


def version_ok(pin, available):
    if "*" in pin:
        return any(fnmatch.fnmatch(v, pin) for v in available)
    return pin in available


def pkg_pins(sid, kwargs):
    if "version" in kwargs and kwargs["version"] not in (None, "latest"):
        yield kwargs.get("name", sid), str(kwargs["version"])
    for item in kwargs.get("pkgs") or []:
        if isinstance(item, dict):
            for name, ver in item.items():
                if ver not in (None, "latest"):
                    yield name, str(ver)


def load_allowlist(path):
    allowed = {}
    if not os.path.exists(path):
        return allowed
    with open(path) as f:
        for line in f:
            entry, _, reason = line.partition("#")
            words = entry.split()
            if len(words) >= 2:
                allowed[(words[0], words[1])] = reason.strip()
    return allowed


def main():
    render_dir = sys.argv[1]
    default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "url-allowlist.txt")
    allowed = load_allowlist(sys.argv[2] if len(sys.argv) > 2 else default)
    misses, known, stale = [], [], []
    checked = set()

    def record(ok, module, key, line):
        if (module, key) in allowed:
            if ok:
                stale.append(f"{module} {key}")
                print(f"::warning::{module} {key} resolves now; remove it from url-allowlist.txt")
            else:
                known.append(f"{line} ({allowed[(module, key)]})")
            return
        if not ok:
            misses.append(line)
        print(f"{'ok  ' if ok else 'MISS'}   {line}")
    for path in sorted(glob.glob(os.path.join(render_dir, "*.json"))):
        module = os.path.basename(path)[: -len(".json")]
        with open(path) as f:
            render = json.load(f).get("local", {})
        if not isinstance(render, dict):
            misses.append(f"{module}: render error")
            print(f"MISS   {module}: render error")
            continue
        found = list(states(render))
        for sid, mod, fun, kwargs in found:
            for key in ("source", "source_hash", "sources"):
                for url in urls_in(kwargs.get(key)):
                    if url in checked:
                        continue
                    checked.add(url)
                    record(curl_ok(url), module, url, f"{module} {sid} {key} {url}")
        indexes = []
        for sid, mod, fun, kwargs in found:
            if mod == "pkgrepo" and fun == "managed" and kwargs.get("name", "").startswith("deb"):
                indexes += apt_indexes(kwargs["name"])
        if not indexes:
            continue
        for sid, mod, fun, kwargs in found:
            if mod != "pkg" or fun != "installed" or "sources" in kwargs:
                continue
            for name, pin in pkg_pins(sid, kwargs):
                available = []
                reachable = False
                for index in indexes:
                    pkgs = packages(index)
                    if pkgs is not None:
                        reachable = True
                        available += pkgs.get(name, [])
                ok = reachable and version_ok(pin, available)
                detail = "" if ok else f" (available: {', '.join(available[-5:]) or 'none'})"
                record(ok, module, f"apt:{name}={pin}", f"{module} {sid} apt {name}={pin}{detail}")

    sections = [
        ("New misses (failing)", misses),
        ("Known broken (url-allowlist.txt, see existing bugs)", known),
        ("Allowlisted but resolving now: remove from url-allowlist.txt", stale),
    ]
    report = []
    for title, items in sections:
        report.append(f"### {title}: {len(items)}")
        report += [f"- {item}" for item in items]
        report.append("")
    print("\n" + "\n".join(report))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("## Download URLs and apt pins\n\n" + "\n".join(report) + "\n")
    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(main())
