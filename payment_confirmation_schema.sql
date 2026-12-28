-- Run once in the SQL Editor for the payments Supabase project.
-- This creates the new January destination table without changing or deleting
-- the existing verified_teams table or any of its rows/columns.
-- Source payment screenshot/reference fields and suggestions_query are
-- deliberately not mirrored into verified_teams_9jan.

CREATE TABLE IF NOT EXISTS public.verified_teams_9jan
  (LIKE public.verified_teams INCLUDING DEFAULTS INCLUDING CONSTRAINTS);

ALTER TABLE public.verified_teams_9jan
  ADD COLUMN IF NOT EXISTS college text,
  ADD COLUMN IF NOT EXISTS created_at timestamptz,
  ADD COLUMN IF NOT EXISTS department text,
  ADD COLUMN IF NOT EXISTS email text,
  ADD COLUMN IF NOT EXISTS event_name text,
  ADD COLUMN IF NOT EXISTS expectations text,
  ADD COLUMN IF NOT EXISTS "Expectations" text,
  ADD COLUMN IF NOT EXISTS full_name text,
  ADD COLUMN IF NOT EXISTS m1_alt_phone text,
  ADD COLUMN IF NOT EXISTS m1_college text,
  ADD COLUMN IF NOT EXISTS m1_department text,
  ADD COLUMN IF NOT EXISTS m1_email text,
  ADD COLUMN IF NOT EXISTS m1_food_preference text,
  ADD COLUMN IF NOT EXISTS m1_name text,
  ADD COLUMN IF NOT EXISTS m1_whatsapp text,
  ADD COLUMN IF NOT EXISTS m1_year text,
  ADD COLUMN IF NOT EXISTS m2_alt_phone text,
  ADD COLUMN IF NOT EXISTS m2_college text,
  ADD COLUMN IF NOT EXISTS m2_department text,
  ADD COLUMN IF NOT EXISTS m2_email text,
  ADD COLUMN IF NOT EXISTS m2_food_preference text,
  ADD COLUMN IF NOT EXISTS m2_name text,
  ADD COLUMN IF NOT EXISTS m2_whatsapp text,
  ADD COLUMN IF NOT EXISTS m2_year text,
  ADD COLUMN IF NOT EXISTS payment_amount numeric,
  ADD COLUMN IF NOT EXISTS phone text,
  ADD COLUMN IF NOT EXISTS registration_type text,
  ADD COLUMN IF NOT EXISTS team_name text,
  ADD COLUMN IF NOT EXISTS verification_status boolean,
  ADD COLUMN IF NOT EXISTS year_of_study text,
  ADD COLUMN IF NOT EXISTS payment_confirmation_email_sent boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS moved_from_table text,
  ADD COLUMN IF NOT EXISTS moved_from_verified_teams_at timestamptz;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM public.verified_teams_9jan
    GROUP BY registration_id
    HAVING count(*) > 1
  ) THEN
    RAISE EXCEPTION 'verified_teams_9jan contains duplicate registration_id values; resolve duplicates before adding the unique index';
  END IF;
END;
$$;

CREATE UNIQUE INDEX IF NOT EXISTS verified_teams_9jan_registration_id_uidx
  ON public.verified_teams_9jan (registration_id);

ALTER TABLE public.verified_teams_9jan
  DROP CONSTRAINT IF EXISTS verified_teams_9jan_payment_status_check;

ALTER TABLE public.verified_teams_9jan
  ADD CONSTRAINT verified_teams_9jan_payment_status_check
  CHECK (payment_status IN ('VERIFIED', 'CANCELLED', 'TRUE', 'FALSE', 'PENDING'));

-- The app reads and upserts the January table. It does not receive broad
-- DELETE access on the old table; deletion is restricted to the RPC below.
GRANT SELECT, INSERT, UPDATE ON TABLE public.verified_teams_9jan TO service_role;

-- Delete only the exact verified_teams row requested by the move action.
-- This avoids granting broad DELETE access on the old table.
CREATE OR REPLACE FUNCTION public.delete_verified_team_for_slot_move(
  p_registration_id text
)
RETURNS SETOF public.verified_teams
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
  DELETE FROM public.verified_teams
  WHERE registration_id = p_registration_id
    AND payment_status IN ('TRUE', 'VERIFIED')
  RETURNING *;
$$;

REVOKE ALL ON FUNCTION public.delete_verified_team_for_slot_move(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.delete_verified_team_for_slot_move(text) TO service_role;
