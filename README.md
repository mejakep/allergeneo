# Allergeneo

Internal web app that keeps allergen and ingredient information up to date across catering outlets, and prints per-outlet ingredient documents and allergen matrices. See [SPEC.md](SPEC.md) for the full product spec.

## Deploying

1. From the latest [release](../../releases), download `docker-compose.yml` and `example.env`.
2. Copy `example.env` to `.env` and fill it in (at least `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`).
3. Run `docker compose up -d`, or in Portainer add a stack from `docker-compose.yml` and load `.env` as its environment variables.
4. Open `http://<host>:<HOST_PORT>` and log in.

To upgrade, or to switch between dev builds and releases, change `ALLERGENEO_VERSION` in `.env` and redeploy. The container backs up the database before running migrations on start-up, and takes a nightly backup into `DATA_PATH/backups`.

| Image tag | Built from |
| --- | --- |
| `dev`, `dev-<commit>` | every push to `main` |
| `1.2.3`, `1.2`, `latest` | release tags such as `v1.2.3` |

The data folder must be writable by UID 1000 (`sudo chown 1000 ./data`).

## Developing

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/fetch_ocr.py                     # optional: enables "Read a photo of the label"
export FLASK_APP=wsgi.py DATA_PATH=./data ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD=change-me-please
flask db upgrade && flask seed-reference && flask ensure-admin && flask seed-sample
flask run --debug
pytest -q
```

After changing models, create a migration with `flask db migrate -m "describe change"` and review it before committing.

Never commit `.env`, real stock data or database files; the repository is public.
