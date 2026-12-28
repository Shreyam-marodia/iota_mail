# IoTA participant query dashboard

A local dashboard for viewing non-empty `suggestions_query` values in
`public.innovatia_2026_registrations`, replying to team members, and managing
separate 16 January and 9 January verified-registration lists.

## Configure

Put these values in a local `.env` file beside `app.py`:

- `SUPABASE_URL`: project URL, such as `https://your-project.supabase.co`
- `SUPABASE_KEY`: a key with read access to the registrations table. Prefer an
  anon/publishable key with SELECT and UPDATE permission for the two email-status
  columns. Keep all keys server-side; never put a service-role key in the HTML or
  expose this local server publicly.
- `PAYMENTS_SUPABASE_URL` and `PAYMENTS_SUPABASE_KEY`: the verified-team
  project URL and a server-only key with access to both
  `public.verified_teams` and `public.verified_teams_9jan`, plus the restricted
  move-deletion RPC
- `SMTP_HOST`: defaults to `smtp.zoho.in`
- `SMTP_PORT`: defaults to `465`
- `SENDER_EMAIL` and `SMTP_PASSWORD`: Zoho SMTP account credentials
- `HOST`: optional; defaults to `127.0.0.1`. Set to `0.0.0.0` when deploying
  to Render so the service is reachable on its network interface.
- `PORT`: optional; defaults to `8000`

The app reads `.env` at startup; already-set process environment variables take
precedence. `.env.example` contains placeholders only. Keep real credentials in
`.env`, which is excluded from source control.

Start the dashboard:

```powershell
python app.py
```

Open `http://127.0.0.1:8000`. The API binds to localhost only. Ensure Supabase
RLS permits the selected keys to access the required columns. Before sending
payment confirmations, run
[`payment_confirmation_schema.sql`](./payment_confirmation_schema.sql) in the
second project's Supabase SQL Editor. It creates `verified_teams_9jan` from the
existing table structure and extends it with the
registration fields, move-tracking columns, and a Boolean
`payment_confirmation_email_sent` flag, and
adds a unique registration ID index to prevent duplicate mirror rows. It also
preserves the existing `VERIFIED`/`CANCELLED` payment statuses while allowing
the dashboard's `FALSE`/`TRUE` states.

The slot-change action sends separate HTML emails to both team members. After
both emails succeed, it sets target `payment_status` to the text value `TRUE`,
sets `verified_at`, marks `payment_confirmation_email_sent`, and removes the
exact moved row from the old `verified_teams` table through a restricted RPC.
A successful query reply
sets `query_email_sent` only on the original registration row; query replies do
not access the second project. The original registrations table must have
`query_email_sent` and `payment_confirmation_email_sent` Boolean columns.
Registration syncing excludes
`suggestions_query`, the source `payment_status`, the source numeric `id`,
`payment_screenshot_url`, `transaction_id`, and `upi_ref_id`; the target table
uses its own UUID `id` and payment status.

The dashboard does not automatically copy approved registrations. Use the
`16 January registrations` tab and click `Move to Jan 9 + send` on a team. The
`9 January registrations` tab reads the new table separately and shows its own
registration and confirmation counts.

## Current four-tab and slot-date workflow

The dashboard has exactly four views:

1. `Participant queries`: non-empty `suggestions_query` rows with the existing
   reply workflow.
2. `Total registrations`: every row from
   `public.innovatia_2026_registrations`.
3. `9 January registrations`: verified rows from `verified_teams_9jan` whose
   `slot_date` is `2027-01-09` and whose slot-change email is complete.
4. `16 January registrations`: verified rows from `verified_teams` whose
   `slot_date` is `2027-01-16`, with the `Move to Jan 9` action.

The main project's `slot_date` is a PostgreSQL `date`; Supabase returns its
values in ISO format such as `2027-01-09` and `2027-01-16`. The verified-team
tables originally did not contain `slot_date`, so run the separate
`slot_date_schema.sql` script after reviewing it. The app reports and displays
registration IDs whose verified-table `slot_date` is still null.

