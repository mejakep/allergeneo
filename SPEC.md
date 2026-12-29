# Allergeneo product spec

v1.3 · 20 December 2026 · Describes v1.2.0 (unreleased): v1.1.0 plus streamlined everyday workflows, and reading ingredients from pasted labels and photos. Update it alongside any change in behaviour.

## Overview

Allergeneo is an internal web app that keeps allergen and ingredient information correct across 20 to 30 catering outlets at a seaside theme park and other seaside attractions. Ingredients are entered once, on the stock item, and every menu item, outlet menu and printed document that uses that stock item updates automatically.

**Users.** Two roles. Admins create, edit and print everything, including managing other users. View-only users can look up stock items, menu items, suppliers and outlets and open outlet PDFs, but cannot change anything. There are no outlet-level logins yet.

**In scope for v1**

- Stock items with full supplier ingredient lists, allergen ingredients identified and highlighted in bold
- Menu items built from one or more stock items, with a generated combined ingredient list
- Outlets, each with its own menu drawn from a shared pool of menu items
- Shared cooking equipment (fryers, steamers, ovens) that adds allergens from the cooking oil and from shared use
- Printable per-outlet documents: a full menu ingredients document and an allergen matrix of the 14 allergens, carrying company branding, a company-wide allergen statement and an optional outlet statement
- Supplier records shared by stock items
- User accounts, admin or view-only, archived rather than deleted
- A dashboard of things needing attention and recent changes
- A full audit log of every change
- Usable on phones and tablets (not mobile-first)
- Changes cascade: editing a stock item updates every menu item and outlet document that uses it
- Sized for hundreds of stock items and tens of menu items per outlet

**Not in v1**

- Customer-facing online view (planned for later)
- Outlet manager logins, or roles other than admin and view-only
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
| Supplier | name (unique, required), address, email, phone, website | Picked on the stock item form from a search list, or added there in a pop-up. |
| Stock item | name, supplier (record), supplier product code, ingredients (ordered), may contain (allergens), last checked date, notes, archived flag | Holds the full supplier ingredient list. Each ingredient can be tagged with one or more allergens; tagged ingredients print in bold and make up the stock item’s “contains”. |
| Menu item | name, category, description, stock items (one or more), archived flag | No quantities, no sub-recipes. Order of stock items is kept for the combined ingredient list. |
| Outlet | name, site, notes, outlet allergen statement (optional), menu items, archived flag | An outlet’s menu is a list of shared menu items. A menu item can sit on any number of outlets. |
| Cooking equipment | outlet, name, type (fryer, steamer, oven), cooking medium (a stock item, optional), stock items cooked in it | See Shared cooking equipment. |
| Settings | company name, logo, brand colour, company allergen statement | One set for the whole company. |
| User | email (unique), name, password hash, role (admin or viewer), archived flag | Existing users from v1.0 became admins. Archived users cannot log in. |
| Audit entry | timestamp, user, action, entity type, entity id, before, after | One row per change. See Audit log. |

**Derived values (never stored, always computed)**

- A stock item **contains** every allergen tagged on any of its ingredients.
- A menu item’s base **contains** is the union of its stock items’ contains. Its base **may contain** is the union of its stock items’ may contain, minus anything it contains. “Contains” always wins over “may contain”.
- At a given outlet, cooking equipment adds to those base values (see Shared cooking equipment), so the same menu item can differ between outlets.
- A menu item’s combined ingredient list is each stock item’s name followed by its ingredients in brackets, in the order set on the menu item, with allergen ingredients in bold, and, at an outlet, the cooking medium after any stock item cooked in equipment that has one.
- An outlet’s documents are built from its current menu and equipment at the moment of printing.

**Deleting.** Stock items, menu items, outlets and users are archived, not deleted, so the audit log and past documents still make sense. A stock item in use by a live menu item cannot be archived until it is removed from those menu items; the app lists which ones.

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

