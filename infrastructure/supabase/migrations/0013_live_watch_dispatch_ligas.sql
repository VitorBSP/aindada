-- Gatilho do placar ao vivo da Premier League (PL) e da LaLiga (PD) pelo Supabase (ADR-0023, R9).
--
-- Problema: o agendamento do GitHub Actions (schedule) do watch-live-scores.yml pula execuções. Entre 16 e 23/12/2026
-- houve 25 execuções agendadas em 7 dias, quando os crons pedem uma a cada 15 min, e nenhuma depois do merge do
-- VitorBSP/aindada#100. A Série A se salva pelo disparo da 0008; as ligas não tinham disparo.
--
-- Diferente da 0008, o Supabase não tem o calendário das ligas (sim_matches só recebe a Série A). Aqui o disparo é
-- sem calendário (decisão do dono, 2026-12-23): a cada 15 min, das 11h às 21h45 UTC (8h às 18h45 de Brasília), dispara
-- o workflow para PL e PD com auto=true. O workflow lê o forecast.json publicado da liga (--plan-window, #100) e
-- encerra em segundos quando não há jogo na janela. No máximo um disparo por liga a cada 14 min.
--
-- A Série A não muda: a 0008 (função live_watch_dispatch, tabela live_watch_dispatches e job live-watch-dispatch)
-- fica intocada. Esta migração usa tabela, função e job próprios, para o limite de 20 min da Série A não contar os
-- disparos das ligas.
--
-- Pré-requisitos: os mesmos da 0008 (pg_cron, pg_net e o segredo github_actions_dispatch_token no Vault).

create extension if not exists pg_cron;
create extension if not exists pg_net;

create table if not exists public.live_watch_league_dispatches (
  id bigint generated always as identity primary key,
  competition text not null check (competition in ('PL', 'PD')),
  dispatched_at timestamptz not null default now(),
  request_id bigint
);

create index if not exists live_watch_league_dispatches_recent
  on public.live_watch_league_dispatches (competition, dispatched_at desc);

alter table public.live_watch_league_dispatches enable row level security;
revoke all on public.live_watch_league_dispatches from public, anon, authenticated;

create or replace function public.live_watch_dispatch_leagues() returns text
language plpgsql security definer set search_path = public as $$
declare
  token text;
  request_id bigint;
  league text;
  utc_hour int := extract(hour from now() at time zone 'UTC');
  fired text[] := '{}';
begin
  -- Horário conferido aqui, em UTC, para não depender do fuso do pg_cron.
  if utc_hour < 11 or utc_hour > 21 then
    return 'fora do horário das ligas';
  end if;
  select decrypted_secret into token from vault.decrypted_secrets where name = 'github_actions_dispatch_token';
  if token is null then
    raise warning 'live_watch_dispatch_leagues: segredo github_actions_dispatch_token ausente no Vault';
    return 'sem token';
  end if;
  foreach league in array array['PL', 'PD'] loop
    if exists (
      select 1 from public.live_watch_league_dispatches d
      where d.competition = league and d.dispatched_at > now() - interval '14 minutes'
    ) then
      continue;
    end if;
    select net.http_post(
      url := 'https://api.github.com/repos/VitorBSP/aindada/actions/workflows/watch-live-scores.yml/dispatches',
      headers := jsonb_build_object(
        'Authorization', 'Bearer ' || token,
        'Accept', 'application/vnd.github+json',
        'X-GitHub-Api-Version', '2022-11-28',
        'User-Agent', 'ainda-da-live-watch'
      ),
      body := jsonb_build_object('ref', 'main', 'inputs', jsonb_build_object('auto', 'true', 'competition', league))
    ) into request_id;
    insert into public.live_watch_league_dispatches (competition, request_id) values (league, request_id);
    fired := fired || league;
  end loop;
  if cardinality(fired) = 0 then
    return 'disparado há menos de 14 minutos';
  end if;
  return 'disparado: ' || array_to_string(fired, ', ');
end;
$$;

revoke all on function public.live_watch_dispatch_leagues() from public, anon, authenticated;

-- Reaplicar a migração não duplica o agendamento.
select cron.unschedule(jobid) from cron.job where jobname = 'live-watch-dispatch-leagues';
select cron.schedule('live-watch-dispatch-leagues', '*/15 * * * *', 'select public.live_watch_dispatch_leagues()');
