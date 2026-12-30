"""Neuraxon-2-Tenet Bridge with Sophia3-style HNSW recall.

Reaktiviert die Konstellation vom 30.04.2026 23:36 UTC:
  TopoRNN_HRR (Neuraxon) → NeurAxonTrinaryGate (Tenet) → VSAHyperDB+Sophia3 (Sophia3)
"""
from __future__ import annotations

import hashlib
import time
from typing import Any

import numpy as np

from compression.superposition import (
    NeurAxonTrinaryGate,
    TrinaryMemory,
    TrinaryState,
    trinary_bind,
    trinary_bundle,
    trinary_similarity,
)
from compression.vsa_hyperdatabase import VSAHyperDatabase


class NeuraxonTenetBridge:
    """Trio-Cycle: Neuraxon emits HRR -> Tenet quantises -> Sophia3 stores."""

    def __init__(
        self,
        vsa: VSAHyperDatabase,
        gate: NeurAxonTrinaryGate,
        memory: TrinaryMemory,
        phi: float = 1.6180339887498949,
    ) -> None:
        self.vsa = vsa
        self.gate = gate
        self.memory = memory
        self.phi = phi
        self._cycle_count = 0

    def _config_to_signal(self, combo: dict[str, Any]) -> np.ndarray:
        """Deterministic combo -> high-dim continuous signal (Neuraxon emit)."""
        h = hashlib.sha256(str(sorted(combo.items())).encode()).digest()
        rng = np.random.default_rng(int.from_bytes(h[:8], "big"))
        signal = rng.standard_normal(self.vsa.dimension).astype(np.float32)
        # Phi-modulated phase shift breaks the symmetry of the signal
        phi_res = float(combo.get("phi_resonance", self.phi))
        phase = np.cos(2 * np.pi * np.arange(self.vsa.dimension) / phi_res)
        return signal * (1.0 + 0.1 * phase)

    def cycle(
        self, combo: dict[str, Any], mmode_result: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Run one full Trio cycle and return coherence metrics."""
        t0 = time.time()
        self._cycle_count += 1

        # 1. Neuraxon: emit signal from combo + mmode trace
        signal = self._config_to_signal(combo)
        if mmode_result and mmode_result.get("status") == "ok":
            trace = float(mmode_result.get("metric_tensor_trace", 1.0))
            signal *= 1.0 + 0.05 * np.tanh(trace)

        # 2. Tenet: trinary gate consensus
        context = signal[: self.vsa.dimension]
        try:
            gated = self.gate.gate(signal, context)
        except Exception:
            gated = signal

        # 3. Sophia3: VSA store with combo-key
        key = "trio:" + hashlib.md5(str(sorted(combo.items())).encode()).hexdigest()[:12]
        try:
            self.vsa.store(key, gated)
        except Exception:
            pass

        # 4. Coherence = self-similarity after retrieval
        coherence = 0.0
        try:
            retrieved = self.vsa.retrieve(key)
            if retrieved is not None and len(retrieved) == len(gated):
                num = float(np.dot(retrieved, gated))
                denom = float(
                    np.linalg.norm(retrieved) * np.linalg.norm(gated) + 1e-9
                )
                coherence = num / denom
        except Exception:
            pass

        latency_ms = (time.time() - t0) * 1000.0
        return {
            "cycle": self._cycle_count,
            "key": key,
            "coherence": float(coherence),
            "latency_ms": latency_ms,
            "phi": self.phi,
            "signal_norm": float(np.linalg.norm(gated)),
        }
