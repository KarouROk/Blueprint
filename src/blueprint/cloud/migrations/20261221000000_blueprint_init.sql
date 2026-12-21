-- Blueprint: hosted workspaces.
--
-- Only the Blueprint server talks to these tables, over a direct or pooled
-- Postgres connection. Row level security is enabled with no policies, so the
-- public Supabase APIs (PostgREST with the anon or authenticated role) can read
-- or change nothing here. User ids come from Supabase Auth (auth.users.id) but
-- are not foreign keys, so the schema also runs on plain Postgres for tests.

create table if not exists organizations (
    id uuid primary key default gen_random_uuid(),
    name text not null check (length(name) between 1 and 120),
    personal boolean not null default false,
    plan text not null default 'free' check (plan in ('free', 'team', 'enterprise')),
    stripe_customer_id text unique,
    stripe_subscription_id text,
    subscription_status text,
    created_at timestamptz not null default now()
);

create table if not exists memberships (
    org_id uuid not null references organizations (id) on delete cascade,
    user_id uuid not null,
    email text not null default '',
    role text not null check (role in ('owner', 'admin', 'member')),
    created_at timestamptz not null default now(),
    primary key (org_id, user_id)
);

create index if not exists memberships_user_idx on memberships (user_id);

create table if not exists invitations (
    token text primary key,
    org_id uuid not null references organizations (id) on delete cascade,
    email text not null,
    role text not null check (role in ('admin', 'member')),
    invited_by uuid not null,
    created_at timestamptz not null default now(),
    accepted_by uuid,
    accepted_at timestamptz
);

create index if not exists invitations_org_idx on invitations (org_id);

create table if not exists specs (
    org_id uuid not null references organizations (id) on delete cascade,
    id text not null check (id ~ '^[a-z][a-z0-9_]{0,63}$'),
    body jsonb not null,
    updated_at timestamptz not null default now(),
    updated_by uuid,
    primary key (org_id, id)
);

-- Every saved version, for history and change review.
create table if not exists spec_versions (
    version_id bigint generated always as identity primary key,
    org_id uuid not null references organizations (id) on delete cascade,
    spec_id text not null,
    body jsonb,
    deleted boolean not null default false,
    created_at timestamptz not null default now(),
    created_by uuid
);

create index if not exists spec_versions_spec_idx on spec_versions (org_id, spec_id, version_id desc);

create table if not exists waitlist (
    email text primary key,
    company text not null default '',
    role text not null default 'other',
    use_case text not null default '',
    created_at timestamptz not null default now()
);

alter table organizations enable row level security;
alter table memberships enable row level security;
alter table invitations enable row level security;
alter table specs enable row level security;
alter table spec_versions enable row level security;
alter table waitlist enable row level security;
