-- Run once in the SQL Editor for the payments Supabase project.
-- Source payment screenshot/reference fields and suggestions_query are
-- deliberately not mirrored into verified_teams.

ALTER TABLE public.verified_teams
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
  ADD COLUMN IF NOT EXISTS payment_confirmation_email_sent boolean NOT NULL DEFAULT false;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM public.verified_teams
    GROUP BY registration_id
    HAVING count(*) > 1
  ) THEN
    RAISE EXCEPTION 'verified_teams contains duplicate registration_id values; resolve duplicates before adding the unique index';
  END IF;
END;
$$;

CREATE UNIQUE INDEX IF NOT EXISTS verified_teams_registration_id_uidx
  ON public.verified_teams (registration_id);

ALTER TABLE public.verified_teams
  DROP CONSTRAINT IF EXISTS verified_teams_payment_status_check;

ALTER TABLE public.verified_teams
  ADD CONSTRAINT verified_teams_payment_status_check
  CHECK (payment_status IN ('VERIFIED', 'CANCELLED', 'TRUE', 'FALSE'));
