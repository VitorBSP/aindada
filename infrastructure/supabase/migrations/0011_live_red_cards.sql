-- Expulsões no placar ao vivo (H011, Variante C; card cerebro-operacao#89, 2026-12-08).
--
-- Duas colunas opcionais em live_round_scores. Linhas antigas e gravações sem a informação ficam com NULL, e a página
-- conta NULL como 0 (sem efeito de expulsão), então nada muda para quem não manda as colunas. O monitor só passa a
-- gravá-las com LIVE_WRITE_RED_CARDS=1, depois desta migração. RLS e permissões continuam as da 0007.

alter table public.live_round_scores add column if not exists home_red_cards int;
alter table public.live_round_scores add column if not exists away_red_cards int;

alter table public.live_round_scores drop constraint if exists live_round_scores_red_cards_range;
alter table public.live_round_scores
  add constraint live_round_scores_red_cards_range
  check (
    (home_red_cards is null or home_red_cards between 0 and 5)
    and (away_red_cards is null or away_red_cards between 0 and 5)
    and ((home_red_cards is null) = (away_red_cards is null))
  );
