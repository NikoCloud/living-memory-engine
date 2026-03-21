"""
LME v0.2 — Configuration from environment
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class Config:
    db_dir: str = os.getenv("LME_DB_DIR", "./lme_data")
    characters_dir: str = os.getenv("LME_CHARACTERS_DIR", "./characters")
    summarizer_endpoint: Optional[str] = os.getenv("LME_SUMMARIZER_ENDPOINT")
    summarizer_model: Optional[str] = os.getenv("LME_SUMMARIZER_MODEL")
    max_delta_per_visit: float = float(os.getenv("LME_MAX_DELTA_PER_VISIT", "0.05"))
    suppress_reset_on_visit_end: bool = os.getenv("LME_SUPPRESS_RESET", "true").lower() == "true"
    decay_enabled: bool = os.getenv("LME_DECAY_ENABLED", "false").lower() == "true"
    decay_hour: int = int(os.getenv("LME_DECAY_HOUR", "3"))
    decay_salience_factor: float = float(os.getenv("LME_DECAY_SALIENCE_FACTOR", "0.999"))

    def validate(self):
        if not self.summarizer_endpoint or not self.summarizer_model:
            raise ValueError("LME_SUMMARIZER_ENDPOINT and LME_SUMMARIZER_MODEL are required")
        Path(self.db_dir).mkdir(parents=True, exist_ok=True)
        Path(self.characters_dir).mkdir(parents=True, exist_ok=True)
