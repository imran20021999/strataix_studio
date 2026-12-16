#!/bin/sh
# Add MASTER_ENCRYPTION_KEY to the repo-root .env if it is not there yet. The key is never printed.
# Keep a copy somewhere safe: without it, saved model keys and tool headers cannot be decrypted.
set -eu
cd "$(dirname "$0")/.."

if [ -f .env ] && grep -q '^MASTER_ENCRYPTION_KEY=.' .env; then
  echo "MASTER_ENCRYPTION_KEY is already set in .env; nothing changed."
  exit 0
fi

key=$(openssl rand -base64 32)
umask 077
printf '\nMASTER_ENCRYPTION_KEY=%s\n' "$key" >>.env
echo "Added MASTER_ENCRYPTION_KEY to .env. Keep a copy of that file somewhere safe."
