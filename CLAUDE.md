# CLAUDE.md: Google Workspace CMMC Enclave Automation (PoC)

## What this project is

A proof-of-concept Ansible repo that automates locking down a **Google Workspace enclave for CMMC Level 2** clients. Today an MSP configures each client tenant by hand in the Admin console. The PoC shows that most of that work can be driven from a version-controlled baseline with per-client variables, verified automatically, and checked for drift.

The PoC backs a consulting pitch to a former employer, an MSP that builds these enclaves. It should be demo-able in **about 10 minutes** and should look like the start of a real product, not a toy.

**Owner:** Mac. He is a security engineer (CCP, PenTest+, CySA+) and an **Ansible beginner**. He works daily with Ansible repos that use justfiles, linting and CI. When you introduce an Ansible pattern (roles, group_vars precedence, `changed_when`, check mode, vault), explain it briefly in one or two sentences. Don't over-explain security or CMMC concepts; he knows them better than most.

## Hard constraints

- **No client data from any employer, ever.** The baseline comes only from public sources: Google's *Workspace CMMC Level 2 Implementation Guide* (Feb 2025) and CISA's *SCuBA Google Workspace baselines*. Cite the source for each baseline setting in a comment.
- **No secrets in git.** Service account keys, tokens and GAM `oauth2*.txt` files stay out of the repo. Use `ansible-vault` or environment variables, and add `.gitignore` entries on day one.
- **Test tenant only.** Every run targets Mac's own Workspace test tenant.
- Treat any setting name or API capability marked *(verify)* below as unconfirmed. Check it against the live API or `gam info/show` before writing code that depends on it.

## PoC scope (build only this)

One repo, one tenant, six demo steps:

1. **Chrome lockdown** (Chrome Policy API): deny-all URL blocklist plus an allowlist for Gmail and Drive, ephemeral profiles, download restrictions, printing disabled.
2. **CUI classification label** (Drive Labels API): create it, then publish it.
3. **DLP rule** (Cloud Identity Policy API, `rule.dlp`): detect CUI content or markings, apply the CUI label, disable download/print/copy.
4. **GUI checklist generator**: render a Markdown checklist of the settings the API can't write, from the same variables as the baseline.
5. **Verification**: run CISA **ScubaGoggles** and save the JSON and HTML report to `evidence/`.
6. **Drift demo**: change a setting by hand in the console, rerun audit and check mode, and show the drift detected and corrected.

**Out of scope for the PoC** (describe as the roadmap in the README, don't build): collection packaging, Copier template, Renovate, multi-tenant CI, custom Python Ansible modules (unless GAM can't do something), external identity provider integration.

## Architecture decisions already made

- **Ansible orchestrates and GAM7 does the API calls** wherever GAM supports the operation. Ansible's job is variables, ordering, idempotency checks and reporting.
- **Simulated tenant (no real tenant yet, as of 2026-11-24):** roles call GAM through the `gam_cmd` variable. `testtenant` sets it to `scripts/fakegam.py` in `inventory/hosts.yml`.
  - fakegam implements only the GAM commands the roles use, with GAM7's real syntax and output, copied from the gam7 7.52.5 source. State lives in `mock_tenant/state.json`, which is gitignored.
  - Each new GAM command a role needs must be added to fakegam, with a selftest assert, so it mirrors real GAM.
  - `scripts/drive_labels.py` creates and publishes the CUI label, which GAM7 can't do. It's called through `drive_labels_cmd`. `testtenant` passes `--state mock_tenant/labels.json`, which stores API-shaped label resources, so the real code path that normalizes responses still runs.
  - Its API calls follow the drivelabels.v2 discovery document bundled with google-api-python-client. Real auth: `GOOGLE_APPLICATION_CREDENTIALS` and `GWS_ADMIN_SUBJECT`.
  - Going live means deleting the `gam_cmd` line and verifying the *(verify)* schema names.
- **Where things run:** edit on Windows (`D:\Projects\gws-cmmc-enclave`) and run on the Docker VM.
  - Run `sh scripts/sync-vm.sh` to mirror the working tree, committed or not, to `docker:/opt/docker/gws-cmmc-enclave-poc`. It keeps the VM's `mock_tenant/` and `evidence/`.
  - Then run `ssh docker 'cd /opt/docker/gws-cmmc-enclave-poc && docker compose run --rm -T ansible just <recipe>'`.
  - Local Docker Desktop also works. From Git Bash, set `MSYS_NO_PATHCONV=1` first, or OU paths like `/CUI Enclave` get rewritten into Windows paths.
  - `/opt/docker` is Mac's `docker-config` backup repo: a daily root timer commits any `compose.y*ml`, `Dockerfile` and `.env` under it.
