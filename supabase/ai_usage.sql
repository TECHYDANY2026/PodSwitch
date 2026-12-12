create table if not exists public.ai_usage (
  id bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users on delete cascade,
  task text,
  created_at timestamptz default now()
);
alter table public.ai_usage enable row level security;
create policy "own ai usage insert" on public.ai_usage for insert with check (auth.uid() = user_id);
create policy "own ai usage read" on public.ai_usage for select using (auth.uid() = user_id);
