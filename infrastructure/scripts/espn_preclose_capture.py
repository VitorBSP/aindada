"""Executor do arquivo pré-fechamento da ESPN (card #96, contrato docs/data-sources/espn-prefechamento.md).

Lê o calendário da rodada no `predictions.json` publicado (ou em arquivo local), chama `espn_prefechamento`
gravando o pacote imutável em diretório externo ao checkout e escreve apenas contagens no resumo.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from brasileirao.config import PATHS
from brasileirao.data_pipeline.clubs import ClubRegistry
from brasileirao.data_pipeline.espn_prefechamento import (
    CAPTURE_KINDS,
    PRE_CLOSE,
    CalendarMatch,
    CaptureSession,
    capture_round,
    parse_utc,
    write_capture,
)


def _load_json(calendar_json: Path | None, calendar_url: str | None) -> dict[str, Any]:
    if calendar_json is not None:
        return dict(json.loads(calendar_json.read_text(encoding="utf-8")))
    if not calendar_url:
        raise ValueError("informe --calendar-json ou --calendar-url")
    request = urllib.request.Request(calendar_url, headers={"User-Agent": "AIndaDa-Preclose/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return dict(json.loads(response.read().decode("utf-8")))


def _select_round_matches(
    payload: dict[str, Any], season: int, target_round: int | None
) -> tuple[int | None, list[CalendarMatch]]:
    raw_matches = payload.get("matches") or []
    candidates: list[tuple[int, CalendarMatch]] = []
    for item in raw_matches:
        round_value = item.get("round")
        kickoff = parse_utc(item.get("kickoff_utc"))
        home_id = item.get("home_id") or item.get("home_club_id")
        away_id = item.get("away_id") or item.get("away_club_id")
        if round_value is None or kickoff is None or not home_id or not away_id:
            continue
        status = str(item.get("status") or "").lower()
        if target_round is None and status == "finished":
            continue
        round_number = int(round_value)
        if target_round is not None and round_number != target_round:
            continue
        candidates.append(
            (
                round_number,
                CalendarMatch(
                    season=season,
                    home_club_id=str(home_id),
                    away_club_id=str(away_id),
                    kickoff_utc=kickoff,
                ),
            )
        )
    if not candidates:
        return None, []
    chosen_round = target_round if target_round is not None else min(rnd for rnd, _ in candidates)
    return chosen_round, [match for rnd, match in candidates if rnd == chosen_round]


def _write_summary(summary_path: Path | None, lines: list[str]) -> None:
    text = "\n".join(lines) + "\n"
    if summary_path is not None:
        with summary_path.open("a", encoding="utf-8") as handle:
            handle.write(text)
    print(text, end="")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Captura pré-fechamento da ESPN (#96)")
    parser.add_argument("--season", type=int, default=int(os.environ.get("ESPN_PRECLOSE_SEASON") or "2027"))
    parser.add_argument("--round", dest="round_number", default=os.environ.get("ESPN_PRECLOSE_ROUND") or "")
    parser.add_argument("--kind", default=os.environ.get("ESPN_PRECLOSE_KIND") or "C1", choices=CAPTURE_KINDS)
    parser.add_argument("--calendar-json", type=Path, default=None)
    parser.add_argument("--calendar-url", default=os.environ.get("ESPN_PRECLOSE_CALENDAR_URL") or "")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--summary", type=Path, default=None)
    args = parser.parse_args(argv)

    target_round = int(args.round_number) if str(args.round_number).strip() else None
    calendar_url = args.calendar_url.strip() or None
    payload = _load_json(args.calendar_json, calendar_url)
    chosen_round, calendar = _select_round_matches(payload, args.season, target_round)
    if chosen_round is None or not calendar:
        _write_summary(
            args.summary,
            [f"### ESPN pré-fechamento ({args.kind}, temporada {args.season})", "", "Nenhum jogo pendente com horário confirmado."],
        )
        return 0

    now = datetime.now(tz=UTC)
    capture_id = f"{args.season}_r{chosen_round:02d}_{args.kind}_{now.strftime('%Y%m%dT%H%M%SZ')}"
    registry = ClubRegistry.from_csv(PATHS.clubs_reference)
    session = CaptureSession(capture_id=capture_id, capture_kind=args.kind, season=args.season, round_number=chosen_round)
    result = capture_round(session, calendar, registry)
    package_dir = write_capture(session, result, output_dir=args.output_dir)

    pre_close_count = sum(1 for row in result.odds_snapshots if row.availability_status == PRE_CLOSE)
    odds_count = sum(1 for row in result.odds_snapshots if row.odds_available)
    roster_count = sum(1 for row in result.odds_snapshots if row.roster_available)
    _write_summary(
        args.summary,
        [
            f"### ESPN pré-fechamento · {capture_id}",
            "",
            f"- Temporada/rodada: `{args.season}` · `R{chosen_round}` (`{args.kind}`)",
            f"- Jogos no calendário: `{len(calendar)}`",
            f"- Linhas `pre_close`: `{pre_close_count}` · com odds: `{odds_count}` · com escalação: `{roster_count}`",
            f"- Requisições registradas: `{len(result.capture_log)}`",
            f"- Pacote gravado fora do checkout: `{package_dir.name}` (não versionado nem enviado como artefato)",
        ],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