- Where GAM7 doesn't support an operation (likely Policy API DLP create and Drive Labels admin create; *verify first*), use a **small Python script** in `scripts/` built on `google-api-python-client`, called from Ansible. Promote it to a custom module only if needed.
- **Idempotency pattern:** read current state, compare it with the desired state, then write only if different. Set `changed_when` from the comparison. Every role must support `--check`.
- **Variable layering:**
  - `inventory/group_vars/all/baseline.yml`: the full CMMC baseline, with every setting and a source comment
  - `inventory/host_vars/<tenant>/client.yml`: domain, customer ID, OUs, admin contacts
  - `inventory/host_vars/<tenant>/overrides.yml`: only the settings that differ from the baseline
  - `inventory/host_vars/<tenant>/exceptions.yml`: one entry per override with `setting`, `control` (e.g. AC.L2-3.1.3), `reason`, `approved_by`, `expires`
  - An exception's `setting` is the override path `<section>/<key>`, e.g. `chrome_policies/chrome.users.DownloadRestrictions` or `gui_settings/session_control`. It goes exactly two levels deep, because Chrome schema names contain dots.
- **`preflight` role runs first** (tag `always`) and fails the play if any override lacks an exception entry or any exception has expired. This is a key pitch point because it turns deviations into SSP/POA&M-ready records.
  - It also fails on override keys that aren't in the baseline (typos), malformed control IDs, and dates that aren't YYYY-MM-DD. Exceptions with no matching override only produce a warning.
  - Logic lives in `roles/preflight/templates/exceptions.json.j2`. Its `preflight_check` fact is reused by `gui_checklist`, which writes approved deviations into the checklist.
- **Audit** (`playbooks/audit.yml`, `just audit`): runs the same roles as site.yml in check mode, then the `audit` role.
  - The `audit` role writes `evidence/<tenant>-audit-<UTC>.md` from the roles' facts (`chrome_policy_result`, `labels_action`, `dlp_action`), and fails if anything drifted.
  - It runs ScubaGoggles when `scubagoggles_enabled`. That's off for `testtenant`, and the report says it wasn't run.
  - Gotcha: the play keyword `check_mode: true` skips writes but does **not** set `ansible_check_mode`; only the `--check` CLI flag does. The roles' guards read `ansible_check_mode`, so audit.yml asserts it's set, and `just audit` passes `--check`.
  - `just demo-drift` scripts the drift demo on the simulated tenant: start compliant, change a setting, audit fails, check, apply, audit is clean.
- **GUI-only settings** live in the baseline under `gui_settings`. `just checklist` renders them to `evidence/<tenant>-gui-checklist.md` with each setting's value, console path, control and source. The playbook tags (`chrome`, `labels`, `dlp`, `checklist`) select roles.
- **Auth:** start with a GCP project and service account. Evaluate a delegated admin service account (DASA) versus domain-wide delegation. The Policy API needs **super admin** privileges *(verify whether a DASA can hold them)*. Document the credential's blast radius in the README: in production it's an MSP credential with access to every client's CUI enclave.

## Proposed layout

```
gws-cmmc-enclave-poc/
├── CLAUDE.md
├── README.md                  # pitch-facing: problem, demo, roadmap
├── justfile                   # just lint | check | apply | audit | checklist | demo-drift
├── ansible.cfg
├── .gitignore
├── inventory/                 # group_vars/host_vars MUST sit next to hosts.yml (or the playbook) or Ansible ignores them
│   ├── hosts.yml              # testtenant: ansible_connection: local
│   ├── group_vars/all/baseline.yml
│   └── host_vars/testtenant/
│       ├── client.yml
│       ├── overrides.yml
│       ├── exceptions.yml
│       └── vault.yml          # ansible-vault encrypted (create when the first repo-held secret appears)
├── playbooks/
│   ├── site.yml               # preflight → chrome_policy → labels → dlp → gui_checklist
│   └── audit.yml              # read-only: compare live vs baseline, run ScubaGoggles
├── roles/
│   ├── preflight/
│   ├── chrome_policy/
│   ├── labels/
│   ├── dlp/
│   ├── gui_checklist/         # templates/checklist.md.j2
│   └── audit/
├── scripts/                   # python helpers for APIs GAM doesn't cover
└── evidence/                  # dated ScubaGoggles reports + drift reports (gitignored except samples)
```

