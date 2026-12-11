#!/usr/bin/env bash
# cfrs.wvsos.gov serves its certificate without the intermediate. Fetch the intermediate from the address the
# certificate itself names (Authority Information Access), and build a CA file of the system roots plus it, so that
# Python still verifies the full chain to a trusted root.
set -euo pipefail
out=${1:-/tmp/wv_ca.pem}
echo | openssl s_client -connect cfrs.wvsos.gov:443 -servername cfrs.wvsos.gov 2>/dev/null | openssl x509 > /tmp/wv_leaf.pem
openssl x509 -in /tmp/wv_leaf.pem -noout -subject -issuer -dates
aia=$(openssl x509 -in /tmp/wv_leaf.pem -noout -text | sed -n 's/.*CA Issuers - URI:\(.*\)/\1/p' | head -1)
echo "AIA $aia"
curl -fsS "$aia" -o /tmp/wv_int.der
(openssl x509 -inform DER -in /tmp/wv_int.der 2>/dev/null || openssl x509 -in /tmp/wv_int.der) > /tmp/wv_int.pem
openssl x509 -in /tmp/wv_int.pem -noout -subject -issuer
cat /etc/ssl/certs/ca-certificates.crt /tmp/wv_int.pem > "$out"
openssl verify -CAfile "$out" /tmp/wv_leaf.pem
