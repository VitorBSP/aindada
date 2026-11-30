-- Ao vivo também nas ligas europeias (LaLiga e Premier League), pedido do dono em 2026-11-30.
--
-- Acrescenta a liga em live_round_scores. Linhas que já existem e as que o monitor da Série A grava sem informar a
-- liga ficam como 'serie-a' (padrão), então nada muda para a Série A. O match_id continua chave única: ele já
-- carrega temporada e clubes (`<temporada>-<mandante>-<visitante>`), e os IDs das ligas não se repetem entre si.
-- RLS e permissões continuam as da 0007: leitura pública, escrita só com a chave de serviço.

alter table public.live_round_scores
  add column if not exists competition text not null default 'serie-a';

alter table public.live_round_scores drop constraint if exists live_round_scores_competition_known;
alter table public.live_round_scores
  add constraint live_round_scores_competition_known
  check (competition in ('serie-a', 'la-liga', 'premier-league'));

create index if not exists live_round_scores_competition_season
  on public.live_round_scores (competition, season, round);
