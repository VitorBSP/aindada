-- Acréscimo no placar ao vivo (H011d, variante D2; cards cerebro-operacao#206 e #89, 2026-12-14).
--
-- Uma coluna opcional em live_round_scores: o k do relógio da ESPN em 45'+k' e 90'+k' (0 fora do acréscimo).
-- Linhas antigas e gravações sem a informação ficam com NULL, e a página trata NULL como hoje (sem a D2), então nada
-- muda para quem não manda a coluna. O monitor só passa a gravá-la com LIVE_WRITE_ADDED_MINUTE=1, depois desta
-- migração; acima de 15 minutos de acréscimo, grava 15. RLS e permissões continuam as da 0007.

alter table public.live_round_scores add column if not exists added_minute smallint;

alter table public.live_round_scores drop constraint if exists live_round_scores_added_minute_range;
alter table public.live_round_scores
  add constraint live_round_scores_added_minute_range
  check (added_minute is null or added_minute between 0 and 15);
