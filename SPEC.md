# Allergeneo product spec

Draft v0.3 · 16 December 2026

## Overview

Allergeneo is an internal web app that keeps allergen and ingredient information correct across 20 to 30 catering outlets at a seaside theme park and other seaside attractions. Ingredients are entered once, on the stock item, and every menu item, outlet menu and printed document that uses that stock item updates automatically.

**Users.** One admin role for v1. The admin creates, edits and prints everything. There are no outlet-level logins yet.

**In scope for v1**

- Stock items with full supplier ingredient lists, allergen ingredients identified and highlighted in bold
- Menu items built from one or more stock items, with a generated combined ingredient list
- Outlets, each with its own menu drawn from a shared pool of menu items
- Shared cooking equipment (fryers, steamers, ovens) that adds allergens from the cooking oil and from shared use
- Printable per-outlet documents: a full menu ingredients document and an allergen matrix of the 14 allergens, carrying company branding, a company-wide allergen statement and an optional outlet statement
- A full audit log of every change
- Changes cascade: editing a stock item updates every menu item and outlet document that uses it
- Sized for hundreds of stock items and tens of menu items per outlet

**Not in v1**

- Customer-facing online view (planned for later)
- Multiple user roles or outlet manager logins
- Quantities, recipe costing or nested sub-recipes
- Sign-off or approval before a change takes effect
- Nutrition information

## Data model

Stock items are the single source of truth. Menu items, outlet menus and documents never store allergen data of their own; they work it out from the stock items they contain, so a change in one place reaches every outlet.

```
Stock items ──> Menu items ──> Outlet menus ──> Printed documents
(edited)        (computed from stock, never stored)
```

| Entity | Key fields | Notes |
| --- | --- | --- |
| Allergen | name, display order | The 14 UK regulated allergens, seeded and fixed. They are the matrix columns. |
| Allergen keyword | word or phrase, allergen | Dictionary used to spot allergen ingredients in supplier lists, for example “whey” to Milk, “semolina” to Cereals containing gluten, “tahini” to Sesame. Seeded with a starter list, editable by the admin. |
| Stock item | name, supplier, supplier product code, ingredients (ordered), may contain (allergens), last checked date, notes, archived flag | Holds the full supplier ingredient list. Each ingredient can be tagged with one or more allergens; tagged ingredients print in bold and make up the stock item’s “contains”. |
| Menu item | name, category, description, stock items (one or more), archived flag | No quantities, no sub-recipes. Order of stock items is kept for the combined ingredient list. |
| Outlet | name, site, notes, outlet allergen statement (optional), menu items, archived flag | An outlet’s menu is a list of shared menu items. A menu item can sit on any number of outlets. |
| Cooking equipment | outlet, name, type (fryer, steamer, oven), cooking medium (a stock item, optional), stock items cooked in it | See Shared cooking equipment. |
| Settings | company name, logo, brand colour, company allergen statement | One set for the whole company. |
| Audit entry | timestamp, user, action, entity type, entity id, before, after | One row per change. See Audit log. |

**Derived values (never stored, always computed)**

- A stock item **contains** every allergen tagged on any of its ingredients.
- A menu item’s base **contains** is the union of its stock items’ contains. Its base **may contain** is the union of its stock items’ may contain, minus anything it contains. “Contains” always wins over “may contain”.
- At a given outlet, cooking equipment adds to those base values (see Shared cooking equipment), so the same menu item can differ between outlets.
- A menu item’s combined ingredient list is each stock item’s name followed by its ingredients in brackets, in the order set on the menu item, with allergen ingredients in bold, and, at an outlet, the cooking medium after any stock item cooked in equipment that has one.
- An outlet’s documents are built from its current menu and equipment at the moment of printing.

**Deleting.** Stock items, menu items and outlets are archived, not deleted, so the audit log and past documents still make sense. A stock item in use by a live menu item cannot be archived until it is removed from those menu items; the app lists which ones.

## Shared cooking equipment

Only bulk cooking equipment is recorded: fryers, steamers, ovens and similar. Work surfaces and prep areas are cleaned and separated for allergens, so they are not in the app, and most stock items have no equipment at all.

Each outlet has its own equipment list. Each piece of equipment has an optional cooking medium (a stock item, such as the fryer oil) and a list of the stock items cooked in it at that outlet. Any menu item at that outlet that uses one of those stock items picks up the effects below.

