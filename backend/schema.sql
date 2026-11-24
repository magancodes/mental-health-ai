-- Karma AI — profiles + RLS. Applied against the Supabase Postgres URI.

create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  role text not null check (role in ('patient', 'clinician', 'nurse', 'admin')),
  name text,
  email text,
  clinic text,
  reg_no text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.profiles add column if not exists clinician_id text;

create index if not exists profiles_role_idx on public.profiles (role);
create index if not exists profiles_clinician_idx on public.profiles (clinician_id);

alter table public.profiles enable row level security;

drop policy if exists "profiles_select_own" on public.profiles;
create policy "profiles_select_own"
  on public.profiles for select
  using (auth.uid() = id);

drop policy if exists "profiles_insert_own" on public.profiles;
create policy "profiles_insert_own"
  on public.profiles for insert
  with check (auth.uid() = id and role = 'patient');

drop policy if exists "profiles_update_own" on public.profiles;
create policy "profiles_update_own"
  on public.profiles for update
  using (auth.uid() = id)
  with check (auth.uid() = id);

-- Block role self-escalation even if a client crafts a REST update.
-- auth.uid() is set for PostgREST/anon-key clients; null for service DB logins.
create or replace function public.profiles_preserve_role()
returns trigger
language plpgsql
as $$
begin
  if new.role is distinct from old.role and auth.uid() is not null then
    raise exception 'role cannot be changed via client update';
  end if;
  return new;
end;
$$;

drop trigger if exists profiles_preserve_role on public.profiles;
create trigger profiles_preserve_role
  before update on public.profiles
  for each row execute function public.profiles_preserve_role();

-- Patients can read clinician names so they can pick who they are seeing.
drop policy if exists "profiles_select_clinician_names" on public.profiles;
create policy "profiles_select_clinician_names"
  on public.profiles for select
  using (role = 'clinician');

-- Clinicians can see other staff names (for assignment), never patients.
drop policy if exists "profiles_select_staff" on public.profiles;
create policy "profiles_select_staff"
  on public.profiles for select
  using (
    exists (
      select 1 from public.profiles me
      where me.id = auth.uid()
        and me.role in ('clinician', 'nurse', 'admin')
    )
    and role in ('clinician', 'nurse', 'admin')
  );

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  -- Always patient on signup. Staff roles are granted only by operators.
  insert into public.profiles (id, role, name, email)
  values (
    new.id,
    'patient',
    coalesce(
      new.raw_user_meta_data->>'name',
      new.raw_user_meta_data->>'full_name',
      split_part(new.email, '@', 1)
    ),
    new.email
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------------------
-- Intakes, per-patient memory, sign-off. Text ids so demo users and
-- Supabase auth UUIDs both fit. The FastAPI backend uses the Postgres URI
-- (bypasses RLS); policies still protect direct client access.
-- ---------------------------------------------------------------------------

create table if not exists public.intakes (
  id text primary key,
  patient_id text,
  clinician_id text,
  patient_name text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  language text,
  complete boolean not null default false,
  dropped boolean not null default false,
  answers jsonb not null default '{}'::jsonb,
  safety_flags jsonb not null default '[]'::jsonb,
  note text,
  coverage real,
  answered_count int not null default 0,
  recent_utterances jsonb not null default '[]'::jsonb,
  covered_gates jsonb not null default '[]'::jsonb,
  left_gates jsonb not null default '[]'::jsonb,
  clinician_meta jsonb not null default '{}'::jsonb,
  transcript jsonb not null default '[]'::jsonb
);

alter table public.intakes add column if not exists transcript jsonb not null default '[]'::jsonb;

create index if not exists intakes_patient_idx on public.intakes (patient_id);
create index if not exists intakes_clinician_idx on public.intakes (clinician_id);
create index if not exists intakes_dropped_idx on public.intakes (dropped);

create table if not exists public.patient_memory (
  patient_id text primary key,
  clinician_id text,
  patient_name text,
  last_note text,
  not_asked jsonb not null default '[]'::jsonb,
  follow_ups jsonb not null default '[]'::jsonb,
  last_quotes jsonb not null default '[]'::jsonb,
  known_answers jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.sign_offs (
  session_id text primary key,
  clinician_id text not null,
  clinician_name text,
  decision text not null,
  comment text,
  checklist jsonb not null default '[]'::jsonb,
  signed_at timestamptz not null default now()
);

alter table public.intakes enable row level security;
alter table public.patient_memory enable row level security;
alter table public.sign_offs enable row level security;

drop policy if exists "intakes_select_own" on public.intakes;
create policy "intakes_select_own"
  on public.intakes for select
  using (
    dropped = false
    and (
      patient_id = auth.uid()::text
      or clinician_id = auth.uid()::text
      or exists (
        select 1 from public.profiles me
        where me.id = auth.uid()
          and me.role in ('nurse', 'admin')
      )
    )
  );

drop policy if exists "memory_select_own" on public.patient_memory;
create policy "memory_select_own"
  on public.patient_memory for select
  using (
    patient_id = auth.uid()::text
    or clinician_id = auth.uid()::text
    or exists (
      select 1 from public.profiles me
      where me.id = auth.uid()
        and me.role in ('nurse', 'admin')
    )
  );

drop policy if exists "signoffs_select_staff" on public.sign_offs;
create policy "signoffs_select_staff"
  on public.sign_offs for select
  using (
    clinician_id = auth.uid()::text
    or exists (
      select 1 from public.profiles me
      where me.id = auth.uid()
        and me.role in ('clinician', 'nurse', 'admin')
    )
  );
