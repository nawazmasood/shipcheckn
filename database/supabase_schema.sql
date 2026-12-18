-- Run once in the Supabase dashboard: SQL Editor -> New query -> paste -> Run.
create table if not exists public.scans (
  scan_id       text primary key,
  target_url    text not null,
  created_at    timestamptz not null,
  scan_status   text not null,
  overall_score double precision,
  verdict       text,
  report        jsonb not null
);
create index if not exists scans_url_created_idx on public.scans (target_url, created_at desc);

-- Row Level Security on with NO policies: only the server-side service_role key can read/write.
alter table public.scans enable row level security;

-- Public bucket for screenshots (anyone with a file URL can view that image).
insert into storage.buckets (id, name, public) values ('screenshots', 'screenshots', true)
on conflict (id) do nothing;
