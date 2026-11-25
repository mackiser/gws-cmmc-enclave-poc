#!/bin/sh
# Mirror this working tree to the Docker VM so `docker compose run` there tests exactly what
# is on disk here, committed or not. Sends tracked + untracked files minus .gitignore'd ones,
# deletes files removed here, keeps VM runtime state (mock_tenant/, evidence/, .ansible/).
# Usage (Git Bash or any POSIX shell): scripts/sync-vm.sh [ssh-host] [remote-dir]
set -eu
HOST=${1:-docker}
DIR=${2:-/opt/docker/gws-cmmc-enclave-poc}
cd "$(git rev-parse --show-toplevel)"
export MSYS_NO_PATHCONV=1  # Git Bash: don't rewrite /opt/... into a Windows path

# --ignore-failed-read: files deleted here but still in git's index are skipped, not fatal
git ls-files -z --cached --others --exclude-standard \
  | tar --null --ignore-failed-read -T - -cf - \
  | ssh "$HOST" "set -e; cd '$DIR'
      find . -mindepth 1 -maxdepth 1 ! -name mock_tenant ! -name evidence ! -name .ansible -exec rm -rf {} +
      tar -xf -"
echo "synced to $HOST:$DIR"
