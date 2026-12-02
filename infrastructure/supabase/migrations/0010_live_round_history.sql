-- Histórico imutável intrarrodada do modo Ao vivo (P03).
--
-- Preserva cada estado observado da rodada ao longo do tempo (`baseline`, `change`, `heartbeat`, `correction`) sem
-- sobrescrever `live_round_scores` nem depender do navegador dos visitantes.
--
-- Integridade:
--   - Append-only: trigger bloqueia UPDATE e DELETE em `live_round_snapshots`.
--   - `ingested_at` é sempre o relógio do servidor.
--   - `source_updated_at` permanece nulo quando a fonte não informa (nunca inventado).
--   - Idempotência garantida por `idempotency_key` único.
-- Acesso: SELECT para anon e authenticated; INSERT só para service_role.

create table if not exists public.live_round_snapshots (
  id bigint generated always as identity primary key,
  idempotency_key text not null unique,
  competition text not null default 'serie-a'
    check (competition in ('serie-a', 'la-liga', 'premier-league')),
  season int not null check (season between 2000 and 2100),
  round int not null check (round between 1 and 38),
  observation_kind text not null
    check (observation_kind in ('baseline', 'change', 'heartbeat', 'correction')),
  source text not null default 'football-data',
  source_updated_at timestamptz,
  observed_at timestamptz not null,
  ingested_at timestamptz not null default now(),
  calculated_at timestamptz,
  data_version text,
  model_version text,
  snapshot_generated_at timestamptz,
  n_simulations int check (n_simulations is null or n_simulations > 0),
  seed int,
  matches jsonb not null check (jsonb_typeof(matches) = 'array'),
  probabilities jsonb check (probabilities is null or jsonb_typeof(probabilities) = 'object'),
  state_hash text not null,
  gap_seconds int check (gap_seconds is null or gap_seconds >= 0)
);

create index if not exists live_round_snapshots_round_id_idx
  on public.live_round_snapshots (competition, season, round, id asc);

create index if not exists live_round_snapshots_round_observed_idx
  on public.live_round_snapshots (competition, season, round, observed_at asc);

create or replace function public.live_round_snapshots_touch() returns trigger
language plpgsql set search_path = public as $$
begin
  new.ingested_at := now();
  return new;
end;
$$;

drop trigger if exists live_round_snapshots_touch on public.live_round_snapshots;
create trigger live_round_snapshots_touch before insert on public.live_round_snapshots
  for each row execute function public.live_round_snapshots_touch();

create or replace function public.live_round_snapshots_immutable() returns trigger
language plpgsql set search_path = public as $$
begin
  raise exception 'live_round_snapshots é imutável (somente inserção)' using errcode = '42501';
end;
$$;

drop trigger if exists live_round_snapshots_immutable on public.live_round_snapshots;
create trigger live_round_snapshots_immutable before update or delete on public.live_round_snapshots
  for each row execute function public.live_round_snapshots_immutable();

alter table public.live_round_snapshots enable row level security;

drop policy if exists "leitura pública (histórico)" on public.live_round_snapshots;
create policy "leitura pública (histórico)" on public.live_round_snapshots
  for select to anon, authenticated using (true);

drop policy if exists "sem escrita pública (histórico insert)" on public.live_round_snapshots;
create policy "sem escrita pública (histórico insert)" on public.live_round_snapshots as restrictive
  for insert to anon, authenticated with check (false);

drop policy if exists "sem escrita pública (histórico update)" on public.live_round_snapshots;
create policy "sem escrita pública (histórico update)" on public.live_round_snapshots as restrictive
  for update to anon, authenticated using (false) with check (false);

drop policy if exists "sem escrita pública (histórico delete)" on public.live_round_snapshots;
create policy "sem escrita pública (histórico delete)" on public.live_round_snapshots as restrictive
  for delete to anon, authenticated using (false);

revoke all on public.live_round_snapshots from public, anon, authenticated;
grant select on public.live_round_snapshots to anon, authenticated;
grant select, insert on public.live_round_snapshots to service_role;
revoke all on function public.live_round_snapshots_touch() from public, anon, authenticated;
revoke all on function public.live_round_snapshots_immutable() from public, anon, authenticated;
