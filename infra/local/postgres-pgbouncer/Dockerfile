# Stage-1 Co-Located PostgreSQL 16 + Built-In PgBouncer (:6432 Transaction Mode) (Q-S1P-22)
FROM pgvector/pgvector:pg16

RUN apt-get update && apt-get install -y --no-install-recommends \
        pgbouncer \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /etc/pgbouncer /var/run/pgbouncer \
    && chown -R postgres:postgres /etc/pgbouncer /var/run/pgbouncer

COPY pgbouncer.ini /etc/pgbouncer/pgbouncer.ini
COPY start-pg-with-pgbouncer.sh /usr/local/bin/start-pg-with-pgbouncer.sh
RUN chmod +x /usr/local/bin/start-pg-with-pgbouncer.sh

EXPOSE 5432 6432
ENTRYPOINT ["/usr/local/bin/start-pg-with-pgbouncer.sh"]
CMD ["postgres"]