`slot_date_schema.sql` also adds `slot_change_email_sent`,
`slot_change_email_m1_sent`, and `slot_change_email_m2_sent` to the new table.
The per-member flags make retries skip members whose emails were already
recorded as delivered. A partially moved team remains in the 16 January tab
and is excluded from the completed 9 January count until all emails succeed.

Run both `payment_confirmation_schema.sql` and `slot_date_schema.sql` in the
payments project's SQL Editor. Neither script deletes rows or drops columns.

## Detailed completed workflow

### Dashboard views

- `Participant queries` loads registrations whose `suggestions_query` is not
  empty. A reply can be sent to either member or both members, with one email
  per recipient. Only the original registration's `query_email_sent` flag is
  updated.
- `16 January registrations` reads from the existing
  `public.verified_teams` table. It is the source list for slot changes.
- `9 January registrations` reads from `public.verified_teams_9jan`. It shows
  only the rows currently stored in the new list and does not show the move
  action.

### Move and email sequence

When `Move to Jan 9 + send` is used, the server:

1. Reads the exact registration from `verified_teams`.
2. Collects both participant names and email addresses.
3. Sends the separate HTML slot-change email to both participants.
4. Inserts or updates the registration in `verified_teams_9jan`.
5. Sets the new row's payment status to `TRUE`, records `verified_at`, marks
   `payment_confirmation_email_sent`, and records the old source table.
6. Updates the original registration's payment-confirmation flag.
7. Deletes only that exact registration row from the old `verified_teams` table.

The old row is not deleted before email delivery and the new-table write have
succeeded. If any earlier step fails, the old row remains available. If the
final deletion fails, the new row and emails remain and the response reports
that the old row still needs cleanup.

### Email templates

The slot-change email is defined in `slot_date_change.html`. It is a
multipart email containing both an HTML body and a plain-text fallback. It
includes the participant name, team name, previous 16 January slot, new
9 January slot, event, registration ID, payment amount, participant names, and
the custom approval message.

The existing `payment_confirmation.html` template remains separate and is not
used for the date-change workflow.

### Counts and pagination

The API uses Supabase exact-count metadata, so the dashboard does not treat the
first 50 loaded rows as the total. Rows are still fetched in pages for speed.
Counts are table-specific: the 16 January tab counts `verified_teams`, while
the 9 January tab counts `verified_teams_9jan`. `Confirmations sent` counts
rows in the selected table whose `payment_confirmation_email_sent` value is
`true`.

The registration source table has its own independent count. It is not added
to the two verified-team counts because the lists can contain overlapping
registration IDs.

### Schema and permissions

Run `payment_confirmation_schema.sql` in the verified-team Supabase project's
SQL Editor. The script safely creates the new table if needed, adds the
move-tracking columns, creates the unique `registration_id` index, grants the
new table's required access, and creates the restricted
`delete_verified_team_for_slot_move(registration_id)` function.

The application does not receive broad `DELETE` permission on
`verified_teams`. The function deletes only the requested registration and
only when the old row has payment status `TRUE` or `VERIFIED`. The schema file
does not delete rows or columns when it is run.

### Verification

Run the test suite with:

```powershell
python -m unittest discover -s tests -v
```

No third-party Python packages are required.

For Render, use `python app.py` as the start command and set `HOST` to
`0.0.0.0`; Render supplies the `PORT` environment variable. This dashboard has
no application-level authentication. Do not expose it publicly until access
protection is in place.

The standalone `send)mail.py` sender also reads its SMTP credentials from the
environment. It additionally expects `RECIPIENT_EMAIL`, `QUERY_TEXT`, and
`REPLY_TEXT`; `PARTICIPANT_NAME` and `EVENT_NAME` are optional.
