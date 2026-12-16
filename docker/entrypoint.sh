#!/bin/sh
set -e

# Back up the existing database before any migration runs.
flask backup --label pre-start
flask db upgrade
flask seed-reference
flask ensure-admin

# Nightly backups in the background.
flask backup-loop --hour "${BACKUP_HOUR:-3}" &

# Threaded workers, so browsers' idle pre-opened connections can't tie up
# every worker (that caused WORKER TIMEOUT errors with sync workers).
# Bulk printing renders many PDFs in one request, so allow it time.
exec gunicorn --bind 0.0.0.0:8000 --workers "${GUNICORN_WORKERS:-2}" \
    --worker-class gthread --threads "${GUNICORN_THREADS:-32}" --timeout "${GUNICORN_TIMEOUT:-300}" \
    --control-socket /tmp/gunicorn.ctl \
    --access-logfile - --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}" wsgi:app