| Source | Effect | Example |
| --- | --- | --- |
| Cooking medium | The medium’s ingredients are listed after the stock item cooked in it, and its allergens count as **contains** for the menu item | Chicken burger: “Chicken patty (…), fried in Rapeseed oil (…)”. An oil containing soya adds Soya as contains |
| Shared use | Every allergen contained by any other stock item on the same equipment is added as **may contain** | Scampi shares Fryer 1 with the chicken patty, so the chicken burger may contain Crustaceans |

- Only the stock item that goes in the equipment changes in the ingredient list; the bun and salad in the burger are untouched. Allergens still roll up to the whole menu item.
- The medium is an ordinary stock item, so a supplier change to the oil flows through like any other stock edit.
- Shared use is worked out from the equipment’s stock list, so adding battered fish to a fryer updates everything else cooked in it at once. A fryer that only ever holds gluten-free stock adds no gluten.
- The same menu item can show different allergens at different outlets. The menu item screen shows its base allergens plus a per-outlet breakdown, and each matrix mark can explain itself, for example “may contain: Fryer 1 also cooks Scampi”.
- An outlet’s equipment list can be copied from another outlet as a starting point.

## Features and screens

Every screen is behind the admin login. Lists are searchable and filterable by name, allergen and archived status.

**Stock items**

- List, create, edit, archive and restore stock items.
- Edit form: name, supplier, product code, ingredients, may-contain ticks for the 14 allergens, last checked date and notes.
- Paste the supplier’s full ingredient list. The app splits it into ingredients (keeping bracketed sub-ingredients together) and pre-tags allergen ingredients using the keyword dictionary. The admin confirms or corrects each tag.
- Tagged ingredients print in bold, and their allergens become the stock item’s “contains” automatically. Words that match a keyword but were left untagged are flagged for review.
- “Where used” panel: every menu item, outlet and piece of equipment that uses this stock item.
- Saving shows an impact summary before it commits, for example “This change affects 6 menu items across 14 outlets”.
- “Last checked” date with a filter for stock items not checked in the last N months, so supplier spec reviews do not slip.

**Menu items**

- List, create, edit, archive and restore menu items.
- Pick stock items from a searchable list and set their order.
- Live preview of the combined ingredient list and the allergen row (contains / may contain) as stock items are added.
- Duplicate a menu item to make a variant quickly.
- “Where used” panel listing outlets.

**Outlets**

- List, create, edit, archive and restore outlets.
- Add menu items to an outlet’s menu from the shared pool, or copy the whole menu from another outlet as a starting point.
- Manage the outlet’s bulk cooking equipment, its cooking medium and the stock items cooked in each.
- Optional outlet allergen statement, printed under the company statement.
- Group menu items by category on the outlet’s documents.
- Buttons to generate the outlet’s ingredients document and allergen matrix.

**Bulk printing**

- One button that generates every outlet’s documents as a single ZIP of PDFs, for reprinting after a supplier change.
- A “changed since” filter: generate only the outlets whose documents changed since a chosen date.

**Admin**

- Log in and out; change password.
- Settings: company name, logo upload, brand colour and the company-wide allergen statement (seeded with a sample). Changes apply to every outlet’s next printout.
- Allergen keyword dictionary editor.
- First admin account created from the `.env` file on first start.
- A seed command loads made-up sample data (suppliers, stock items, menu items, outlets, fryers) for development and demos.

## Printed documents

Each outlet gets two A4 PDFs, generated on demand from live data. Both carry the outlet name, a generated-on date and time, and a short document reference so staff can tell which printout is current.

**Menu ingredients document (portrait)**

- Header with company logo, name and brand colour, and the outlet name.
- One entry per menu item, grouped by category.
- Each entry: menu item name, combined ingredient list with allergen ingredients in bold (including “Cooked in: …” where relevant), then a line “Contains: …” and a separate line “May contain: …”.
- The company allergen statement, followed by the outlet statement when one is set.

**Allergen matrix (landscape)**

- Rows are the outlet’s menu items, grouped by category. Columns are the 14 allergens.
- Each cell is one of three states, distinguished by both symbol and shade so they still read on a black-and-white printer:

| State | Mark | Shade |
| --- | --- | --- |
| Contains | ✔ tick | Dark fill |
| May contain | △ triangle | Light fill |
| Neither | Blank | None |

- A key explaining the marks on every page; header row repeats on each page.
- Company logo and outlet name in the header; company and outlet statements at the foot.

