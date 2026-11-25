#!/usr/bin/env python3
"""drive_labels: read, create and publish Drive classification labels (GAM7 can't).

Calls the Drive Labels API v2 as an admin (useAdminAccess). Request and response shapes
follow the drivelabels.v2 discovery document shipped with google-api-python-client.

  drive_labels.py [--state FILE] show --title T     -> label as JSON, or null
  drive_labels.py [--state FILE] create --spec JSON -> created label (UNPUBLISHED_DRAFT)
  drive_labels.py [--state FILE] publish --name labels/ID
  drive_labels.py selftest

Output is normalized to {name, title, description, state, fields: [{name, choices}]} so the
Ansible role compares like with like. --state FILE swaps the API for a JSON file (simulated
tenant); the file holds API-shaped label resources, so normalization runs the same code path.

Real API auth: service account with domain-wide delegation, acting as an admin with the
"Manage Classification Labels" privilege. Env: GOOGLE_APPLICATION_CREDENTIALS (key file
path), GWS_ADMIN_SUBJECT (admin email).
"""
import argparse
import json
import os
import sys
import uuid
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/drive.admin.labels"]


class ApiBackend:
    def __init__(self):
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        creds = service_account.Credentials.from_service_account_file(
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"], scopes=SCOPES,
        ).with_subject(os.environ["GWS_ADMIN_SUBJECT"])
        self.labels = build("drivelabels", "v2", credentials=creds, cache_discovery=False).labels()

    def list(self):
        found, token = [], None
        while True:
            page = self.labels.list(useAdminAccess=True, publishedOnly=False, view="LABEL_VIEW_FULL",
                                    pageSize=200, pageToken=token).execute()
            found += page.get("labels", [])
            token = page.get("nextPageToken")
            if not token:
                return found

    def create(self, body):
        return self.labels.create(body=body, useAdminAccess=True).execute()

    def publish(self, name):
        return self.labels.publish(name=name, body={"useAdminAccess": True}).execute()


class FileBackend:
    """Simulated tenant: keeps API-shaped label resources in a JSON file."""

    def __init__(self, path):
        self.path = Path(path)

    def _load(self):
        try:
            return json.loads(self.path.read_text())
        except FileNotFoundError:
            return []

    def _save(self, labels):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(labels, indent=2) + "\n")

    def list(self):
        return self._load()

    def create(self, body):
        label_id = uuid.uuid4().hex[:20]
        label = {**body, "id": label_id, "name": f"labels/{label_id}", "revisionId": "1",
                 "lifecycle": {"state": "UNPUBLISHED_DRAFT"}}
        for field in label.get("fields", []):
            field["id"] = uuid.uuid4().hex[:10]
            for choice in field.get("selectionOptions", {}).get("choices", []):
                choice["id"] = uuid.uuid4().hex[:10]
        self._save(self._load() + [label])
        return label

    def publish(self, name):
        labels = self._load()
        [label] = [x for x in labels if x["name"] == name]
        label["lifecycle"]["state"] = "PUBLISHED"
        self._save(labels)
        return label


def normalize(label):
    return {
        "name": label["name"],
        "title": label["properties"]["title"],
        "description": label["properties"].get("description", ""),
        "state": label["lifecycle"]["state"],
        "fields": [{"name": f["properties"]["displayName"],
                    "choices": [c["properties"]["displayName"]
                                for c in f.get("selectionOptions", {}).get("choices", [])]}
                   for f in label.get("fields", [])],
    }


def to_api(spec):
    """{title, description, fields: [{name, choices}]} -> labels.create request body."""
    return {
        "labelType": "ADMIN",
        "properties": {"title": spec["title"], "description": spec.get("description", "")},
        "fields": [{"properties": {"displayName": f["name"]},
                    "selectionOptions": {"listOptions": {},
                                         "choices": [{"properties": {"displayName": c}}
                                                     for c in f["choices"]]}}
                   for f in spec.get("fields", [])],
    }


def run(argv):
    parser = argparse.ArgumentParser(prog="drive_labels.py")
    parser.add_argument("--state", help="JSON file standing in for the API (simulated tenant)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show").add_argument("--title", required=True)
    sub.add_parser("create").add_argument("--spec", required=True)
    sub.add_parser("publish").add_argument("--name", required=True)
    args = parser.parse_args(argv)
    backend = FileBackend(args.state) if args.state else ApiBackend()

    if args.command == "show":
        # Skip DELETED: a deleted label can't come back, so a new one is the fix.
        matches = [x for x in backend.list() if x["properties"]["title"] == args.title
                   and x["lifecycle"]["state"] != "DELETED"]
        if len(matches) > 1:
            sys.exit(f"drive_labels: {len(matches)} labels titled {args.title!r}; resolve by hand")
        return normalize(matches[0]) if matches else None
    if args.command == "create":
        return normalize(backend.create(to_api(json.loads(args.spec))))
    return normalize(backend.publish(args.name))


def selftest():
    import tempfile
    spec = {"title": "CUI", "description": "d", "fields": [{"name": "Designation", "choices": ["A", "B"]}]}
    with tempfile.TemporaryDirectory() as tmp:
        state = ["--state", str(Path(tmp) / "labels.json")]
        assert run(state + ["show", "--title", "CUI"]) is None
        created = run(state + ["create", "--spec", json.dumps(spec)])
        assert created["state"] == "UNPUBLISHED_DRAFT", created
        assert {k: created[k] for k in spec} == spec, created  # round-trips through API shape
        run(state + ["publish", "--name", created["name"]])
        assert run(state + ["show", "--title", "CUI"]) == {**created, "state": "PUBLISHED"}
        assert run(state + ["show", "--title", "other"]) is None
    print("drive_labels selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        print(json.dumps(run(sys.argv[1:])))