Every screen is behind a login. View-only users see the stock, menu item, supplier and outlet screens and outlet PDFs, and nothing else (see Users). Lists are searchable and filterable by name, allergen and archived status.

After setup the app is used occasionally, for three jobs: a product's ingredients change, an outlet's menu changes, or a printed sheet needs replacing. Screens are built so someone who hasn't used the app for months can do each of these without remembering where things are: the dashboard starts from the job, every change says what it does to allergens, and every change that affects printed documents offers to reprint them.

**Navigation and search**

- The Allergeneo logo (a small matrix whose filled cells form an A, in `static/brand/`) is the favicon and appears in the top bar and on the login page. It is separate from the company logo in Settings, which goes on printed documents.
- Top bar: Outlets, Menu items, Stock items, Suppliers, Print, and an Admin menu (Audit log, Users, Settings, Allergen keywords). Viewers see only the first four.
- A search box in the top bar, for everyone, suggests matches as you type (from two characters): outlets (name or site), menu items, stock items (name, supplier or product code) and suppliers, grouped by kind. Enter opens a full results page. Archived records aren't searched.

**Stock items**

- List, create, edit, archive and restore stock items.
- Edit form: name, supplier, product code, ingredients, may-contain ticks for the 14 allergens, last checked date and notes.
- Supplier is a search-select over supplier records, with "Add new supplier" opening a pop-up that creates one without leaving the form.
- "Last checked" defaults to today on every save; the previous date is shown as a hint.
- Paste the supplier’s full ingredient list. The app splits it into ingredients (keeping bracketed sub-ingredients together) and pre-tags allergen ingredients using the keyword dictionary. The admin confirms or corrects each tag.
- Pasting more than the ingredients list (product name, allergy advice, storage, nutrition and so on) keeps just the ingredients list, found after an "Ingredients" heading and ending at the first recognised label section outside brackets ("May contain", "Allergy advice", "Contains:", "Made in a factory…", "Free from", "Suitable for", "Nutrition", "Store…", "Best before" and similar). When unsure it keeps text rather than drops it: a cut-off list loses allergens, while leftover text is easy to see and delete. A note under the box shows the text left out, with Undo.
- A "may contain" statement in the pasted text ticks the matching may-contain boxes, using the keyword dictionary. So does factory wording: "made in a factory that also handles nuts", "produced on a line that uses sesame", "made in the same factory as products containing peanuts". Wording that says "not", "no", "free", "never" or "without" ("made in a nut free factory") ticks nothing. Boxes are only ticked, never unticked, and Undo unticks them.
- Separate allergy advice in the pasted text ("Allergy advice: contains milk, egg") is only used as a check: the note warns when it names an allergen that no ingredient mentions, and points out allergens in the ingredients it doesn't name. "See ingredients in bold" sentences are ignored. "Free from" and "Suitable for" text never counts as allergens.
- Words the printer split over two lines ("Soy-" / "bean") are joined, because "Soy-bean" would not match the soya keywords, and the note lists them for checking.
- Read a photo of the label: the browser reads the text with Tesseract.js (on the device; the photo is not uploaded or kept), then it is treated like a paste. The note shows the photo and asks for every word to be checked against the label. The button only appears when the Tesseract files are installed (`scripts/fetch_ocr.py`, run by the Docker build).
  - JPEG, PNG and iPhone HEIC photos. HEIC opens with libheif-js where the browser can't open it itself.
  - Before reading, the photo is shown so the user can drag a box around the ingredients (with any allergy advice or "may contain"), or read the whole photo. A box gives much cleaner text when the label has headings, columns or other text beside the list.
  - Sideways and upside-down photos are turned the right way up: a quick low-resolution read at each quarter turn picks the one with the most clearly read words. Small tilts are straightened by Tesseract.
  - The photo is read in greyscale with extra contrast at about 3000 pixels, and stray symbols that are really specks ("~", "=", "|") are dropped.
  - Because OCR adds and drops brackets and misreads letters, sections that never appear inside an ingredients list ("Allergy advice", "Nutrition", "Cooking instructions", "Best before", "Net weight", "… origin:" and similar) end the list even inside brackets, a misread "Ingredients" heading ("\ngredients", "|ngredients") still counts, and allergy advice ends at the next labelled line ("MSC number: …").
