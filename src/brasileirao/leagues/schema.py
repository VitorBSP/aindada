"""Contrato do `forecast.json` das ligas europeias (ADR-0011). Só a temporada corrente."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

LEAGUE_SCHEMA_VERSION = "1.0"

ClinchState = Literal["in", "out"]


class ZoneInfo(BaseModel):
    zone_id: str
    label: str
    first: int = Field(ge=1)
    last: int = Field(ge=1)
    kind: str
    note: str = ""


class TeamForecast(BaseModel):
    club_id: str
    name: str
    short_name: str
    position: int = Field(ge=1)
    played: int = Field(ge=0)
    points: int = Field(ge=0)
    wins: int = Field(ge=0)
    draws: int = Field(ge=0)
    losses: int = Field(ge=0)
    goals_for: int = Field(ge=0)
    goals_against: int = Field(ge=0)
    remaining: int = Field(ge=0)
    expected_points: float
    points_interval_90: tuple[float, float]
    expected_position: float
    position_probabilities: list[float]
    zones: dict[str, float]
    clinched: dict[str, ClinchState | None]
    elo: float


class MatchForecast(BaseModel):
    match_id: str
    round: int | None
    match_date: str
    kickoff_utc: str | None
    status: str
    home_id: str
    away_id: str
    p_home: float
    p_draw: float
    p_away: float
    expected_home_goals: float
    expected_away_goals: float


class SourceCredit(BaseModel):
    source_name: str
    version: str
    origin: str
    license_name: str | None
    attribution: str | None
    retrieved_at: str


class LeagueForecast(BaseModel):
    schema_version: str = LEAGUE_SCHEMA_VERSION
    competition: str
    competition_name: str
    season: int
    season_label: str
    reference_date: str
    generated_at: str
    n_simulations: int
    seed: int
    observed_matches: int
    remaining_matches: int
    model_version: str
    data_version: str
    regulation: dict[str, str]
    tiebreak_order: list[str]
    zones: list[ZoneInfo]
    warnings: list[str]
    sources: list[SourceCredit]
    teams: list[TeamForecast]
    remaining: list[MatchForecast]
    backtest: dict[str, Any] | None = None


HISTORY_SCHEMA_VERSION = "1.0"
HistoryMode = Literal["reconstructed", "recorded"]


class HistoryTeam(BaseModel):
    """Um clube numa data da história: tabela do dia e probabilidades daquele dia (`stages` só na Champions)."""

    position: int = Field(ge=1)
    points: int = Field(ge=0)
    expected_points: float
    zones: dict[str, float]
    stages: dict[str, float] | None = None


class HistoryMatchImpact(BaseModel):
    """Efeito do resultado real de um jogo nas zonas, medido nas simulações do ponto anterior (jogo ainda em aberto).

    `impacts[clube][zona]` = P(zona | resultado real) − P(zona). Só entra o que passa de 0,5 p.p. O que sobra é
    interação entre jogos, reavaliação de força e ruído de Monte Carlo (a força não é separada aqui).
    """

    match_id: str
    round: int | None
    home_id: str
    away_id: str
    home_goals: int = Field(ge=0)
    away_goals: int = Field(ge=0)
    outcome: Literal["home", "draw", "away"]
    outcome_probability: float = Field(ge=0, le=1)
    impacts: dict[str, dict[str, float]]


class HistoryPoint(BaseModel):
    round: int = Field(ge=1)
    reference_date: str
    reconstructed: bool
    observed_matches: int = Field(ge=0)
    n_simulations: int = Field(ge=1)
    teams: dict[str, HistoryTeam]
    matches: list[HistoryMatchImpact] = Field(default_factory=list)


class CompetitionHistory(BaseModel):
    """`data/history.json`: a evolução das probabilidades rodada a rodada (R18: é sempre reconstrução com o modelo
    do dia da geração, nunca o que foi publicado na época; `reconstructed` marca cada ponto)."""

    schema_version: str = HISTORY_SCHEMA_VERSION
    competition: str
    season: int
    history_mode: HistoryMode
    generated_at: str
    model_version: str
    data_version: str
    n_simulations: int
    seed: int
    zones: list[ZoneInfo]
    points: list[HistoryPoint]


CURRENT_ROUND_SCHEMA_VERSION = "1.0"
CurrentRoundState = Literal["in_progress", "finished"]


class CurrentRoundMatch(BaseModel):
    """Jogo da rodada: encerrado com placar, ou ainda por jogar com as probabilidades do `forecast.json`."""

    match_id: str
    round: int | None
    match_date: str
    kickoff_utc: str | None
    status: str
    home_id: str
    away_id: str
    home_goals: int | None = Field(default=None, ge=0)
    away_goals: int | None = Field(default=None, ge=0)
    p_home: float | None = None
    p_draw: float | None = None
    p_away: float | None = None


class CurrentRoundBaseline(BaseModel):
    """Probabilidades das zonas antes do primeiro jogo da rodada (ponto do `history.json`: sempre reconstrução)."""

    reference_date: str
    n_simulations: int = Field(ge=1)
    reconstructed: bool
    zones: dict[str, dict[str, float]]


class CurrentRoundInfo(BaseModel):
    round_number: int = Field(ge=1)
    state: CurrentRoundState
    starts_on: str
    ends_on: str
    match_ids: list[str]
    rescheduled_match_ids: list[str]
    matches: list[CurrentRoundMatch]
    baseline: CurrentRoundBaseline | None = None


class LeagueCurrentRound(BaseModel):
    """`data/current-round.json` das ligas: a rodada em andamento (ou a última encerrada) e o que mudou nela."""

    schema_version: str = CURRENT_ROUND_SCHEMA_VERSION
    competition: str
    season: int
    updated_at: str
    reference_date: str
    model_version: str
    data_version: str
    round: CurrentRoundInfo | None = None
