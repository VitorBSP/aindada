-- Gatilho confiável do placar ao vivo (watch-live-scores.yml).
--
-- Problema: o agendamento do GitHub Actions (schedule) atrasa ou pula execuções. Em 29/11/2026 os jogos das 16h
-- só foram vigiados a partir das 18h01, já nos acréscimos. Aqui o próprio Supabase confere a cada 5 minutos se há
-- jogo da Série A na janela (15 min antes do início até 150 min depois, sem placar oficial em sim_matches) e, se houver,
-- dispara o workflow pela API do GitHub (workflow_dispatch, que começa em segundos). No máximo um disparo a cada
-- 20 minutos: o workflow em andamento cobre a janela inteira e os disparos seguintes só ficam na fila do GitHub.
--
-- Pré-requisitos (uma vez, no SQL Editor):
--   1. Database → Extensions: habilitar pg_cron e pg_net (ou deixar esta migração criar).
--   2. Token do GitHub (fine-grained, só o repositório VitorBSP/aindada, permissão "Actions: Read and write"),
--      guardado no Vault, nunca no código:
--        select vault.create_secret('<TOKEN>', 'github_actions_dispatch_token');
-- O agendamento do próprio GitHub continua como reserva.

create extension if not exists pg_cron;
create extension if not exists pg_net;

create table if not exists public.live_watch_dispatches (
  id bigint generated always as identity primary key,
  dispatched_at timestamptz not null default now(),
  request_id bigint,
  reason text not null
);

alter table public.live_watch_dispatches enable row level security;
revoke all on public.live_watch_dispatches from public, anon, authenticated;

create or replace function public.live_watch_dispatch() returns text
language plpgsql security definer set search_path = public as $$
declare
  token text;
  request_id bigint;
  upcoming int;
begin
  select count(*) into upcoming
  from public.sim_matches m
  where m.competition = 'serie-a'
    and m.status not in ('finished', 'cancelled', 'postponed')
    and m.kickoff_utc between now() - interval '150 minutes' and now() + interval '15 minutes';
  if upcoming = 0 then
    return 'sem jogo na janela';
  end if;
  if exists (select 1 from public.live_watch_dispatches where dispatched_at > now() - interval '20 minutes') then
    return 'disparado há menos de 20 minutos';
  end if;
  select decrypted_secret into token from vault.decrypted_secrets where name = 'github_actions_dispatch_token';
  if token is null then
    raise warning 'live_watch_dispatch: segredo github_actions_dispatch_token ausente no Vault';
    return 'sem token';
  end if;
  select net.http_post(
    url := 'https://api.github.com/repos/VitorBSP/aindada/actions/workflows/watch-live-scores.yml/dispatches',
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || token,
      'Accept', 'application/vnd.github+json',
      'X-GitHub-Api-Version', '2022-11-28',
      'User-Agent', 'ainda-da-live-watch'
    ),
    body := jsonb_build_object('ref', 'main', 'inputs', jsonb_build_object('auto', 'true'))
  ) into request_id;
  insert into public.live_watch_dispatches (request_id, reason)
  values (request_id, upcoming || ' jogo(s) na janela');
  return 'disparado';
end;
$$;

revoke all on function public.live_watch_dispatch() from public, anon, authenticated;

-- Reaplicar a migração não duplica o agendamento.
select cron.unschedule(jobid) from cron.job where jobname = 'live-watch-dispatch';
select cron.schedule('live-watch-dispatch', '*/5 * * * *', 'select public.live_watch_dispatch()');