- Nothing is saved until the form is saved. The same paste and photo reading works in the menu item form's "New stock item" pop-up, which also has may-contain ticks.
- Tagged ingredients print in bold, and their allergens become the stock item’s “contains” automatically. Words that match a keyword but were left untagged are flagged for review.
- Tag grid: one row per ingredient with editable wording and a tick per allergen. Editing wording in the grid updates the text box. Typing in the text box locks the grid's wording until saved (the text box wins), and ticks are kept for ingredients whose wording is unchanged, including reworded ingredients that contain commas.
- No special rule for fully refined soya oil: it is tagged by the keyword dictionary like anything else and can be untagged by hand. "Soyabean" is deliberately not a keyword until a rule is decided.
- “Where used” panel: every menu item, outlet and piece of equipment that uses this stock item.
- Saving a stock item always saves straight away; there is no confirm step that could be missed. When the stock item is used by live menu items or by any outlet's equipment (as a cooking medium or cooked on it), the page shown after saving lists what changed for allergens: the stock item's own allergens and every menu item whose allergens changed, with the outlets where they changed (“Chicken fillet burger at Jukebox Diner, The Mariner: now contains Sesame”), or "No allergens changed." It shows once, straight after the save, next to the reprint prompt.
- The stock item page shows the outlets that use it whose documents have changed since last printed, with one button that prints them (see Printing).
- “Last checked” date with a filter for stock items not checked in the last N months, so supplier spec reviews do not slip.
- Review spec checks: steps through active stock items not checked for 12 months (never-checked first, then oldest), one at a time, showing the supplier's phone, email and website, the product code, the ingredients with allergens in bold, contains and may contain, and where it's used. "Still correct" sets last checked to today and changes nothing else. "It's changed: update it" opens the stock item and returns to the review after saving. "Skip for now" moves on without changing anything. Linked from the stock list and from the dashboard.

**Menu items**

- List, create, edit, archive and restore menu items.
- Pick stock items with a search-select per row; a greyed spare row is always ready for the next one, and rows can be removed.
- A stock item that doesn't exist yet can be created from a row's search ("New stock item"): a pop-up takes a name and the ingredient list, tags allergens from the keyword dictionary, sets last checked to today, and picks the new item. It reports what it tagged and links to the stock item to check the tags and add the supplier and may-contain. Names must not match an active stock item.
- Saving says how the base allergens changed, for example "Saved Burger. It now contains Milk."
- The page shows the outlets serving it whose documents changed since last printed, with a button to print them.
- The edit page shows the combined ingredient list, base allergens and a per-outlet breakdown (updated on save).
- Duplicate a menu item to make a variant quickly.
- “Where used” panel listing outlets.

**Outlets**

- List, create, edit, archive and restore outlets.
- The outlet page shows one section at a time: Allergen matrix (the default), Menu, Equipment and Details, with counts on the Menu and Equipment tabs. The section is kept in the address (`#menu`), so links, saving and the back button return to it. Without JavaScript every section shows.
- The outlet's menu is a list grouped by category, each row with its allergens, an Edit link and Remove. Items are added with a search-select. (Copying a menu or equipment from another outlet is hidden for now; the route remains so it can be brought back.)
- A menu item that doesn't exist yet can be created from the menu search ("Create a new menu item"): the new menu item form opens with the name filled in, and saving adds it to this outlet and returns to the outlet's menu.
- The live allergen matrix; hovering a mark explains it. On narrow screens the menu item column stays in place while the matrix scrolls sideways.
- Manage the outlet’s bulk cooking equipment, its cooking medium and the stock items cooked in each. Each piece of equipment is a one-line summary (type, cooking medium, what it cooks) that opens to edit; ticked stock items are listed first, and long lists have a filter.
- Archive is in the Details section, away from the print buttons.
- Optional outlet allergen statement, printed under the company statement.
- Group menu items by category on the outlet’s documents.
- Buttons to print both documents as one PDF, or each document on its own.
- When the outlet's documents have changed since last printed, a prompt with a button to print them.

