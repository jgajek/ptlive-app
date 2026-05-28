-- Allow backend to write integration_secrets (RLS had SELECT-only policies).

drop policy if exists "integration_secrets_write" on public.integration_secrets;
create policy "integration_secrets_write" on public.integration_secrets
  for all
  using (true)
  with check (true);

grant insert, update, delete on public.integration_secrets to PUBLIC;
