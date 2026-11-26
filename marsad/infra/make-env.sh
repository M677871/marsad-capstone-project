#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
out=.env.production

if [ -e "$out" ]; then
  echo "$out already exists. Delete it first if you really want new secrets." >&2
  exit 1
fi

if [ "${1:-}" = "--local" ]; then
  mrsad_site=http://mrsad.localhost
  sis_site=http://sis.localhost
  http_port=8088
  https_port=8443
  mrsad_url=http://mrsad.localhost:8088
  sis_url=http://sis.localhost:8088
elif [ $# -eq 2 ]; then
  mrsad_site=$1
  sis_site=$2
  http_port=80
  https_port=443
  mrsad_url=https://$1
  sis_url=https://$2
else
  echo "usage: $0 --local" >&2
  echo "       $0 <mrsad-hostname> <sis-hostname>" >&2
  exit 2
fi

hex() { openssl rand -hex "$1"; }
key=$(mktemp)
trap 'rm -f "$key"' EXIT
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$key" 2>/dev/null
private_b64=$(base64 < "$key" | tr -d '\n')
public_b64=$(openssl pkey -in "$key" -pubout 2>/dev/null | base64 | tr -d '\n')

umask 077
cat > "$out" <<EOF
MRSAD_PUBLIC_URL=$mrsad_url
SIS_PUBLIC_URL=$sis_url
MRSAD_SITE_ADDRESS=$mrsad_site
SIS_SITE_ADDRESS=$sis_site
HTTP_PORT=$http_port
HTTPS_PORT=$https_port

IMAGE_REGISTRY=mrsad-prod
IMAGE_TAG=local

MRSAD_DB_USER=mrsad
MRSAD_DB_PASSWORD=$(hex 18)
MRSAD_DB_NAME=mrsad
SIS_DB_USER=sis
SIS_DB_PASSWORD=$(hex 18)
SIS_DB_NAME=sis

SERVICE_KEY=$(hex 32)
ADMIN_JWT_SECRET=$(hex 32)
JWT_PRIVATE_KEY_PEM_B64=$private_b64
JWT_PUBLIC_KEY_PEM_B64=$public_b64
SEED_PASSWORD=Demo-$(hex 6)

INFERENCE_TORCH_THREADS=2

SMTP_HOST=
SMTP_PORT=587
SMTP_STARTTLS=true
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=

TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_WHATSAPP_FROM=
EOF
echo "Wrote marsad/infra/$out with new random secrets (nothing was printed)."
