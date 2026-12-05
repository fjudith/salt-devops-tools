# salt-ubuntu-devops-tools

> **Windows Users**: [Setup appropriate WSL engine](./WSL2.md)

## Enable passwordless sudo

Run the following command line to enable passwordless sudo access.

```bash
cat <<EOF | sudo tee /etc/sudoers.d/$(id -un)
$(id -un) ALL=(ALL:ALL) NOPASSWD:ALL
EOF
```

## Install Salt

```bash
cat <<EOF | sudo tee /etc/apt/preferences.d/salt-pin-1001
Package: salt-*
Pin: version 3008.*
Pin-Priority: 1001
EOF
curl -fsSL https://packages.broadcom.com/artifactory/api/security/keypair/SaltProjectKey/public \
| sudo tee /etc/apt/keyrings/salt-archive-keyring.pgp \
&& echo "deb [signed-by=/etc/apt/keyrings/salt-archive-keyring.pgp arch=amd64]  https://packages.broadcom.com/artifactory/saltproject-deb stable main" \
| sudo tee /etc/apt/sources.list.d/salt.list \
&& sudo apt-get update -yqq \
&& sudo apt-get install -yqq salt-minion
```

## Clone this repo

Run the following commands to clone the repository and set appropriate permissions.

```bash
sudo git clone https://github.com/fjudith/salt-ubuntu-devops-tools /srv/salt \
&& sudo chown -R $(id -un) /srv/salt
```


## Deploy Salt Pillar from the example

Run the following commands to configure the pillar.

```bash
sudo mkdir -vp /srv/pillar \
&& sudo chown $(id -un) /srv/pillar \
&& cp -vf /srv/salt/pillar.sls.example /srv/pillar/devops.sls \
&& cp -vf /srv/salt/pillar.top.sls.example /srv/pillar/top.sls
```

Edit the `/srv/pillar/devops.sls` to customize installed tools.
See the [state catalogue](docs/states/index.md) for what each state installs and its pillar key.

**example**:

```yaml
common:
  enabled: true
aquasecurity:
  trivy:
    enabled: true
  falco:
    enabled: false
hashicorp:
  terraform:
    cli:
      enabled: true
pulumi:
  cli:
    enabled: false
kubernetes:
  cli:
    enabled: true
  helm:
    enabled: true
```

## Installation

Run the following command to install the tools locally with Salt (i.e. Salt Masterless)

```bash
sudo salt-call --local state.highstate
```

**Debug only**:

```bash
sudo salt-call --local  state.highstate --file-root=/srv/salt --pillar-root=/srv/pillar --retcode-passthrough -l info
```

## Cleaning up old versions
Each state run installs the pinned version next to the older ones, so `/usr/local/<tool>/<version>` directories pile up. `scripts/prune-versions.py` keeps the newest 5 versions of each tool and removes the rest. It also prunes stale downloads in `/var/cache/salt/minion/extrn_files` (files that name only versions nothing pins) and runs `apt-get clean` and `autoclean`.

It is a dry run unless you pass `--apply`, and `--apply` needs root:
```bash
python3 scripts/prune-versions.py            # list what would be removed and the space it frees
sudo python3 scripts/prune-versions.py --apply
sudo python3 scripts/prune-versions.py --apply --keep 3 --tool aws-cli
```
It never removes a version that a symlink in `/usr/local/bin` points to, that `defaults.yaml` or the pillar pins, that is the installed `.deb`, or that a running process uses. A tool whose active version cannot be identified is skipped and reported. Only directories that a state in this repository creates are touched. Run it with `--help` for the other options.

To run it weekly, enable the `maintenance.prune` state (it installs `/usr/local/sbin/prune-versions` and a systemd timer; highstate itself never prunes):
```yaml
maintenance:
  prune:
    enabled: true
    keep: 5
```
On WSL2, freeing space in Ubuntu does not shrink the Windows disk file; see [WSL2.md](./WSL2.md) for `fstrim` and the VHD compaction. Tests: `python3 -m unittest scripts/test_prune_versions.py`.

## Development

Git hooks are managed with [prek](https://prek.j178.dev), a drop-in replacement for pre-commit. The `prek.cli` state installs it (`prek: cli: enabled: true` in the pillar).

Install the git hooks once per clone (`pre-commit` and `commit-msg`, from `default_install_hook_types` in `.pre-commit-config.yaml`):

```bash
prek install
```

Run the hooks (whitespace and end-of-file fixers, `check-yaml`, `check-added-large-files`, `salt-lint`, `yamllint`):

```bash
prek run --all-files
prek run --files <paths>
```

Commit messages must follow [Conventional Commits](https://www.conventionalcommits.org) (`feat:`, `fix:`, `chore:`, ...); the `commit-msg` hook rejects other messages.

Pull requests to `main` are checked by the `PR validation` workflow (`.github/workflows/pr-validation.yaml`): the same hooks on all files, a render of every state with tools enabled and disabled, and `test=True` plus download URL checks for the changed states.