## API capability map (what can and can't be automated)

| Requirement | Mechanism | Automatable |
|---|---|---|
| URL lockdown, ephemeral browsing, download and print blocks | Chrome Policy API (`chrome.users.*` schemas) | Yes |
| Drive download/print/copy disabled | DLP rule action (`rule.dlp` via Policy API) | Yes |
| CUI label create and publish | Drive Labels API (create → publish) | Yes |
| Auto-apply CUI label | DLP rule action | Yes |
| Default label on new files, enabling labels for Gmail | Label manager settings | Likely GUI *(verify)* |
| Email CUI banner/footer | Gmail compliance settings | No: Gmail settings are read-only in the Policy API |
| Drive sharing and Drive for desktop | Drive settings | Mostly no. Only `general_access_default`, `drive_sdk` and `external_file_warning` are writable |
| 2SV, password, session control, less secure apps | Security settings | No: read-only |

Before building each role, check Google's "Policy API supported settings" page (the *Mutate supported* column) for current status. The list changes over time.

## Known traps

- **Order matters:** create label → publish label → create DLP rules that reference it. Once a label is used by DLP, default classification or Vault rules, it's **locked** in the label manager. Changing it later means updating the rules first.
- **The allowlist must include Google's sign-in and static domains** (accounts.google.com, the gstatic and googleusercontent domains, etc.), not just mail and drive. Otherwise sign-in breaks. Build the list once, test it, and comment why each entry exists.
- **Chrome policy only affects managed Chrome** (browsers enrolled in Chrome Browser Cloud Management, or ChromeOS). Note in the README that production needs Context-Aware Access requiring managed devices. Assigning access levels to apps is partly GUI.
- **Find exact Chrome schema names** with `gam show chromeschemas filter <keyword>`; don't guess. `chrome.users.UrlBlocking` is confirmed. Confirm the names for ephemeral profiles, download restrictions and printing.
- **DLP changes can take hours to apply,** and DLP rescans existing files. Use audit-only rules while testing.
- **ScubaGoggles reports some settings as "can't be checked"** when no audit log event exists yet. Expect gaps on a brand-new tenant.

## Milestones

- **M0, setup:** test tenant (Enterprise tier for DLP, labels and Chrome management), GCP project, enabled APIs, service account, GAM7 installed and pointed at the tenant, ScubaGoggles installed. Run ScubaGoggles once to capture a **"before" report**. Scaffold the repo, justfile, ansible-lint and .gitignore.
- **M1:** `chrome_policy` role, idempotent with check mode
- **M2:** `labels` role (create + publish)
- **M3:** `dlp` role (likely needs `scripts/` Python helper)
- **M4:** `preflight` role (exceptions enforcement) + `gui_checklist` role
- **M5:** `audit` playbook + ScubaGoggles integration + drift demo
- **M6:** README written for the pitch audience: problem → 10-minute demo script → before/after ScubaGoggles results → production roadmap (collection, per-client repos via Copier, Renovate-driven baseline rollouts, shared CI templates, per-client credentials)

Work one milestone at a time. At the end of each, run `just lint` and `just check` before moving on.

## Production roadmap (README only, not PoC)

The end state is three pieces: a versioned **Ansible collection** (roles plus baseline defaults), a **Copier template** that generates per-client repos, and **thin per-client repos** that hold only variables, exceptions and a pinned collection version. Renovate opens MRs to roll out baseline updates, shared CI templates run lint, check, apply and ScubaGoggles per tenant, and dated evidence is archived for assessments. The value is consistent, provable configuration management (CMMC CM.L2-3.4.1/3.4.2/3.4.3) across every client enclave, plus continuous drift detection.

## Open questions to resolve early

