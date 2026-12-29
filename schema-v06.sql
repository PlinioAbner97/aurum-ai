create table if not exists public.aurum_memory (
 id integer primary key check (id=1),
 payload jsonb not null default '{}'::jsonb
);
alter table public.aurum_memory enable row level security;
revoke all on public.aurum_memory from anon, authenticated;
grant select, update on public.aurum_memory to service_role;
insert into public.aurum_memory(id) values (1) on conflict do nothing;
