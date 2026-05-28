-- Snapshot metrics on saved rosters (season MED PP / PP/G sums, projection totals).

alter table public.saved_rosters
  add column if not exists metrics jsonb;
