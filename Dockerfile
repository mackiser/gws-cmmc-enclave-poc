# Ansible control node for the PoC: Ansible can't run natively on Windows.
# Repo is bind-mounted at /work by compose.yml, so edits on the host apply immediately.
FROM python:3.13-slim-trixie

# git: ansible-lint uses `git ls-files` to find content; just: task runner
RUN apt-get update \
    && apt-get install -y --no-install-recommends git just \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system safe.directory '*'

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /work
