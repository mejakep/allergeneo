# Allergeneo: notes for Claude Code

Internal Flask app that manages allergen and ingredient information for 20 to 30 catering outlets, and prints per-outlet ingredient documents and allergen matrices. **[SPEC.md](SPEC.md) is the source of truth for behaviour.** Read it before changing features, and update it in the same PR when behaviour changes.

This repository is **public**. Never commit secrets, `.env`, database files, real stock or supplier data, or details of where it is deployed (hosts, IPs, usernames, paths). Put machine-specific notes in `CLAUDE.local.md`, which is gitignored.

## Commands

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt            # WeasyPrint needs pango: apt install libpango-1.0-0 libpangoft2-1.0-0
python scripts/fetch_ocr.py                    # Tesseract.js files for photo reading (gitignored; the Docker build runs it)
export FLASK_APP=wsgi.py DATA_PATH=./data ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD=change-me-please
flask db upgrade && flask seed-reference && flask ensure-admin && flask seed-sample   # local DB with demo data
flask run --debug                              # http://127.0.0.1:5000
pytest -q                                      # whole suite, ~15 s
pytest -q tests/test_screens.py -k grid        # one area
flask db migrate -m "describe change"          # after changing models; always review the file
flask create-admin --email you@example.com     # create a user or reset a password (restores archived)
```

Production runs `docker/entrypoint.sh`: backup, `flask db upgrade`, `seed-reference`, `ensure-admin`, background `backup-loop`, then gunicorn with gthread workers.

## Layout

- `allergeneo/__init__.py`: `create_app`, SQLite pragmas (WAL, `foreign_keys=ON`, busy timeout), blueprint registration.
- `models.py`: SQLAlchemy 2 models. Stock, menu items, outlets, users and suppliers are **archived, never deleted**.
- `rollup.py`: allergen roll-up. A stock item contains its tagged ingredients' allergens; "contains" beats "may contain"; at an outlet, an equipment's cooking medium adds contains and other stock on the same equipment adds may-contain. **Derived values are never stored.**
- `ingredients.py`: splits supplier ingredient lists (commas outside brackets) and matches allergen keywords. Keywords are seeded from `reference.py` and editable in the app.
- `audit.py`: audit log built from SQLAlchemy session events. One entry per object per transaction, written in `before_commit`. Models opt in with the `Audited` mixin (`__audit_relations__`, `__audit_exclude__`). Excluded fields such as `password_hash` are logged as "(changed)" with no value.
- `label.py`: finds the ingredients list, "may contain" statement and allergy advice in pasted or OCR'd label text. It only uses the keyword dictionary; when unsure it keeps text rather than cutting the list short.
- `documents.py`: PDF rendering (WeasyPrint) from `templates/documents/`, the content fingerprint that drives "changed since last print", and the print ZIP.
- One blueprint per area: `stock.py`, `menu.py`, `outlets.py`, `suppliers.py`, `users.py`, `admin.py` (settings, keywords, PDFs, print), `views.py` (dashboard, audit, healthz), `auth.py`.
- `static/combo.js`: the reusable search-select. Markup is a `.combo` div with `data-source` naming a JSON `<script>` id, a hidden input and a `.combo-input`. It fires `combo:change` and `combo:add`. Use it for any new pick-from-a-list field.
- `static/label.js`: on paste (or after reading a photo with Tesseract.js in the browser: HEIC via libheif-js, optional crop box, automatic quarter-turn rotation) calls `/stock/read-label`, keeps just the ingredients, ticks may-contain and shows a note with Undo. Markup: a textarea with `data-label-reader`, optional `data-may-contain` and `data-ocr`.
- `static/search.js`: suggestions for the top-bar search box, from `/search?format=json`.
- `cli.py`: `seed-reference`, `seed-sample`, `ensure-admin`, `create-admin`, `backup`, `backup-loop`.

## Rules learned the hard way

- **SQLite migrations.** Alembic batch mode rebuilds a table by dropping and recreating it. With foreign keys on, dropping a parent table either fails or **silently cascades deletes** into child tables (it once wiped ingredients and allergen tags). `migrations/env.py` turns `foreign_keys` off before the migration transaction, wraps the run in an explicit `BEGIN` so a failure rolls back, runs `PRAGMA foreign_key_check`, then turns them back on. Keep that. For any migration that touches existing tables, extend `tests/test_migrations.py` so it upgrades a **populated** database and compares row counts in every child table.
- **Data-loss paths in forms.** When two inputs edit the same data (the ingredients text box and the tag grid), decide which wins and lock the other. Never silently rebuild one from the other. Cover it with a test.
- **gunicorn.** Use gthread workers with plenty of threads (default 32). Sync workers, or too few threads, get pinned by browsers' idle keep-alive connections and cause timeouts and 500s. The compose file may be older than the image, so new settings need defaults in `entrypoint.sh`.
- **Allergen rules.** Don't add allergen keywords or rules on your own judgement. In particular, there is no rule for fully refined soya oil and "soyabean" is deliberately not a keyword. Ask first.

## Conventions

- Server-rendered Jinja, plain CSS (`static/app.css`), small vanilla JS, no build step. Check new screens at phone width as well as desktop: wide tables go in a sideways-scrolling container and nothing may make the page wider than the screen.
- Matrix colours are fixed and independent of branding: red `#c62828` with ✔ means contains, amber `#ffc94d` with △ means may contain. Keep the symbols.
- In PDFs only allergen ingredients are bold. Item names use the brand colour.
- Every data change must go through the ORM so the audit log sees it. Use `record_event` for non-data events (logins, prints).
- Real label photos for checking photo reading by hand go in `tests/photos/`, which git ignores: they are real supplier data. Unit tests use made-up label text instead.
- Tests use the Flask test client against in-memory SQLite (`tests/conftest.py`). Add a test with every fix. Playwright works well for checking real screens and PDFs (`pdftoppm` to view them).
- The UI uses UK English.

## Branches, CI and releases

- `main` is the default branch. All work lands through PRs, and CI (`.github/workflows/ci.yml`) runs pytest on every push and PR.
- Every push to `main` publishes `ghcr.io/mejakep/allergeneo:dev` and `:dev-<short sha>`.
- A tag `vX.Y.Z` publishes `:X.Y.Z`, `:X.Y` and `:latest`, and attaches `docker-compose.yml` and `example.env` to the GitHub release. Releases are created in the GitHub UI (Releases, then Draft a new release, with a new tag on `main`) or with `git tag -a vX.Y.Z && git push origin vX.Y.Z`.
- Deployments pick a version with `ALLERGENEO_VERSION` in `.env` and redeploy. The container backs up the database before migrating.