Documents are rendered from HTML templates with WeasyPrint, so layout changes are plain HTML and CSS.

## Audit log

Every create, edit, archive, restore and menu change is recorded in the same database transaction as the change itself, so the log can never miss an edit. There is no sign-off step; changes take effect immediately.

- Each entry stores who, when, what kind of record, which record, the action, and the before and after values of the changed fields.
- Log in, log out and failed log-in attempts are recorded too.
- Every PDF generation is recorded with its outlet and document reference, so you can tell which version was printed when.
- Log screen: filter by date range, record type, record and action. Each record’s edit page links to its own history.
- The log is append-only in the app: no screen edits or deletes entries.
- Entries are kept indefinitely. At this scale (a few thousand changes a year) storage is not a concern.

## Tech stack and deployment

One Docker image, built by GitHub Actions and published to GitHub Container Registry, runs the whole app. The only state is a SQLite file on a mounted volume.

| Layer | Choice | Why |
| --- | --- | --- |
| Language and framework | Python, Flask | Small, familiar, full control over screens |
| App server | gunicorn | Standard production server for Flask |
| Database | SQLite in WAL mode on a Docker volume | One admin, light load; WAL lets gunicorn workers read while one writes |
| ORM and migrations | SQLAlchemy, Alembic (via Flask-Migrate) | Schema upgrades run safely on start-up against the existing volume; keeps a later move to Postgres open |
| Pages | Jinja templates, htmx for live previews | No JavaScript build step; one container |
| Auth | Flask-Login, hashed password, CSRF protection | Single admin role, room for more roles later |
| PDFs | WeasyPrint | Documents designed in HTML and CSS |
| HTTPS | Optional: the homelab’s existing reverse proxy, or Caddy | Automatic certificates; the app itself speaks plain HTTP inside the network |
| Backups | Nightly SQLite backup to a second volume, optionally Litestream to cloud storage | The database is the only copy of the allergen data |
| CI/CD | GitHub Actions: tests, then build and push image tagged with version and `latest` | Deploy anywhere that runs Docker |

**Repository hygiene (public repo)**

- No secrets, real stock data or database files in git. Configuration comes from environment variables; an `.env.example` documents them.
- A small set of made-up sample data for local development and tests.

**Deploying an update**

1. Every push to `main`: Actions runs the tests and publishes `ghcr.io/mejakep/allergeneo:dev` and `:dev-<short commit>`.
2. Every release tag such as `v1.2.0`: Actions publishes `:1.2.0`, `:1.2` and `:latest`, and attaches `docker-compose.yml` and `example.env` to the GitHub release.
3. First deployment (homelab Ubuntu VM with Portainer): download both files, fill in `example.env`, rename it `.env`, and start it as a Portainer stack or with `docker compose up -d`.
4. Upgrading or switching between dev builds and releases: change `ALLERGENEO_VERSION` in `.env` and redeploy. The app backs up the database, then runs migrations on start-up.

| Variable | Example | Purpose |
| --- | --- | --- |
| ALLERGENEO\_VERSION | 1.2.0 or dev | Image tag to run |
| HOST\_PORT | 8080 | Port the app listens on at the VM |
| SECRET\_KEY | a long random string | Signs login sessions |
| ADMIN\_EMAIL, ADMIN\_PASSWORD |  | First admin account, used only on first start |
| TZ | Europe/London | Times on documents and in the audit log |
| DATA\_PATH | ./data | Host folder for the database, logo and backups |
| BACKUP\_KEEP\_DAYS | 14 | How many nightly backups to keep |

**Testing**

- Unit tests for allergen roll-up (contains beats may contain, sub-types, archived items).
- Tests that render each PDF from sample data.
- pytest, run in CI on every push.

## Future ideas

These are out of scope for v1, but the data model is shaped so none of them needs a rewrite.

- **Customer-facing view.** A public, read-only page per outlet (reachable by QR code on the printed sheets) showing the same ingredient and allergen data, with filters such as “show me dishes without milk”.
- **More roles.** Outlet managers who can view and print their own outlet’s documents, or editors who change stock but not outlets.
- **Sub-recipes.** A prepared component (a house sauce, a batter) used as an ingredient of other menu items.
- **Spreadsheet import.** Loading existing stock and menu data from CSV or Excel at launch.
- **Supplier spec uploads.** Attaching the supplier’s PDF spec sheet to each stock item.

## Open questions

None open as of this draft. Spreadsheet import of existing data is deferred to after launch (see Future ideas).
