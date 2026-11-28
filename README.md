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
