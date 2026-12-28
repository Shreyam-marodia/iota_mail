-- Review this script and run it in the payments Supabase project's SQL Editor.
-- It adds the slot and slot-change tracking columns without deleting rows or
-- dropping columns.

ALTER TABLE public.verified_teams
  ADD COLUMN IF NOT EXISTS slot_date date;

ALTER TABLE public.verified_teams_9jan
  ADD COLUMN IF NOT EXISTS slot_date date,
  ADD COLUMN IF NOT EXISTS slot_change_email_sent boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS slot_change_email_m1_sent boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS slot_change_email_m2_sent boolean NOT NULL DEFAULT false;

GRANT SELECT ON TABLE public.verified_teams TO service_role;
GRANT SELECT, INSERT, UPDATE ON TABLE public.verified_teams_9jan TO service_role;

-- Verification query: this reports the actual PostgreSQL type and values that
-- still need review. It intentionally performs no data updates.
SELECT table_name, column_name, data_type, udt_name, is_nullable, column_default
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('verified_teams', 'verified_teams_9jan')
  AND column_name IN ('slot_date', 'slot_change_email_sent',
                      'slot_change_email_m1_sent', 'slot_change_email_m2_sent')
ORDER BY table_name, column_name;

SELECT 'verified_teams' AS table_name, registration_id, m1_name, m2_name, slot_date
FROM public.verified_teams
WHERE slot_date IS NULL
ORDER BY registration_id;

SELECT 'verified_teams_9jan' AS table_name, registration_id, m1_name, m2_name, slot_date
FROM public.verified_teams_9jan
WHERE slot_date IS NULL
ORDER BY registration_id;