**Suppliers**

- List with search, create and edit suppliers; each shows the stock items it supplies.

**Dashboard**

- For admins, three cards for the three jobs, labelled rather than explained, each with a search-select that goes straight to the record:
  - Stock items: "Find a stock item", and a New stock item link.
  - Outlet menus: "Find an outlet", opening its Menu section, and a New menu item link.
  - Print: "Print N changed outlets" (one PDF of every outlet changed since last printed; the names show on hover) or "All up to date"; "Reprint an outlet", which opens that outlet's page; and a link to all outlets.
- "Needs attention", showing only rows with something in them: stock items mentioning an allergen keyword that isn't tagged; stock items with no ingredients; stock not checked against the supplier spec for a year (linking to Review spec checks); outlets with nothing on the menu. Each links to a filtered list.
- Recent changes (last 8, local time) linking to the records. No welcome text or other clutter.
- "Latest FSA allergy alerts", for admins and viewers: the three newest Food Standards Agency allergy alerts (type AA), each with its date and allergens and linking to the alert on food.gov.uk. The browser fetches them straight from the FSA's public API (`data.food.gov.uk/food-alerts`), which allows any origin. The server never calls it and stores nothing. Results are cached in the browser session for 30 minutes. If the API can't be reached, the panel says so and the rest of the dashboard is unaffected.

**Printing**

- Each outlet's documents carry a content reference (a fingerprint of everything they show). An outlet needs reprinting when its reference differs from the one last printed by an admin, or it has never been printed. Outlets with nothing on the menu have nothing to print.
- Print page: how many outlets need reprinting, with their names, and "Print changed outlets", which opens one PDF holding each outlet's allergen matrix followed by its ingredients document, or "Download as ZIP" of separate PDFs. Then every outlet with its status (Up to date, Needs reprinting, Never printed, Nothing on the menu), its current and last printed reference, and links to print both documents or either one. "Print all" and "Download all as ZIP" cover every outlet.
- Reprint prompt: after a change, the stock item, menu item and outlet pages list the affected outlets that need reprinting with a "Print them now" button (one combined PDF in a new tab). Opening the PDF records the print, so the prompt clears.
- Every way of opening a document as an admin counts as printing it and is logged. A combined PDF logs each document in it.

**Users**

- List (active / archived / all), create (name, email, initial password of at least 10 characters), edit name and email, set a new password, archive and restore.
- Archived users cannot log in and are signed out on their next request. You cannot archive yourself.
- Each user links to changes made to them and changes made by them.
- Users have a role: **Admin** or **View only**. New users default to View only. Role changes are logged. You cannot change your own role, so there is always at least one active admin.
- View-only users can open the dashboard, the stock, menu item, supplier and outlet lists and records, and outlet PDFs, and can change their own password. Every other request is refused with a "view-only access" page: any form submission, the new-record pages, printing, the audit log, users, settings and keywords. The check is central and denies by default, so a new form is admin-only unless it is explicitly allowed.
- Viewers see the same screens read-only: form fields are greyed out, and there are no Save, New, Archive, Duplicate, Add to menu, Remove or Copy controls and no History links. An outlet's equipment is shown as text (type, cooking medium, what else it cooks). Their dashboard has a search for outlets and lists every outlet with links to its matrix and ingredients PDFs, in place of the jobs, "Needs attention" and "Recent changes". On phones they see only the allergens ticked on each ingredient.
- A viewer opening an outlet PDF is not a print: it isn't logged and doesn't clear "changed since last print", which tracks what admins have printed for the outlets.

