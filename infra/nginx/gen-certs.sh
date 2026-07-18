#!/bin/sh
# Generate a self-signed cert into the shared certs volume on first boot.
# Replace with a real cert (mounted or via ACME) for anything but localhost.
set -eu

CERT_DIR="${CERT_DIR:-/certs}"
CRT="$CERT_DIR/harmony.crt"
KEY="$CERT_DIR/harmony.key"

if [ -f "$CRT" ] && [ -f "$KEY" ]; then
    echo "cert already present at $CRT"
    exit 0
fi

mkdir -p "$CERT_DIR"
openssl req -x509 -nodes -newkey rsa:2048 \
    -keyout "$KEY" -out "$CRT" \
    -days 825 -subj "/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
chmod 600 "$KEY"
echo "generated self-signed cert at $CRT"
