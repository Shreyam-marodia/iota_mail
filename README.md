# IoTA participant query dashboard

A local dashboard for viewing non-empty `suggestions_query` values in
`public.innovatia_2026_registrations` and sending a reply to either team member.
It also generates payment confirmations for both team members and mirrors
registration details to `verified_teams_9jan` in a second Supabase project when
you explicitly move a team from the older `verified_teams` (16 January) list.

## Configure

Put these values in a local `.env` file beside `app.py`:

- `SUPABASE_URL`: project URL, such as `https://your-project.supabase.co`
- `SUPABASE_KEY`: a key with read access to the registrations table. Prefer an
  anon/publishable key with SELECT and UPDATE permission for the two email-status
  columns. Keep all keys server-side; never put a service-role key in the HTML or
  expose this local server publicly.
- `PAYMENTS_SUPABASE_URL` and `PAYMENTS_SUPABASE_KEY`: the second project URL
  and a server-only key with read/write access to `public.verified_teams_9jan`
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

The dashboard does not automatically copy approved registrations. In the
Payments tab, use “Move to Jan 9 + send” on a 16 January team. The original
`verified_teams` row is preserved, the team is inserted or updated in
`verified_teams_9jan`, and confirmation emails are sent to the selected team
members.

No third-party Python packages are required.

For Render, use `python app.py` as the start command and set `HOST` to
`0.0.0.0`; Render supplies the `PORT` environment variable. This dashboard has
no application-level authentication. Do not expose it publicly until access
protection is in place.

The standalone `send)mail.py` sender also reads its SMTP credentials from the
environment. It additionally expects `RECIPIENT_EMAIL`, `QUERY_TEXT`, and
`REPLY_TEXT`; `PARTICIPANT_NAME` and `EVENT_NAME` are optional.
