#!/usr/bin/env python3
"""Check one `state.apply test=True --out=json` result.

Usage: test-mode-check.py MODULE RESULT_JSON ALLOWLIST
Exits 1 when the module failed to render or a state returned result False and
"<MODULE> <state_id>" is not in ALLOWLIST.
"""
import json
import sys

module, result_path, allowlist_path = sys.argv[1:4]

allowed = set()
with open(allowlist_path) as f:
    for line in f:
        line = line.split("#", 1)[0].strip()
        if line:
            allowed.add(tuple(line.split()[:2]))

try:
    with open(result_path) as f:
        ret = json.load(f).get("local")
except (OSError, ValueError) as exc:
    print(f"FAILED {module}: no JSON result ({exc})")
    sys.exit(1)

if not isinstance(ret, dict):
    print(f"FAILED {module}: render error")
    for line in ret if isinstance(ret, list) else [ret]:
        print(f"  {line}")
    sys.exit(1)

bad = 0
for key, state in sorted(ret.items(), key=lambda kv: kv[1].get("__run_num__", 0)):
    if state.get("result") is not False:
        continue
    sid = state.get("__id__", key.split("_|-")[1] if "_|-" in key else key)
    tag = "allowed" if (module, sid) in allowed else "FAILED"
    bad += tag == "FAILED"
    comment = " ".join(str(state.get("comment", "")).split())[:300]
    print(f"{tag:<8}{module} {sid}: {comment}")
sys.exit(1 if bad else 0)
