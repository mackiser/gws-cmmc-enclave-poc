# gws-cmmc-enclave-poc

Version-controlled CMMC Level 2 baseline for a Google Workspace enclave, applied and verified with Ansible, GAM7 and CISA ScubaGoggles.

Pitch write-up (problem, 10-minute demo, before/after results, roadmap) lands in M6.

## Quick start

Everything runs in a container (Ansible can't be a control node on native Windows). Only Docker is needed on the host. To edit on one machine and run on a Docker host, use `scripts/sync-vm.sh [ssh-host] [dir]`. It mirrors the working tree, committed or not, and then you run the commands below in that directory.

```sh
docker compose build
docker compose run --rm ansible just lint
docker compose run --rm ansible just check       # dry run against the tenant
docker compose run --rm ansible just apply
docker compose run --rm ansible just audit       # read-only drift report -> evidence/, fails on drift
docker compose run --rm ansible just checklist   # manual-settings checklist -> evidence/
docker compose run --rm ansible just demo-drift  # simulated console change: detect, fix, re-audit
```

Tenant values go in `inventory/host_vars/<tenant>/`. Secrets never go in the repo (see `.gitignore`).
