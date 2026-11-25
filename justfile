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

# Render the manual-settings checklist to evidence/<tenant>-gui-checklist.md
checklist:
    ansible-playbook playbooks/site.yml --tags checklist

# CISA ScubaGoggles assessment; writes a timestamped report folder under evidence/
scuba *args:
    scubagoggles gws -o evidence/ {{ args }}

# Self-checks for the helper scripts
test:
    python3 scripts/fakegam.py selftest
    python3 scripts/drive_labels.py selftest
