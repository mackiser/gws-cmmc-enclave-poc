#!/usr/bin/env python3
"""fakegam: stand-in for GAM7 so the PoC runs without a Workspace tenant.

Implements only the GAM commands the roles call, with GAM7's real argument
syntax and output format (mirrors gam7 7.52.5 doPrintShowChromePolicies /
doUpdateChromePolicy: one JSON object per policy, enums without their
_ENUM_ prefix, lists comma-joined). Tenant state is a JSON file; editing it
by hand simulates an admin changing a setting in the console.

  fakegam.py show chromepolicies ou <OU> [filter <s1,s2>] formatjson
  fakegam.py update chromepolicy (<Schema> json <JSON>)+ ou <OU>
  fakegam.py selftest
"""
import fnmatch
import json
import os
import sys
from pathlib import Path

STATE = Path(os.environ.get("FAKEGAM_STATE",
                            Path(__file__).resolve().parent.parent / "mock_tenant" / "state.json"))


def load():
    try:
        return json.loads(STATE.read_text())
    except FileNotFoundError:
        return {"chromepolicies": {}}  # brand-new tenant: nothing configured


def save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def lineage(ou):
    """'/A/B' -> ['/', '/A', '/A/B']: parents first, so the nearest OU wins."""
    parts = [p for p in ou.split("/") if p]
    return ["/"] + ["/" + "/".join(parts[:i]) for i in range(1, len(parts) + 1)]


def show_chromepolicies(args):
    opts, rest = {}, list(args)
    while rest:
        key = rest.pop(0)
        opts[key] = True if key == "formatjson" else rest.pop(0)
    if "formatjson" not in opts:
        sys.exit("fakegam: only 'formatjson' output is implemented")
    ou = opts.get("ou") or opts.get("orgunit")
    if not ou:
        sys.exit("fakegam: show chromepolicies needs 'ou <OU>'")
    filters = str(opts.get("filter", "chrome.users.*")).replace(",", " ").split()
    resolved = {}
    for src in lineage(ou):
        # ponytail: whole-schema inheritance, the nearest OU's value wins outright
        for schema, fields in load()["chromepolicies"].get(src, {}).items():
            resolved[schema] = (src, fields)
    for schema in sorted(resolved):
        if not any(fnmatch.fnmatchcase(schema, f) for f in filters):
            continue
        src, fields = resolved[schema]
        print(json.dumps({"additionalTargetKeys": [], "direct": src == ou,
                          "fields": [{"name": k, "value": v} for k, v in fields.items()],
                          "name": schema, "orgUnitPath": ou, "parentOrgUnitPath": src},
                         ensure_ascii=False, sort_keys=True))


def update_chromepolicy(args):
    ou, changes, rest = None, {}, list(args)
    while rest:
        word = rest.pop(0)
        if word in ("ou", "org", "orgunit"):
            ou = rest.pop(0)
        elif rest[:1] == ["json"]:
            rest.pop(0)
            changes[word] = {f["name"]: f["value"] for f in json.loads(rest.pop(0))["fields"]}
        else:
            sys.exit(f"fakegam: unsupported update syntax at {word!r} (only '<Schema> json <JSON>')")
    if not ou:
        sys.exit("fakegam: update chromepolicy needs 'ou <OU>'")
    state = load()
    for schema, fields in changes.items():
        state["chromepolicies"].setdefault(ou, {}).setdefault(schema, {}).update(fields)
        print(f"Chrome Policy: {schema}, Organizational Unit: {ou}, Updated")
    save(state)


COMMANDS = {("show", "chromepolicies"): show_chromepolicies,
            ("update", "chromepolicy"): update_chromepolicy}


def main(argv):
    if argv[:1] == ["selftest"]:
        return selftest()
    command = COMMANDS.get(tuple(argv[:2]))
    if not command:
        sys.exit(f"fakegam: not implemented: gam {' '.join(argv)}")
    return command(argv[2:])


def selftest():
    import contextlib
    import io
    import tempfile
    global STATE

    def gam(*argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(list(argv))
        return [json.loads(line) for line in out.getvalue().splitlines() if line.startswith("{")]

    with tempfile.TemporaryDirectory() as tmp:
        STATE = Path(tmp) / "state.json"
        assert gam("show", "chromepolicies", "ou", "/CUI", "formatjson") == []
        gam("update", "chromepolicy", "chrome.users.X", "json",
            '{"fields": [{"name": "a", "value": "x.com,y.com"}]}', "ou", "/")
        [p] = gam("show", "chromepolicies", "ou", "/CUI", "filter", "chrome.users.X", "formatjson")
        assert p["fields"] == [{"name": "a", "value": "x.com,y.com"}], p
        assert p["direct"] is False and p["parentOrgUnitPath"] == "/", p
        gam("update", "chromepolicy", "chrome.users.X", "json",
            '{"fields": [{"name": "a", "value": "z.com"}]}', "ou", "/CUI")
        [p] = gam("show", "chromepolicies", "ou", "/CUI", "formatjson")
        assert p["direct"] is True and p["fields"][0]["value"] == "z.com", p
        assert gam("show", "chromepolicies", "ou", "/CUI", "filter", "chrome.users.Y", "formatjson") == []
    print("fakegam selftest ok")


if __name__ == "__main__":
    main(sys.argv[1:])
