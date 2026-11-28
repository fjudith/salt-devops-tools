#!/usr/bin/env bash
# Install salt-minion VERSION (default 3008.2) from the Broadcom apt repo, as in README "Install Salt".
set -euo pipefail
version=${1:-3008.2}

printf 'Package: salt-*\nPin: version %s*\nPin-Priority: 1001\n' "$version" \
  | sudo tee /etc/apt/preferences.d/salt-pin-1001 > /dev/null
sudo mkdir -p /etc/apt/keyrings
curl -fsSL --retry 3 https://packages.broadcom.com/artifactory/api/security/keypair/SaltProjectKey/public \
  | sudo tee /etc/apt/keyrings/salt-archive-keyring.pgp > /dev/null
echo "deb [signed-by=/etc/apt/keyrings/salt-archive-keyring.pgp arch=amd64] https://packages.broadcom.com/artifactory/saltproject-deb stable main" \
  | sudo tee /etc/apt/sources.list.d/salt.list > /dev/null
sudo apt-get update -qq
sudo apt-get install -yqq salt-minion
salt-call --version
