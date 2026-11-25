# Run inside the container: docker compose run --rm ansible just <recipe>

# List recipes
default:
    @just --list

# ansible-lint (production profile) over the whole repo
lint:
    ansible-lint

# Dry run: show what would change, change nothing
check:
    ansible-playbook playbooks/site.yml --check --diff

# Apply the baseline to the tenant
apply:
    ansible-playbook playbooks/site.yml --diff

# Read-only drift audit: dated report in evidence/, exits non-zero on drift
audit:
    ansible-playbook playbooks/audit.yml --check

# Drift demo (simulated tenant; on a real one do step 1 in the console): change, audit, check, apply, audit
demo-drift:
    @echo "== 0/5  Start from a compliant tenant"
    @ansible-playbook playbooks/site.yml > /dev/null
    @echo "== 1/5  An admin re-enables downloads in the console (simulated with fakegam)"
    python3 scripts/fakegam.py update chromepolicy chrome.users.DownloadRestrictions json '{"fields": [{"name": "safeBrowsingDownloadRestrictions", "value": "NO_SPECIAL_RESTRICTIONS"}]}' ou "/CUI Enclave"
    @echo "== 2/5  Audit detects it and writes a dated report (fails on purpose)"
    -ansible-playbook playbooks/audit.yml --check
    @echo "== 3/5  Check mode previews the correction"
    ansible-playbook playbooks/site.yml --check --diff
    @echo "== 4/5  Apply corrects it"
    ansible-playbook playbooks/site.yml --diff
    @echo "== 5/5  Audit again: clean"
    ansible-playbook playbooks/audit.yml --check

# Render the manual-settings checklist to evidence/<tenant>-gui-checklist.md
checklist:
    ansible-playbook playbooks/site.yml --tags checklist

# Self-checks for the helper scripts
test:
    python3 scripts/fakegam.py selftest
    python3 scripts/drive_labels.py selftest
