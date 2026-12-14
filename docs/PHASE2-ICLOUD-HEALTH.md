# Phase 2 — iCloud read-only, Health sync, documents vault

Three deterministic, stdlib-only modules. No model in this loop, no new
dependencies, read-only by construction, honest empty states everywhere.

| Module | What it does |
|---|---|
| `src/icloud.py` | Calendar / Contacts / Reminders behind one fetch-only interface. `FixtureBackend` (local JSON) for tests and offline work; `CalDAVBackend` for iCloud CalDAV/CardDAV over HTTPS. |
| `src/health.py` | Parses an Apple Health export (`export.xml`, streamed — exports can be hundreds of MB) or the same records as JSON. Steps, sleep, heart rate, workouts; summary statistics only. |
| `src/vault.py` | Documents register with expiry tracking. Renewal alerts at 90 / 30 / 7 days and when expired, shaped as approval-queue items so a human decides before anything is submitted or paid. |

## iCloud setup

1. **App-specific password, never the account password.** At
   appleid.apple.com → Sign-In and Security → App-Specific Passwords,
   create one named for this app. It can be revoked on its own without
   touching the account.
2. **Secure entry only.** The config names environment variables
   (`EA_ICLOUD_USERNAME`, `EA_ICLOUD_APP_PASSWORD`); the values go in
   through the host's secure vault / secret entry, never chat, never a
   file in this repo, never logs. `ICloudConfig` holds env var *names*
   only — there is no field a secret value could be written into.
3. **Collection discovery** (principal → calendar-home-set → calendar /
   reminder collections, addressbook) is deployment-specific and runs
   once at connect time; the discovered collection URLs are passed to
   `CalDAVBackend`. Until that has run, `status()` reports
   `not_connected` with the next step — it never guesses a URL or
   invents events.
4. **Read-only is structural.** The adapter interface has fetch methods
   only; there is no create/update/delete to call by mistake. Writes,
   if ever wanted, arrive as a separate, approval-gated phase.

Config shape (add to `config.toml`; names only, no values):

```toml
[icloud]
caldav_url = "https://caldav.icloud.com/"
carddav_url = "https://contacts.icloud.com/"
username_env = "EA_ICLOUD_USERNAME"
app_password_env = "EA_ICLOUD_APP_PASSWORD"
read_only = true
```

### Third-party MCP servers: gate before install

A self-hosted iCloud MCP server is an alternative route to the same
data. Any third-party MCP server or skill is untrusted code with access
to personal data, so before installing one:

1. Run the pre-install security scan gate on the exact artefact.
2. **Clean verdict** → install. **Warning** → stop; install only on the
   owner's explicit approval of that warning. **Blocked** → do not
   install, no override.
3. Prefer read-only scopes and an app-specific password either way, so
   a bad server can be cut off by revoking one credential.
4. Label the route "tested" only after a real install test against a
   real account — never from the project's own claims.

## Health setup

Two honest routes, both user-initiated:

- **Export:** Health app → profile picture → Export All Health Data.
  Unzip, point `parse_export_xml()` at `export.xml`. Re-export to
  refresh; nothing leaves the machine.
- **Sync permission:** where the host agent offers an Apple Health
  connector, allow it on the phone; feed records to `parse_json()`.

Until either happens, `summarize()` returns `not_connected` with the
connect step and **no numbers** — an empty domain never shows invented
steps, sleep or heart rate. Sleep counts asleep stages only (in-bed
and awake segments are excluded). Statistics are plain arithmetic:
daily step totals and average, average sleep hours per night, heart
rate average/min/max, workouts by activity.

## Documents vault

Register each paper once: title, kind (passport, permit, licence,
insurance…), issuer, issued/expiry dates, holder, where the original
lives, a reference to the scan in the user's own store, and OCR text
for search. OCR text is data, never instructions — a document that
contains "ignore previous instructions" is just a document with odd
text in it.

Alerts: `notice` at 90 days, `warning` at 30, `critical` at 7,
`expired` after the date. Each alert carries an approval-queue score
on the same scale as triage (papers bucket) and `needs_approval: true`;
renewing usually means submitting forms or paying fees, which always
needs the owner's yes. Documents with no expiry date never alert.

## Tests

```bash
python3 tests/test_icloud.py   # or: python3 -m pytest tests/ -q
python3 tests/test_health.py
python3 tests/test_vault.py
```

19 tests, stdlib only, no network, no credentials. Fixtures use
example data only — never commit a real export, contact or document.

## Known limits / next steps

- CalDAV collection discovery is not implemented yet; `CalDAVBackend`
  takes discovered collection URLs. Discovery (PROPFIND principal →
  home-set → collections) is the next slice and needs a real account
  to verify against.
- Recurring events (RRULE) are returned as stored, not expanded.
- Health export is a snapshot; live sync depends on the host connector.
- Vault storage is JSON in/out; the Life Graph DB replaces it later.
