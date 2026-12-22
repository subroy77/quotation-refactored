#!/usr/bin/env bash
set -uo pipefail

# Stage-1 Co-Located PgBouncer Bootstrap (Q-S1P-22):
# Waits until initdb completes (/var/lib/postgresql/data/PG_VERSION exists) AND TCP :5432
# returns a non-empty SCRAM-SHA-256 rolpassword (avoiding docker-entrypoint.sh's temporary
# unix-socket init daemon race on fresh volumes!), then launches pgbouncer on :6432.
(
    PG_USER="${POSTGRES_USER:-quotation_app}"
    PG_DB="${POSTGRES_DB:-quotation_engine}"
    HASH=""
    while true; do
        if [ -f /var/lib/postgresql/data/PG_VERSION ] && pg_isready -h 127.0.0.1 -p 5432 -U "${PG_USER}" -d "${PG_DB}" >/dev/null 2>&1; then
            CANDIDATE=$(psql -h 127.0.0.1 -p 5432 -U "${PG_USER}" -d "${PG_DB}" -Atc \
                "SELECT rolpassword FROM pg_authid WHERE rolname = '${PG_USER}';" 2>/dev/null || true)
            if [ -n "${CANDIDATE}" ]; then
                HASH="${CANDIDATE}"
                break
            fi
        fi
        sleep 1
    done
    printf '"%s" "%s"\n' "${PG_USER}" "${HASH}" > /etc/pgbouncer/userlist.txt
    chown postgres:postgres /etc/pgbouncer/userlist.txt
    chmod 600 /etc/pgbouncer/userlist.txt
    su -s /bin/sh postgres -c "pgbouncer -d /etc/pgbouncer/pgbouncer.ini"
) &

exec docker-entrypoint.sh "$@"
