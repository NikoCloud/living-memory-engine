"""
LME Pydantic Models
"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


class Character(BaseModel):
    id: str                          # slug
    name: str
    config_path: str


class VisitIngestion(BaseModel):
    """Payload to ingest a completed visit."""
    character_id: str
    started_at: str                  # ISO8601
    ended_at: str                    # ISO8601
    transcript: str                  # raw conversation text (used by summarizer)
    amplified: bool = False          # user starred this visit


class VisitRecord(BaseModel):
    id: int
    character_id: str
    started_at: str
    ended_at: str
    raw_summary: Optional[str] = None
    emotional_tone: Optional[str] = None
    intensity: float = 0.5
    topics: Optional[str] = None
    key_expressions: Optional[str] = None
    amplified: bool = False


class SalienceEntry(BaseModel):
    key: str
    raw_text: str
    mention_count: int
    first_seen: str
    last_mentioned: str
    score: float


class MutationLogEntry(BaseModel):
    character_id: str
    timestamp: str
    parameter: str
    tier: str
    old_value: Optional[str]
    new_value: str
    evidence: str
    visit_count: int


class ContextPacket(BaseModel):
    """Assembled context for injection into LLM prompt."""
    character_id: str
    fluid_core_summary: str          # natural language summary from YAML
    recent_visits: list[str]         # last N visit summaries
    top_salience: list[SalienceEntry] # highest-scoring topics
    token_estimate: int


class LMEConfig(BaseModel):
    """Runtime configuration — loaded from .env or config.toml."""
    db_path: str = "./lme.sqlite"
    characters_dir: str = "./characters"
    decay_factor: float = Field(0.05, description="Salience decay rate per day")
    consolidation_thresholds: dict[str, int] = Field(
        default={"ephemeral": 2, "fluid": 4, "solid": 8, "bedrock": 15},
        description="Visit count required to change each stability tier"
    )
    consolidation_window_days: int = Field(90, description="Look-back window for recurrence counting")
    token_budget: int = Field(1200, description="Max tokens for memory injection block")
    recent_visits_count: int = Field(3, description="How many recent visits to include in context")
    top_salience_count: int = Field(10, description="How many top-salience items to include")
    summarizer_base_url: str = "http://localhost:5001/v1"
    summarizer_api_key: str = "none"
    summarizer_model: str = "default"
    emotional_weighting: bool = Field(False, description="Multiply salience by emotional intensity")
