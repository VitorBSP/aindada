-- Testes da 0010_live_round_history: leitura pública, escrita restrita ao service_role e imutabilidade.
-- Dados SINTÉTICOS (temporada 2099, ids fictícios).
insert into public.live_round_snapshots (
  idempotency_key, competition, season, round, observation_kind, source,
  source_updated_at, observed_at, data_version, model_version, matches, state_hash
) values (
  '2099-serie-a-r38-baseline-test', 'serie-a', 2099, 38, 'baseline', 'snapshot',
  null, '2099-12-02T23:00:00Z', 'synthetic-v1', 'cmp-elo-ad-0.3.0',
  '[{"match_id":"2099-synthetic-a-b","status":"scheduled","home_goals":null,"away_goals":null,"minute":null}]'::jsonb,
  'hash-baseline'
);

select t.is(t.count_as('anon', null, 'select count(*) from public.live_round_snapshots where season = 2099'), 1::bigint, 'anon lê histórico intrarrodada');
select t.is(t.count_as('authenticated', t.user_id(1), 'select count(*) from public.live_round_snapshots where season = 2099'), 1::bigint, 'authenticated lê histórico intrarrodada');
select t.is(t.error_as('anon', null, $q$insert into public.live_round_snapshots (idempotency_key, season, round, observation_kind, observed_at, matches, state_hash) values ('anon-try', 2099, 38, 'change', now(), '[]'::jsonb, 'h')$q$), '42501', 'anon não insere no histórico');
select t.is(t.error_as('authenticated', t.user_id(1), $q$delete from public.live_round_snapshots where season = 2099$q$), '42501', 'authenticated não apaga histórico');
select t.is(t.error_as('service_role', null, $q$update public.live_round_snapshots set observation_kind = 'change' where season = 2099$q$), '42501', 'service_role não altera linha histórica (imutabilidade)');
select t.throws($q$insert into public.live_round_snapshots (idempotency_key, season, round, observation_kind, observed_at, matches, state_hash) values ('2099-serie-a-r38-baseline-test', 2099, 38, 'baseline', now(), '[]'::jsonb, 'h')$q$, '23505', 'idempotency_key duplicada é rejeitada');