**Admin**

- Log in and out; change your own password.
- Settings: company name, logo upload, brand colour and the company-wide allergen statement (seeded with a sample). Changes apply to every outlet’s next printout.
- Allergen keyword dictionary editor.
- First admin account created from the `.env` file on first start. `flask create-admin` creates an admin or resets a password (restoring an archived account and making it an admin), as the way back in if nobody can log in.
- A seed command loads made-up sample data (suppliers, stock items, menu items, outlets, fryers) for development and demos.

**Phones and tablets**

- Not mobile-first, but nothing should be janky. Below 1080px the nav collapses behind a Menu button and the search box sits full width under the top bar; sidebars, form grids and the dashboard's job cards stack; wide tables (audit, matrix) scroll sideways inside the page rather than widening it; form fields are 16px so iOS doesn't zoom on focus.
- Below 640px, the stock, menu item, outlet and supplier lists show as cards with labelled fields, and the extra filters fold behind a Filters button (shown open, with a count, when any is in use).
- Below 640px, the tag grid shows one card per ingredient with its ticked allergens as red chips; "Change tags" shows every allergen to tick or untick. The matrix keeps its first column in place when scrolled sideways.
- Save stays in view at the bottom of the screen on the long stock item and menu item forms.

## Printed documents

Each outlet gets two A4 PDFs, generated on demand from live data. Both carry the outlet name, a generated-on date and time, and a short document reference so staff can tell which printout is current.

**Menu ingredients document (portrait)**

- Header with company logo, name and brand colour, and the outlet name.
- One entry per menu item, grouped by category.
- Each entry: menu item name (in the brand colour, not bold), then each stock component on its own indented line with its ingredients in brackets (hanging indent when it wraps), so staff can point at one component. Only allergen ingredients are bold. A cooked stock item is followed by "fried in …" or "cooked in …" and the medium's ingredients. Then a line “Contains: …” and a separate line “May contain: …”.
- The company allergen statement, followed by the outlet statement when one is set.

**Allergen matrix (landscape)**

- Rows are the outlet’s menu items, grouped by category. Columns are the 14 allergens.
- Each cell is one of three states, distinguished by both symbol and colour so they still read on a black-and-white printer and for colour-blind readers. The colours are fixed and do not follow the company brand colour. The same colours are used on screen.

