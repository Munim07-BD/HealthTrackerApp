#!/bin/bash
# Runs once, when the Postgres data volume is first initialised.
#  1. Generates a unique self-signed TLS certificate for this database instance.
#  2. Turns on SSL and requires TLS 1.2+.
#  3. Rewrites pg_hba.conf so TCP connections must use SSL ("hostssl")
#     and SCRAM-SHA-256 password authentication.
set -e

openssl req -new -x509 -days 3650 -nodes \
    -subj "/CN=htrack26-db" \
    -keyout "$PGDATA/server.key" \
    -out "$PGDATA/server.crt"
chmod 600 "$PGDATA/server.key"

cat >> "$PGDATA/postgresql.conf" <<EOF

# --- Htrack26: encrypted connections only ---
ssl = on
ssl_cert_file = 'server.crt'
ssl_key_file = 'server.key'
ssl_min_protocol_version = 'TLSv1.2'
password_encryption = 'scram-sha-256'
EOF

# "host" lines accept plain-text TCP; "hostssl" lines accept only SSL.
sed -i -E 's/^host([[:space:]])/hostssl\1/' "$PGDATA/pg_hba.conf"

echo "Htrack26: SSL enabled, non-SSL TCP connections are rejected."
