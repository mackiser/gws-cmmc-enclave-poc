#!/usr/bin/env python3
"""fakegam: stand-in for GAM7 so the PoC runs without a Workspace tenant.

Implements only the GAM commands the roles call, with GAM7's real argument
syntax and output format, mirroring gam7 7.52.5:
- Chrome (doPrintShowChromePolicies / doUpdateChromePolicy): one JSON object per
  policy, enums without their _ENUM_ prefix, lists comma-joined.
- Cloud Identity policies (doPrintShowCIPolicies / doCreateUpdateCIPolicy): the full
  Policy resource per line, policyQuery.orgUnitPath added, sorted by setting type.
Tenant state is a JSON file; editing it by hand simulates a console change.

  fakegam.py show chromepolicies ou <OU> [filter <s1,s2>] formatjson
  fakegam.py update chromepolicy (<Schema> json <JSON>)+ ou <OU>
  fakegam.py show policies [filter "setting.type.matches('<type>')"] formatjson
  fakegam.py create policy json <JSON> ou <OU>
  fakegam.py update policy json <JSON with name> ou <OU>
  fakegam.py selftest
"""
import fnmatch
import hashlib
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

STATE = Path(os.environ.get("FAKEGAM_STATE",
                            Path(__file__).resolve().parent.parent / "mock_tenant" / "state.json"))


def load():
    try:
        state = json.loads(STATE.read_text())
    except FileNotFoundError:
        state = {}  # brand-new tenant: nothing configured
    state.setdefault("chromepolicies", {})
    state.setdefault("policies", [])
    return state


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


def show_policies(args):
    opts, rest = {}, list(args)
    while rest:
        key = rest.pop(0)
        opts[key] = True if key == "formatjson" else rest.pop(0)
    if "formatjson" not in opts:
        sys.exit("fakegam: only 'formatjson' output is implemented")
    match = re.fullmatch(r"setting\.type\.matches\('([^']+)'\)", opts.get("filter", "setting.type.matches('.*')"))
    if not match:
        sys.exit("fakegam: only filter \"setting.type.matches('<type>')\" is implemented")
    for policy in sorted(load()["policies"], key=lambda p: p["setting"]["type"]):
        if re.search(match.group(1), policy["setting"]["type"]):
            print(json.dumps(policy, ensure_ascii=False, sort_keys=True))


def _policy_args(args):
    """'json <JSON> ou <OU>' -> (policy dict, OU path); the OU sets policyQuery like GAM does."""
    policy, ou, rest = None, None, list(args)
    while rest:
        word = rest.pop(0)
        if word == "json":
            policy = json.loads(rest.pop(0))
        elif word in ("ou", "org", "orgunit"):
            ou = rest.pop(0)
        else:
            sys.exit(f"fakegam: unsupported policy argument {word!r}")
    if policy is None or ou is None:
        sys.exit("fakegam: needs 'json <JSON>' and 'ou <OU>'")
    for key in ("customer", "type"):  # GAM's getJSON drops these
        policy.pop(key, None)
    ou_id = "orgUnits/" + hashlib.sha1(ou.encode()).hexdigest()[:8]
    policy["policyQuery"] = {"orgUnit": ou_id, "orgUnitPath": ou}
    policy["customer"] = "customers/C01mock23"
    return policy


def create_policy(args):
    policy = _policy_args(args)
    policy.pop("name", None)
    policy["name"] = f"policies/{uuid.uuid4().hex[:20]}"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    policy["setting"]["value"].update(createTime=now, updateTime=now)  # read-only server fields
    state = load()
    state["policies"].append(policy)
    save(state)
    print(f"Policy: {policy['name']}, Created")


def update_policy(args):
    policy = _policy_args(args)
    name = policy.get("name") or sys.exit("fakegam: Policy name not found in JSON")
    state = load()
    matches = [p for p in state["policies"] if p["name"] == name]
    if not matches:
        sys.exit(f"fakegam: Policy: {name}, Update Failed: not found")
    old = matches[0]
    value = policy["setting"]["value"]
    for key in ("createTime", "deleteTime", "updateTime"):  # GAM strips these before patching
        value.pop(key, None)
    value.update(createTime=old["setting"]["value"].get("createTime"),
                 updateTime=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    old.update(setting=policy["setting"], policyQuery=policy["policyQuery"])
    save(state)
    print(f"Policy: {name}, Updated")


COMMANDS = {("show", "chromepolicies"): show_chromepolicies,
            ("update", "chromepolicy"): update_chromepolicy,
            ("show", "policies"): show_policies,
            ("create", "policy"): create_policy,
            ("update", "policy"): update_policy}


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

        dlp = "setting.type.matches('rule.dlp')"
        assert gam("show", "policies", "filter", dlp, "formatjson") == []
        rule = {"setting": {"type": "settings/rule.dlp", "value": {"displayName": "r", "state": "ACTIVE"}}}
        gam("create", "policy", "json", json.dumps(rule), "ou", "/CUI")
        gam("create", "policy", "json", json.dumps({"setting": {"type": "settings/detector.word_list",
                                                               "value": {}}}), "ou", "/CUI")
        [p] = gam("show", "policies", "filter", dlp, "formatjson")
        assert p["name"].startswith("policies/") and p["policyQuery"]["orgUnitPath"] == "/CUI", p
        assert p["setting"]["value"]["displayName"] == "r" and "createTime" in p["setting"]["value"], p
        p["setting"]["value"]["state"] = "INACTIVE"
        gam("update", "policy", "json", json.dumps(p), "ou", "/CUI")
        [q] = gam("show", "policies", "filter", dlp, "formatjson")
        assert q["name"] == p["name"] and q["setting"]["value"]["state"] == "INACTIVE", q
        assert len(gam("show", "policies", "formatjson")) == 2
    print("fakegam selftest ok")


if __name__ == "__main__":
    main(sys.argv[1:])
