#!/bin/sh
set -e

# Back up the existing database before any migration runs.
flask backup --label pre-start
flask db upgrade
flask seed-reference
flask ensure-admin

# Nightly backups in the background.
flask backup-loop --hour "${BACKUP_HOUR:-3}" &

# Bulk printing renders many PDFs in one request, so allow it time.
exec gunicorn --bind 0.0.0.0:8000 --workers "${GUNICORN_WORKERS:-2}" --timeout "${GUNICORN_TIMEOUT:-300}" \
    --access-logfile - --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}" wsgi:app
