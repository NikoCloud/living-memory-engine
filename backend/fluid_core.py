"""
LME v0.2 — Fluid Core manipulation
"""

import json
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class FluidCore:
    """In-memory representation of a character's fluid core state."""
    character_id: str
    base_traits: Dict[str, float]      # immutable
    current_deltas: Dict[str, float]   # additive, persistent
    suppress: Dict[str, float]         # multiplicative dampening (reset per episode)

    @staticmethod
    def load(character_id: str, base_json: str, deltas_json: str) -> "FluidCore":
        return FluidCore(
            character_id=character_id,
            base_traits=json.loads(base_json),
            current_deltas=json.loads(deltas_json),
            suppress={}
        )

    def to_dict(self) -> dict:
        return {
            "base_traits": self.base_traits,
            "current_deltas": self.current_deltas,
            "suppress": self.suppress,
            "effective_traits": self.compute_effective()
        }

    def compute_effective(self) -> Dict[str, float]:
        """Compute effective trait values after applying deltas and suppression."""
        effective = {}
        for trait, base in self.base_traits.items():
            delta = self.current_deltas.get(trait, 0.0)
            raw = base + delta
            factor = 1.0 - self.suppress.get(trait, 0.0)
            effective[trait] = raw * factor
        return effective

    def apply_delta(self, trait: str, delta: float, max_delta: float = 0.05):
        """Apply an additive delta, bounded by max_delta per episode."""
        # Clamp delta to [-max_delta, +max_delta]
        delta = max(-max_delta, min(max_delta, delta))
        self.current_deltas[trait] = self.current_deltas.get(trait, 0.0) + delta

    def set_suppress(self, trait: str, factor: float):
        """Set suppression dampening factor (0..1). 0 = no suppression, 1 = fully suppress."""
        factor = max(0.0, min(1.0, factor))
        self.suppress[trait] = factor

    def reset_suppress(self):
        """Clear all suppression (call at end of episode)."""
        self.suppress.clear()

    def to_persist(self) -> dict:
        """Serialize deltas for storage."""
        return {
            "current_deltas": self.current_deltas
        }
