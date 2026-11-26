#!/usr/bin/env bash
set -euo pipefail

swap_size=${1:-4G}

if [ "$(id -u)" -ne 0 ]; then
  echo "Run it with sudo: sudo bash $0 [swap-size, default 4G]" >&2
  exit 1
fi

apt-get update -y
apt-get install -y ca-certificates curl git openssl
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker

target_user=${SUDO_USER:-ubuntu}
usermod -aG docker "$target_user"

if ! swapon --show | grep -q /swapfile; then
  fallocate -l "$swap_size" /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
sysctl -w vm.swappiness=10
grep -q '^vm.swappiness' /etc/sysctl.conf || echo 'vm.swappiness=10' >> /etc/sysctl.conf

docker --version
docker compose version
free -h
echo "Done. Log out and back in so '$target_user' can run docker without sudo."
