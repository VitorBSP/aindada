"""H010a — finalizações do `commentary` da ESPN (bra.1, 2018–2026) para um xG próprio. Código de PESQUISA.

Cada finalização sai de `commentary[].play` (texto da Opta + `fieldPositionX/Y`). Gol contra não é finalização do
time beneficiado: fica fora da tabela de chutes e só entra na conciliação de gols com o placar.

Coordenadas: até maio de 2026 a ESPN publica x em 0–1 (distância à linha de fundo atacada sobre meio campo) e a
partir de agosto de 2026 em 0–100 (padrão Opta, x cresce rumo ao gol atacado). Hipótese de conversão (validada no
notebook): `norm_x = 100 − 50 · x_0–1` e `norm_y = 100 − 100 · y_0–1`. O y da escala 0–1 é espelhado: lá a
esquerda do atacante tem y baixo; na Opta, y alto. Campo de 105 × 68 m e gol de 7,32 m.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from brasileirao.data_pipeline.espn_shots import parse_team_shots

PITCH_LENGTH, PITCH_WIDTH, GOAL_WIDTH = 105.0, 68.0, 7.32
GOAL_TYPES = frozenset({"Goal", "Goal - Header", "Goal - Volley", "Goal - Free-kick", "Penalty - Scored"})
OWN_GOAL = "Own Goal"
ZONES = (
    ("six yard box", "pequena_area"),
    ("very close range", "muito_perto"),
    ("centre of the box", "centro_area"),
    ("left side of the box", "lateral_area"),
    ("right side of the box", "lateral_area"),
    ("long range", "longa_distancia"),
    ("more than 35 yards", "longa_distancia"),
    ("more than 40 yards", "longa_distancia"),
    ("difficult angle", "angulo_dificil"),
    ("outside the box", "fora_area"),
)
INSIDE_BOX = frozenset({"pequena_area", "muito_perto", "centro_area", "lateral_area", "angulo_dificil", "penalti"})
BODY_PARTS = (("header", "cabeca"), ("right footed", "pe_direito"), ("left footed", "pe_esquerdo"))
MINUTE = re.compile(r"^(\d+)'(?:\+(\d+)')?$")


def is_shot_type(play_type: str) -> bool:
    return (play_type.startswith(("Shot ", "Penalty - ")) or play_type in GOAL_TYPES) and play_type != OWN_GOAL


def zone(text: str, play_type: str) -> str:
    if play_type.startswith("Penalty - ") or "penalty" in text.lower():
        return "penalti"
    for token, label in ZONES:
        if token in text:
            return label
    return "sem_classificacao"


def body_part(text: str) -> str:
    for token, label in BODY_PARTS:
        if token in text:
            return label
    return "sem_classificacao"


def origin(text: str, play_type: str) -> str:
    """Escanteio, falta direta, bola parada (outra), contra-ataque, pênalti ou bola rolando."""
    if play_type.startswith("Penalty - "):
        return "penalti"
    if play_type == "Goal - Free-kick" or "free kick" in text:
        return "falta_direta"
    if "following a corner" in text:
        return "escanteio"
    if "set piece" in text:
        return "bola_parada"
    if "fast break" in text:
        return "contra_ataque"
    return "bola_rolando"


def minute(clock: Mapping[str, Any]) -> int | None:
    """Minuto de jogo com acréscimo somado (45'+2' → 47); `None` se o relógio não vier."""
    match = MINUTE.match(str(clock.get("displayValue", "")))
    if match is None:
        return None
    return int(match.group(1)) + int(match.group(2) or 0)


def coordinate_scale(raw_x: float | None) -> str:
    if not raw_x:
        return "ausente"
    return "0-100" if raw_x > 1 else "0-1"


def normalize(raw_x: float | None, raw_y: float | None, scale: str) -> tuple[float | None, float | None]:
    """Coordenadas no referencial Opta (0–100, x rumo ao gol atacado)."""
    if scale == "ausente" or raw_x is None or raw_y is None:
        return None, None
    if scale == "0-1":
        return 100.0 - 50.0 * raw_x, 100.0 - 100.0 * raw_y
    return raw_x, raw_y


def geometry(norm_x: float | None, norm_y: float | None) -> tuple[float | None, float | None]:
    """Distância ao centro do gol (m) e ângulo de visão das traves (graus)."""
    if norm_x is None or norm_y is None:
        return None, None
    depth = (100.0 - norm_x) / 100.0 * PITCH_LENGTH
    lateral = (norm_y - 50.0) / 100.0 * PITCH_WIDTH
    distance = math.hypot(depth, lateral)
    half = GOAL_WIDTH / 2.0
    angle = math.atan2(GOAL_WIDTH * depth, depth**2 + lateral**2 - half**2)
    if angle < 0:
        angle += math.pi
    return distance, math.degrees(angle)


def _sides(summary: Mapping[str, Any]) -> dict[str, str]:
    competition = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    sides: dict[str, str] = {}
    for competitor in competition.get("competitors") or []:
        team = competitor.get("team") or {}
        for key in ("displayName", "shortDisplayName", "name", "abbreviation", "location"):
            if team.get(key):
                sides[str(team[key])] = str(competitor.get("homeAway"))
    return sides


def parse_summary(
    summary: Mapping[str, Any], event_id: str, season: int, match_key: str
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Finalizações do jogo e contagem de gols contra por lado beneficiado."""
    sides = _sides(summary)
    shots: list[dict[str, Any]] = []
    own_goals = {"home": 0, "away": 0}
    for entry in summary.get("commentary") or []:
        play = entry.get("play") or {}
        play_type = str((play.get("type") or {}).get("text", ""))
        side = sides.get(str((play.get("team") or {}).get("displayName", "")), "desconhecido")
        if play_type == OWN_GOAL:
            if side in own_goals:
                own_goals[side] += 1
            continue
        if not is_shot_type(play_type):
            continue
        text = str(entry.get("text") or play.get("text") or "")
        raw_x, raw_y = play.get("fieldPositionX"), play.get("fieldPositionY")
        scale = coordinate_scale(raw_x)
        norm_x, norm_y = normalize(raw_x, raw_y, scale)
        distance, angle = geometry(norm_x, norm_y)
        shot_zone = zone(text, play_type)
        shots.append(
            {
                "season": season,
                "match_key": match_key,
                "event_id": event_id,
                "period": (play.get("period") or {}).get("number"),
                "minute": minute(play.get("clock") or {}),
                "team_side": side,
                "is_goal": int(play_type in GOAL_TYPES),
                "shot_type": play_type,
                "zone": shot_zone,
                "inside_box": shot_zone in INSIDE_BOX if shot_zone != "sem_classificacao" else None,
                "body_part": body_part(text),
                "origin": origin(text, play_type),
                "is_penalty": int(play_type.startswith("Penalty - ")),
                "has_assist": int("Assisted by" in text),
                "raw_x": raw_x,
                "raw_y": raw_y,
                "coord_scale": scale,
                "norm_x": norm_x,
                "norm_y": norm_y,
                "distance_to_goal": distance,
                "shot_angle": angle,
            }
        )
    return shots, own_goals