1. Does GAM7 support Policy API DLP rule create/patch and Drive Labels admin create/publish, or do these need `scripts/`?
   **Answered from public docs (2026-11-24):**
   - Chrome policy: GAM7 covers it. `gam show chromepolicies ou <OU> [filter ...] formatjson` reads, `gam update chromepolicy <Schema> (<field> <value>|json <JSON>) ou <OU>` writes, and `gam show chromeschemas filter <kw> formatjson` lists schemas.
   - DLP: GAM7 ≥ 7.46.00 has `gam create policy json <JSON>` / `gam update policy json <JSON>` and `gam info policies <name> formatjson`. It is generic JSON with `type: settings/rule.dlp`. The wiki suggests building a template rule in the console and exporting it, and gives no rule.dlp JSON example.
     - GAM source (7.52.5): `show policies filter "setting.type.matches('rule.dlp')" formatjson` prints the full Policy resource, one per line. `create`/`update policy json <JSON> ou <OU>` sets `policyQuery` from `ou`, and `update` patches the policy named in the JSON.
     - Confirmed by Google's docs: the trigger `google.workspace.drive.file.v1.share`; `condition.contentCondition` as a CEL string with `all_content.contains()`; the action keys `driveAction.{blockAccess, warnUser, auditOnly, restrictCopyPrintDownload, applyLabels}`; `state` ACTIVE/INACTIVE.
     - *(verify)* on the first real tenant, by exporting a console-built rule:
       - how `restrictCopyPrintDownload.scope` nests
       - the Drive `applyLabels` shape (the baseline copies Gmail's `labelDelta`/`labelId`) and whether `labelId` is the bare ID
       - `contains_word()` and case-sensitivity
       - whether two driveActions can be combined in one rule
       - whether the server adds defaults that would show up as permanent drift
   - Drive Labels admin create/publish: **not in GAM7**, so it needs `scripts/`. Use `labels.create` (`labelType: ADMIN`, `useAdminAccess=true`; a new label starts as `UNPUBLISHED_DRAFT`), then `labels.publish`. The admin needs the "Manage Classification Labels" privilege.
   - Policy API create/patch/delete covers rules and detectors only. Quota is 1 QPS per project and per customer, and can't be raised.
2. Can a DASA call the Policy API, or does it need a super admin user via domain-wide delegation?
   **Partly answered:** Google's Policy API setup doc and ScubaGoggles both use a service account with **domain-wide delegation** plus a `subject` admin email, scope `cloud-identity.policies`. Whether a DASA works is still unverified.
3. Which tenant edition and trial is available, and is Assured Controls Plus needed for any PoC step? (Probably not.)
   **Status (2026-11-24): no tenant available.** The PoC is built against a simulated tenant until one exists.
4. Exact Chrome schema names for ephemeral profiles, downloads and printing.
   **Partly answered (GAM wiki; re-check with `gam show chromeschemas` once a tenant exists):**
   - Seen verbatim:
     - `chrome.users.UrlBlocking.urlBlocklist`
     - `chrome.users.BrowserSignin.browserSignin` (DISABLE/ENABLE/FORCE)
     - `chrome.users.BrowserGuestModeEnabled`
   - Seen verbatim only in the managed-guest twin schema: DownloadRestrictions enum values NO_SPECIAL_RESTRICTIONS … BLOCK_ALL_DOWNLOAD.
   - *(verify)*:
     - `UrlBlocking.urlAllowlist`
     - `chrome.users.ForceEphemeralMode.forceEphemeralProfiles`
     - `chrome.users.DownloadRestrictions.safeBrowsingDownloadRestrictions`
     - `chrome.users.IncognitoMode.incognitoModeAvailability`
   - Printing schema not found. The baseline guesses `chrome.users.PrintingEnabled.printingEnabled`, after Chrome's PrintingEnabled policy.

## References

- Google Workspace CMMC Level 2 Implementation Guide (Feb 2025): services.google.com/fh/files/misc/google_workspace_cmmc_implementation_guide_2025.pdf
- Cloud Identity Policy API, supported settings: docs.cloud.google.com/identity/docs/concepts/supported-policy-api-settings
- Policy API create/patch/delete: docs.cloud.google.com/identity/docs/how-to/create-patch-delete-policies
- Chrome Policy API schemas: developers.google.com/chrome/policy/guides/policy-schemas
- Drive Labels API: developers.google.com/drive/labels/guides/create-label
- DLP disable download/print/copy: knowledge.workspace.google.com/admin/security/dlp-disable-download-print-copy
- GAM7 wiki (Chrome policies, DASA): github.com/GAM-team/GAM/wiki
- CISA ScubaGoggles: github.com/cisagov/ScubaGoggles
- CISA SCuBA GWS baselines: cisa.gov/resources-tools/services/secure-cloud-business-applications-scuba-project