| State | Mark | Colour |
| --- | --- | --- |
| Contains | ✔ tick (white) | Red fill (#c62828) |
| May contain | △ triangle (dark) | Amber fill (#ffc94d) |
| Neither | Blank | None |

- A key explaining the marks on every page; header row repeats on each page.
- Company logo and outlet name in the header; company and outlet statements at the foot.

Documents are rendered from HTML templates with WeasyPrint, so layout changes are plain HTML and CSS.

## Audit log

Every create, edit, archive, restore and menu change is recorded in the same database transaction as the change itself, so the log can never miss an edit. There is no sign-off step; changes take effect immediately.

- Each entry stores who, when, what kind of record, which record, the action, and the before and after values of the changed fields.
- Log in, log out and failed log-in attempts are recorded too.
- User changes are logged; password changes show as "password: (changed)" and hashes are never written to the log.
- Every PDF generation is recorded with its outlet and document reference, so you can tell which version was printed when.
- Log screen: filter by date range, record type, record and action. Each record’s edit page links to its own history.
- The log is append-only in the app: no screen edits or deletes entries.
- Entries are kept indefinitely. At this scale (a few thousand changes a year) storage is not a concern.

## Tech stack and deployment

One Docker image, built by GitHub Actions and published to GitHub Container Registry, runs the whole app. The only state is a SQLite file on a mounted volume.

| Layer | Choice | Why |
| --- | --- | --- |
| Language and framework | Python, Flask | Small, familiar, full control over screens |
| App server | gunicorn, threaded workers (2 × 32 threads by default) | Browsers hold idle keep-alive connections; threads stop those blocking real requests |
| Database | SQLite in WAL mode on a Docker volume | One admin, light load; WAL lets gunicorn workers read while one writes |
| ORM and migrations | SQLAlchemy, Alembic (via Flask-Migrate) | Schema upgrades run safely on start-up against the existing volume; keeps a later move to Postgres open |
| Pages | Jinja templates, plain CSS and a little vanilla JavaScript (`static/combo.js` search-select) | No JavaScript build step; one container |
| Reading label photos | Tesseract.js in the browser, and libheif-js for HEIC, their files downloaded at image build time by `scripts/fetch_ocr.py` (pinned, hash-checked) | Free, works offline, photos never leave the device |
| Auth | Flask-Login, hashed password, CSRF protection; roles checked in one `before_request` hook | Admin and view-only roles, deny by default; room for more roles later |
| PDFs | WeasyPrint | Documents designed in HTML and CSS |
| HTTPS | Optional: an existing reverse proxy, or Caddy | Automatic certificates; the app itself speaks plain HTTP inside the network |
| Backups | SQLite backup before every start (before migrations) and nightly, into `DATA_PATH/backups`, kept for `BACKUP_KEEP_DAYS` | The database is the only copy of the allergen data |
| CI/CD | GitHub Actions: tests on every push and PR, then build and push the image | Deploy anywhere that runs Docker |

**Repository hygiene (public repo)**

- No secrets, real stock data or database files in git. Configuration comes from environment variables; an `.env.example` documents them.
- Made-up sample data for local development, tests and demos: nine outlets at a seaside leisure park, with shared fryers, ovens and griddles that show the may-contain rules.

**Deploying an update**

1. Every push to `main`: Actions runs the tests and publishes `ghcr.io/mejakep/allergeneo:dev` and `:dev-<short commit>`.
2. Every release tag such as `v1.2.0`: Actions publishes `:1.2.0`, `:1.2` and `:latest`, and attaches `docker-compose.yml` and `example.env` to the GitHub release.
3. First deployment (for example a VM running Portainer): download both files, fill in `example.env`, rename it `.env`, and start it as a Portainer stack or with `docker compose up -d`.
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
| BACKUP\_HOUR | 3 | Local hour of the nightly backup |
| GUNICORN\_WORKERS, GUNICORN\_THREADS, GUNICORN\_TIMEOUT | 2, 32, 300 | App server tuning; the defaults suit this scale |

**Testing**

- Unit tests for allergen roll-up (contains beats may contain, equipment effects, archived items), ingredient splitting, keyword matching and reading label text.
- Screen tests through the Flask test client, including the audit log and users.
- Tests that render each PDF from sample data.
- Migration tests that upgrade a populated database from the first revision and check no rows are lost.
- pytest, run in CI on every push and PR.

## Future ideas

These are out of scope for v1, but the data model is shaped so none of them needs a rewrite.

- **Customer-facing view.** A public, read-only page per outlet (reachable by QR code on the printed sheets) showing the same ingredient and allergen data, with filters such as “show me dishes without milk”.
- **More roles.** Outlet managers who can view and print their own outlet’s documents, or editors who change stock but not outlets.
- **Sub-recipes.** A prepared component (a house sauce, a batter) used as an ingredient of other menu items.
- **Spreadsheet import.** Loading existing stock and menu data from CSV or Excel at launch.
- **Supplier spec uploads.** Attaching the supplier’s PDF spec sheet to each stock item.

## Open questions

- A rule for fully refined soya oil (currently none; tag by hand).
- Whether "not suitable for nut allergy sufferers" should tick may contain when pasted. Currently it doesn't.
- Spreadsheet import of existing data is deferred to after launch (see Future ideas).