def build_tables(raw_dir: Path, calendar: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tabela de finalizações e tabela por jogo (contagens do commentary, do boxscore e placar da ESPN)."""
    shot_rows: list[dict[str, Any]] = []
    game_rows: list[dict[str, Any]] = []
    for match in calendar.itertuples(index=False):
        path = raw_dir / f"summary_{match.event_id}.json"
        if not path.exists():
            game_rows.append(
                {"season": match.season, "event_id": match.event_id, "match_key": match.match_key, "has_summary": False}
            )
            continue
        summary = json.loads(path.read_text(encoding="utf-8"))
        shots, own_goals = parse_summary(summary, str(match.event_id), int(match.season), str(match.match_key))
        shot_rows.extend(shots)
        box = {team.side: team for team in parse_team_shots(summary, str(match.event_id), None)}
        record: dict[str, Any] = {
            "season": match.season,
            "event_id": match.event_id,
            "match_key": match.match_key,
            "has_summary": True,
            "commentary_entries": len(summary.get("commentary") or []),
            "unknown_side_shots": sum(shot["team_side"] == "desconhecido" for shot in shots),
        }
        for side in ("home", "away"):
            side_shots = [shot for shot in shots if shot["team_side"] == side]
            team = box.get(side)
            record[f"{side}_commentary_shots"] = len(side_shots)
            record[f"{side}_commentary_goals"] = sum(shot["is_goal"] for shot in side_shots) + own_goals[side]
            record[f"{side}_box_shots"] = None if team is None else team.athlete_shots
            record[f"{side}_espn_score"] = None if team is None else team.score
        game_rows.append(record)
    return pd.DataFrame(shot_rows), pd.DataFrame(game_rows)


def first_last(values: Iterable[str]) -> tuple[str, str]:
    ordered = sorted(values)
    return ordered[0], ordered[-1]
