-- MLB person bio: height display string and weight in pounds.

alter table public.players
  add column if not exists height text,
  add column if not exists weight_pounds integer;
