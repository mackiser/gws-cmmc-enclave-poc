# gws-cmmc-enclave-poc

**A Google Workspace CMMC Level 2 enclave as code.** It holds one version-controlled baseline, applied to each client tenant with Ansible and GAM7, plus per-client deviations that can't ship without an approved exception. A read-only audit catches drift and writes dated evidence for the assessor.

> **Status: proof of concept, running against a simulated tenant.** The automation is complete for the scope below and tested end to end. The Google API calls are written against GAM7's source and Google's published API schemas, but they haven't yet run against a live tenant. [What's verified vs simulated](#whats-verified-vs-simulated) lists exactly what still needs a real tenant.

## In plain terms: what actually happens

This is infrastructure as code for a Workspace tenant. There are four pieces:

- **Ansible is the engine.** It reads YAML files that describe how a tenant should be configured, then runs a fixed sequence of steps, called *roles*, to make the tenant match. Nothing is installed in the tenant. Ansible runs in a container on an engineer's machine or a CI runner.
- **GAM7 does the API calls.** It's the command-line tool most Workspace admins already use. Ansible calls it to read and write settings through Google's APIs. GAM has no command for creating classification labels, so a small Python script in `scripts/` calls that API directly.
- **The baseline** ([`baseline.yml`](inventory/group_vars/all/baseline.yml)) is the standard build: the Chrome policies, the CUI label, the DLP rule and the settings that have to be set by hand. Each setting cites the page of Google's CMMC guide it comes from.
- **The client files** ([`host_vars/<client>/`](inventory/host_vars/testtenant/)) hold only what's unique to one client: domain, customer ID, the enclave OU, and any approved deviations from the baseline.

What `just apply` does, in order:

1. **Preflight.** Before anything touches the tenant, every client override is checked against `exceptions.yml`. The run stops if an override has no exception, the exception has expired, a setting name is misspelled, or a control ID is malformed.
2. **Read.** Each role asks Google for the current value of the settings it owns, for example `gam show chromepolicies ou "/CUI Enclave"`.
3. **Compare.** Ansible compares the live values with the baseline plus the approved overrides.
4. **Write only the difference.** If a setting differs, GAM writes that one setting and Ansible reports it as `changed`. If nothing differs, nothing is written. This is *idempotency*: a second run straight after the first changes nothing, so it's safe to run on a schedule.
5. **Order matters.** Chrome policies come first. Then the CUI label is created and published. The DLP rule comes last, because it applies the label by ID and can't point at a label that doesn't exist yet.
6. **Checklist.** Google's APIs can't write some settings, such as 2SV, session length, Context-Aware Access and the Gmail CUI footer. These are rendered into a Markdown checklist with the value, console path, control and source for each one.

The same roles run in two read-only modes:

- **`just check`** uses Ansible's `--check` mode. It runs steps 1–3 and shows what *would* change, without writing anything.
- **`just audit`** runs the same check and writes a dated drift report to `evidence/`. It exits non-zero if anything drifted, so a scheduled run is continuous monitoring and the reports are CM.L2-3.4.x evidence. It also runs CISA ScubaGoggles for an independent second opinion.

**In one sentence:** every client's CUI enclave is built from the same version-controlled standard. Deviations need an approved, expiring exception on record. Drift is caught and corrected automatically, and the evidence for the assessor comes out as a by-product.

## The problem

An MSP building CMMC enclaves on Google Workspace configures each client tenant by hand in the Admin console. That means:

- **No baseline of record.** Each enclave is as good as the engineer and the day it was built. Two clients that "have the same setup" usually don't.
- **Silent drift.** A well-meaning admin changes a setting six months later and nobody knows until the assessment.
- **Deviations live in email.** Client-specific exceptions to the standard build aren't tied to a control, an approver or an expiry date, so they're hard to put in an SSP or POA&M.
- **Evidence is screenshots.** Proving configuration management (CM.L2-3.4.1, 3.4.2, 3.4.3) means recreating proof by hand for every assessment.

## What this does

| | What | How | CMMC |
|---|---|---|---|
| 1 | **Chrome lockdown:** deny-all URL blocklist with a Gmail/Drive/sign-in allowlist, ephemeral profiles, downloads blocked, printing off | Chrome Policy API via GAM7 | AC.L1-3.1.20, SC.L2-3.13.6, AC.L2-3.1.3 |
| 2 | **CUI classification label**, created and published | Drive Labels API (small Python helper; GAM7 can't do this) | AC.L2-3.1.3 |
| 3 | **DLP rule:** Drive files with CUI markings get the label, and download/print/copy is disabled | Cloud Identity Policy API (`rule.dlp`) via GAM7 | AC.L2-3.1.3 |
| 4 | **Exception enforcement:** no override of the baseline runs unless it has an approved, unexpired exception with a control ID | `preflight` role, runs before anything touches the tenant | CM.L2-3.4.1, 3.4.2 |
| 5 | **Manual-settings checklist** for the 11 settings Google's APIs can't write (2SV, session length, Context-Aware Access, Drive sharing, ...) with console paths and control IDs | Rendered from the same baseline variables | per setting |
| 6 | **Read-only drift audit:** a dated report, non-zero exit on drift, ScubaGoggles alongside | `audit` playbook, the same roles forced into check mode | CM.L2-3.4.1, 3.4.2, 3.4.3 |

Every baseline setting cites its public source: Google's *Workspace CMMC Level 2 Implementation Guide* (Feb 2025, by page and practice) or, where the guide is silent, a labelled `[PoC scope]` design choice.

## 10-minute demo

Run everything from the repo directory with Docker. Every command below is `docker compose run --rm ansible <command>`, shortened here to just the command. To start from an empty tenant, run `rm -rf mock_tenant` first.

| Time | Show | Command / file |
|---|---|---|
| 0:00 | **The baseline is the product.** One file, every setting sourced, nothing client-specific. | [`inventory/group_vars/all/baseline.yml`](inventory/group_vars/all/baseline.yml) |
| 1:00 | **A client is just variables:** identity, enclave OU, overrides, exceptions. | [`inventory/host_vars/testtenant/`](inventory/host_vars/testtenant/) |
| 1:30 | **Dry run on a new tenant:** every Chrome policy, the label and the DLP rule show as "would change". Nothing is written. | `just check` |
| 2:30 | **Apply, then apply again:** the second run reports `changed=0`. Idempotent: safe to run on a schedule. | `just apply` ×2 |
| 3:30 | **A deviation without paperwork is blocked.** Add the override below without its exception and the play stops before touching the tenant. Add the exception and it runs. | edit `overrides.yml`, then `exceptions.yml`, then `just check` |
| 5:30 | **What the API can't do becomes a checklist,** not tribal knowledge, and the approved deviation appears in it as an SSP/POA&M-ready row. | `just checklist` → `evidence/testtenant-gui-checklist.md` |
| 7:00 | **Drift:** an admin re-enables downloads "in the console". The audit fails and writes a dated report, check mode previews the fix, apply corrects it, and a re-audit is clean. | `just demo-drift` |
| 9:00 | **Where this goes:** one collection, one repo per client, baseline updates rolled out by merge request. | [Production roadmap](#production-roadmap) |

The deviation used at 3:30:

```yaml
# overrides.yml
baseline_overrides:
  chrome_policies:
    chrome.users.DownloadRestrictions:
      safeBrowsingDownloadRestrictions: BLOCK_DANGEROUS_DOWNLOAD

# exceptions.yml
baseline_exceptions:
  - setting: chrome_policies/chrome.users.DownloadRestrictions
    control: AC.L2-3.1.3
    reason: Engineering downloads signed installers from a vendor portal
    approved_by: jane.doe@example.com
    expires: 2027-03-31
```

Without the exception, preflight stops with `override chrome_policies/chrome.users.DownloadRestrictions: no matching entry in exceptions.yml`. Expired exceptions, typos in override keys, and malformed control IDs or dates fail the same way. Revert both files after the demo.

## Evidence it produces

All output goes to `evidence/`, which is gitignored, apart from the samples below. These were generated on the simulated tenant:

- [`audit-drift.md`](evidence/samples/audit-drift.md): an audit after two console changes, with Chrome downloads re-enabled and the DLP restriction loosened to viewers only. Each drifted setting has its live and baseline values.
- [`audit-clean.md`](evidence/samples/audit-clean.md): the same tenant after `just apply`.
- [`gui-checklist.md`](evidence/samples/gui-checklist.md): the manual-settings checklist, with console path, control and source for each item.

**Before/after ScubaGoggles results are pending a real tenant.** The audit already runs CISA ScubaGoggles when `scubagoggles_enabled` is true and stores its JSON and HTML report under `evidence/scubagoggles/`. On the simulated tenant the report states that it didn't run, rather than faking a result.

## How it works

```mermaid
flowchart LR
  B[baseline.yml<br/>every setting, sourced] --> M{{"cmmc = baseline + overrides"}}
  O[overrides.yml] --> M
  E[exceptions.yml] --> P[preflight<br/>override ⇔ approved exception]
  O --> P
  P --> R[roles: chrome_policy → labels → dlp → gui_checklist]
  M --> R
  R -->|read → compare → write only what differs| T[(Workspace tenant)]
  A[audit.yml<br/>same roles, --check] -->|read only| T
  A --> V[evidence/ dated report]
```

The step-by-step version is in [In plain terms](#in-plain-terms-what-actually-happens).

- **Simulated tenant:** [`scripts/fakegam.py`](scripts/fakegam.py) stands in for GAM7. It uses GAM's real command syntax and JSON output, copied from the GAM7 7.52.5 source, and keeps tenant state in a JSON file. Switching to a real tenant means removing three settings from [`inventory/hosts.yml`](inventory/hosts.yml) and supplying credentials. No role changes.

## What's verified vs simulated

| Verified | Not yet verified (needs a real tenant) |
|---|---|
| Role logic, idempotency, check mode, preflight, checklist, audit and drift demo: tested end to end on the simulated tenant | Any call against a live Google API (auth, permissions, responses) |
| GAM7 command syntax and output format (from the GAM7 7.52.5 source) | Chrome schema names marked *(verify)* in the baseline, including ephemeral profiles and downloads. Printing is a best guess. |
| Drive Labels API calls match the `drivelabels.v2` API schema | DLP rule JSON details: how the download/print/copy scope nests, the Drive label-action shape, `contains_word()` |
| DLP trigger, condition syntax and action names (Google's Policy API docs) | ScubaGoggles flags and output; the URL allowlist on a managed browser |

Each unverified item is marked *(verify)* where it's used. The first real-tenant session resolves them all with `gam show chromeschemas`, plus one DLP rule built in the console and exported with `gam info policies <name> formatjson`.

## Security notes

- **Credential blast radius.** Production uses a service account with domain-wide delegation, acting as a super admin. It needs the Policy API, Chrome policy and Drive label admin scopes. **Whoever holds that key can rewrite or switch off every protection in that client's CUI enclave.** At an MSP, multiply that by every client. In production:
  - give each client its own credential, kept in a secrets manager and used only by CI, never on engineer laptops
  - protect it with multi-party approval
  - send its use to the audit log and alert on it
- **Whether a delegated admin service account can replace domain-wide delegation** for the Policy API is still an open question.
- **Chrome policy only binds managed Chrome** (Chrome Browser Cloud Management or ChromeOS). The baseline depends on Context-Aware Access requiring managed devices, which is on the manual checklist because it's partly GUI-only.
- **No secrets in git.** Credentials come from environment variables at runtime, and `.gitignore` blocks GAM tokens, key files and vault passwords.

## Production roadmap

This PoC is one repo and one tenant. The production shape has three parts:

1. **A versioned Ansible collection:** these roles plus the baseline as defaults.
2. **A Copier template** that generates a **thin repo per client**, holding only `client.yml`, overrides, exceptions and a pinned collection version.
3. **Renovate** opens a merge request in every client repo when the baseline changes. **Shared CI templates** run lint, check, apply on merge, and a scheduled audit with ScubaGoggles, and archive dated evidence per client.

The result is a configuration baseline under change control (CM.L2-3.4.1/3.4.2/3.4.3) across every enclave the MSP runs, with continuous drift detection and deviations already written up for the SSP.

## Quick start

Everything runs in a container (Ansible can't be a control node on native Windows). Only Docker is needed on the host. To edit on one machine and run on a Docker host, use `scripts/sync-vm.sh [ssh-host] [dir]`. It mirrors the working tree, committed or not, and then you run the commands below in that directory.

```sh
docker compose build
docker compose run --rm ansible just lint
docker compose run --rm ansible just test        # helper-script self-checks
docker compose run --rm ansible just check       # dry run against the tenant
docker compose run --rm ansible just apply
docker compose run --rm ansible just audit       # read-only drift report -> evidence/, fails on drift
docker compose run --rm ansible just checklist   # manual-settings checklist -> evidence/
docker compose run --rm ansible just demo-drift  # simulated console change: detect, fix, re-audit
```

### Going live on a real tenant

1. A Workspace tenant on an edition with DLP, classification labels and Chrome management, plus a GCP project with the Admin SDK, Chrome Policy, Cloud Identity and Drive Labels APIs enabled.
2. A service account with domain-wide delegation. Authorize GAM7 for it, and mount the GAM config and key into the container (see the comment in `compose.yml`). Set `GOOGLE_APPLICATION_CREDENTIALS` and `GWS_ADMIN_SUBJECT`, and run `scubagoggles setup` once.
3. Put real values in `inventory/host_vars/<tenant>/client.yml`. Remove the `gam_cmd`, `drive_labels_cmd` and `scubagoggles_enabled` lines from `inventory/hosts.yml`.
4. Resolve the *(verify)* items listed above.
5. `just audit` (the "before" report), then `just apply`, then `just audit` (the "after" report).

## Sources

- Google, *Google Workspace CMMC Level 2 Implementation Guide*, Feb 2025, cited by page in `baseline.yml`
- Google Cloud Identity Policy API: supported settings, and create/patch/delete policies
- Chrome Policy API schemas; Drive Labels API v2
- GAM7 (GAM-team/GAM): wiki and source
- CISA ScubaGoggles and the SCuBA Google Workspace baselines
- 32 CFR Part 2002 (CUI program): label choices and marking strings
