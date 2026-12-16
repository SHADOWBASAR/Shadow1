#!/usr/bin/env python3
"""
E8-Hadamard HRR Engine — Hyperdimensional Causal Memory Oracle
===============================================================

Mathematische Basis:
  - E8 Root Lattice: 240 Vektoren in 8D → Basis-Codebook für Encoding
  - Hadamard-Matrix: H_n * H_n^T = n*I (orthogonale Transformation)
  - HRR Binding: z = IFFT(FFT(x) ⊙ FFT(y)) (zirkuläre Konvolution)
  - Walsh-Hadamard: Schnelle Transformation ohne FFT (O(n log n))
  
Varianten-System (evolutionär):
  - Dimension: 64D, 128D, 256D, 512D (testbar)
  - Algebra: circular_conv, hadamard_bind, e8_lattice, walsh_hadamard
  - Randomisierung: gaussian, sparse_binary, e8_projection
  - Kausaler Modulator: pcmci_weighted, attention_gated, none

Portiert + erweitert von: hadacore_phase1/rust_core/src/hrr_engine.rs
"""

import numpy as np
from numpy.fft import fft, ifft, fftshift
from scipy.linalg import hadamard
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
import time
import logging

logger = logging.getLogger("e8_hadamard_hrr")


# ═══════════════════════════════════════════════════════════════════════
# E8 ROOT LATTICE
# ═══════════════════════════════════════════════════════════════════════

def generate_e8_roots() -> np.ndarray:
    """
    Generiert die 240 Wurzelvektoren des E8-Gitters in 8D.
    
    E8 Root System:
    - 112 Vektoren: Alle Permutationen von (±1, ±1, 0, 0, 0, 0, 0, 0)
    - 128 Vektoren: (±1/2, ±1/2, ..., ±1/2) mit gerader Anzahl Minus-Zeichen
    """
    roots = []
    
    # Typ 1: Permutationen von (±1, ±1, 0, 0, 0, 0, 0, 0)
    from itertools import combinations
    for i, j in combinations(range(8), 2):
        for si in [-1, 1]:
            for sj in [-1, 1]:
                v = np.zeros(8)
                v[i] = si
                v[j] = sj
                roots.append(v)
    
    # Typ 2: (±1/2)^8 mit gerader Anzahl negativer Komponenten
    for bits in range(256):
        v = np.array([((-1) ** ((bits >> i) & 1)) * 0.5 for i in range(8)])
        neg_count = sum(1 for x in v if x < 0)
        if neg_count % 2 == 0:
            roots.append(v)
    
    roots_array = np.array(roots)
    assert roots_array.shape[0] == 240, f"E8 muss 240 Wurzeln haben, got {roots_array.shape[0]}"
    return roots_array


class AlgebraType(Enum):
    CIRCULAR_CONV = "circular_conv"       # Standard HRR (FFT-basiert)
    HADAMARD_BIND = "hadamard_bind"       # Hadamard-Transform Binding
    E8_LATTICE = "e8_lattice"             # E8-Projektion + Binding
    WALSH_HADAMARD = "walsh_hadamard"     # Walsh-Hadamard (binär-optimiert)


class RandomizationType(Enum):
    GAUSSIAN = "gaussian"                  # N(0, 1/sqrt(d))
    SPARSE_BINARY = "sparse_binary"        # {-1, 0, +1} sparse
    E8_PROJECTION = "e8_projection"        # Projiziert auf E8-Untergitter


class CausalModulator(Enum):
    NONE = "none"
    PCMCI_WEIGHTED = "pcmci_weighted"      # PCMCI-Gewichte pro Dimension
    ATTENTION_GATED = "attention_gated"    # Aufmerksamkeits-Gate


@dataclass
class HRRVariantConfig:
    """Konfiguration einer HRR-Variante (evolutionär mutierbar)"""
    dimension: int = 1024
    algebra: AlgebraType = AlgebraType.CIRCULAR_CONV
    randomization: RandomizationType = RandomizationType.GAUSSIAN
    causal_modulator: CausalModulator = CausalModulator.NONE
    e8_codebook_size: int = 240
    hadamard_order: int = 256  # Muss Potenz von 2 sein
    sparsity: float = 0.1  # Für sparse_binary
    generation: int = 0
    parent_id: Optional[str] = None
    variant_id: Optional[str] = None
    
    def __post_init__(self):
        if self.variant_id is None:
            h = hashlib.sha256(json.dumps(self.to_dict(), sort_keys=True).encode()).hexdigest()[:12]
            self.variant_id = f"v_{self.dimension}d_{self.algebra.value}_{h}"
    
    def to_dict(self) -> Dict:
        return {
            "dimension": self.dimension,
            "algebra": self.algebra.value,
            "randomization": self.randomization.value,
            "causal_modulator": self.causal_modulator.value,
            "e8_codebook_size": self.e8_codebook_size,
            "hadamard_order": self.hadamard_order,
            "sparsity": self.sparsity,
            "generation": self.generation,
            "parent_id": self.parent_id,
            "variant_id": self.variant_id,
        }


@dataclass
class HRRVector:
    """Ein HRR-Hypervektor mit Metadaten"""
    data: np.ndarray
    dimension: int
    label: str = ""
    timestamp_us: int = 0
    brightness: float = 0.5
    coherence: float = 0.95
    variant_id: str = ""
    
    @property
    def norm(self) -> float:
        return float(np.linalg.norm(self.data))
    
    def normalize(self) -> 'HRRVector':
        n = self.norm
        if n > 1e-8:
            self.data = self.data / n
        return self


@dataclass
class BindingResult:
    """Ergebnis einer Binding-Operation"""
    bound: HRRVector
    binding_strength: float
    entropy: float
    algebra_used: AlgebraType


@dataclass
class SimilarityResult:
    """Ergebnis einer Ähnlichkeitssuche"""
    label: str
    similarity: float
    timestamp_us: int
    vector_id: str = ""


@dataclass 
class VariantMetrics:
    """Metriken zur Bewertung einer HRR-Variante"""
    reconstruction_error: float = 0.0    # Encode→Decode→Compare
    causal_density: float = 0.0          # PCMCI Info-Dichte
    precision_at_10: float = 0.0         # Ähnlichkeitssuche Genauigkeit
    gpu_acceleration_score: float = 0.0  # FFT-Größe → GPU Effizienz
    memory_bytes: int = 0                # Speicherbedarf pro Vektor
    bind_latency_us: float = 0.0         # Binding-Latenz
    search_latency_us: float = 0.0       # Suchlatenz
    total_score: float = 0.0             # Gewichteter Gesamt-Score
    
    def compute_total(self, weights: Optional[Dict[str, float]] = None):
        if weights is None:
            weights = {
                "reconstruction": 0.3,
                "causal": 0.25,
                "precision": 0.2,
                "gpu": 0.15,
                "latency": 0.1,
            }
        self.total_score = (
            (1.0 - self.reconstruction_error) * weights["reconstruction"] +
            self.causal_density * weights["causal"] +
            self.precision_at_10 * weights["precision"] +
            self.gpu_acceleration_score * weights["gpu"] +
            (1.0 / (1.0 + self.bind_latency_us / 1000.0)) * weights["latency"]
        )
        return self.total_score


# ═══════════════════════════════════════════════════════════════════════
# E8-HADAMARD HRR ENGINE
# ═══════════════════════════════════════════════════════════════════════

class E8HadamardHRR:
    """
    Hochdimensionale HRR-Engine mit E8-Lattice und Hadamard-Transform.
    
    Unterstützt mehrere Algebra-Varianten für evolutionäre Optimierung.
    """
    
    def __init__(self, config: HRRVariantConfig):
        self.config = config
        self.dim = config.dimension
        self.rng = np.random.default_rng(seed=0xA0B1C2D3)
        
        # E8 Codebook (240 Basisvektoren, projiziert auf dim)
        self._e8_roots = generate_e8_roots()  # [240, 8]
        self._e8_codebook = self._project_e8_to_dim()  # [240, dim]
        
        # Hadamard-Matrix (für hadamard_bind Algebra)
        if config.algebra in (AlgebraType.HADAMARD_BIND, AlgebraType.WALSH_HADAMARD):
            # Finde nächste Potenz von 2
            h_size = 1
            while h_size < self.dim:
                h_size *= 2
            self._hadamard = hadamard(h_size).astype(np.float32) / np.sqrt(h_size)
            self._hadamard = self._hadamard[:self.dim, :self.dim]
        else:
            self._hadamard = None
        
        # Role-Vektoren (semantische Rollen)
        self.roles: Dict[str, HRRVector] = {}
        self._init_roles()
        
        # Speicher
        self.memory: List[HRRVector] = []
        self.max_memory = 100_000
        
        logger.info(f"E8-Hadamard HRR Engine: dim={self.dim}, algebra={config.algebra.value}, "
                     f"e8_codebook={self._e8_codebook.shape}")
    
    def _project_e8_to_dim(self) -> np.ndarray:
        """Projiziert E8 Wurzelvektoren (8D) auf Arbeitsdimension"""
        n_roots = self._e8_roots.shape[0]  # 240
        
        # Random Projektion: 8D → dim-D (Johnson-Lindenstrauss)
        projection = self.rng.standard_normal((8, self.dim)).astype(np.float32)
        projection /= np.sqrt(self.dim)
        
        projected = self._e8_roots @ projection  # [240, dim]
        
        # Normalisieren
        norms = np.linalg.norm(projected, axis=1, keepdims=True)
        norms[norms < 1e-8] = 1.0
        projected /= norms
        
        return projected.astype(np.float32)
    
    def _init_roles(self):
        """Initialisiert semantische Role-Vektoren"""
        role_names = [
            "price", "volume", "volatility", "timestamp",
            "bid", "ask", "spread", "mempool_pressure",
            "pair_eth_usdc", "pair_btc_eth", "pair_link_eth",
            "signal_mev", "signal_arbitrage", "signal_liquidation",
            "causal_cause", "causal_effect", "causal_lag",
            "defi_tvl", "defi_apr", "flash_loan_size",
        ]
        for i, name in enumerate(role_names):
            self.roles[name] = self.random_vector(seed=0x1000_0000 + i, label=name)
    
    # ═══════════════════════════════════════════════════════════════════
    # VEKTOR-ERZEUGUNG
    # ═══════════════════════════════════════════════════════════════════
    
    def random_vector(self, seed: Optional[int] = None, label: str = "") -> HRRVector:
        """Erzeugt zufälligen normalisierten Hypervektor"""
        rng = np.random.default_rng(seed) if seed else self.rng
        
        if self.config.randomization == RandomizationType.GAUSSIAN:
            data = rng.standard_normal(self.dim).astype(np.float32) / np.sqrt(self.dim)
            
        elif self.config.randomization == RandomizationType.SPARSE_BINARY:
            data = np.zeros(self.dim, dtype=np.float32)
            n_nonzero = max(1, int(self.dim * self.config.sparsity))
            indices = rng.choice(self.dim, n_nonzero, replace=False)
            data[indices] = rng.choice([-1.0, 1.0], n_nonzero).astype(np.float32)
            
        elif self.config.randomization == RandomizationType.E8_PROJECTION:
            # Wähle zufällige E8-Vektoren und superponiere sie
            n_basis = min(32, self._e8_codebook.shape[0])
            indices = rng.choice(self._e8_codebook.shape[0], n_basis, replace=False)
            weights = rng.standard_normal(n_basis).astype(np.float32)
            data = (weights[:, None] * self._e8_codebook[indices]).sum(axis=0)
        else:
            data = rng.standard_normal(self.dim).astype(np.float32) / np.sqrt(self.dim)
        
        # Normalisieren
        norm = np.linalg.norm(data)
        if norm > 1e-8:
            data /= norm
        
        return HRRVector(
            data=data,
            dimension=self.dim,
            label=label,
            timestamp_us=int(time.time() * 1_000_000),
            variant_id=self.config.variant_id or "",
        )
    
    def encode_scalar(self, value: float, role: str, min_val: float = 0.0, max_val: float = 1.0) -> HRRVector:
        """Kodiert einen skalaren Wert mit Role-Binding"""
        normalized = np.clip((value - min_val) / (max_val - min_val + 1e-8), 0.0, 1.0)
        seed = int(normalized * 1_000_000) + hash(role) % (2**32)
        value_vec = self.random_vector(seed=seed, label=f"{role}={value:.4f}")
        
        if role in self.roles:
            return self.bind(value_vec, self.roles[role]).bound
        return value_vec
    
    # ═══════════════════════════════════════════════════════════════════
    # BINDING OPERATIONEN (4 Algebra-Varianten)
    # ═══════════════════════════════════════════════════════════════════
    
    def bind(self, a: HRRVector, b: HRRVector) -> BindingResult:
        """Binding-Operation (Algebra-abhängig)"""
        t0 = time.perf_counter_ns()
        
        if self.config.algebra == AlgebraType.CIRCULAR_CONV:
            bound_data = self._bind_circular(a.data, b.data)
        elif self.config.algebra == AlgebraType.HADAMARD_BIND:
            bound_data = self._bind_hadamard(a.data, b.data)
        elif self.config.algebra == AlgebraType.E8_LATTICE:
            bound_data = self._bind_e8(a.data, b.data)
        elif self.config.algebra == AlgebraType.WALSH_HADAMARD:
            bound_data = self._bind_walsh(a.data, b.data)
        else:
            bound_data = self._bind_circular(a.data, b.data)
        
        # Normalisieren
        norm = np.linalg.norm(bound_data)
        if norm > 1e-8:
            bound_data /= norm
        
        dt_us = (time.perf_counter_ns() - t0) / 1000.0
        
        return BindingResult(
            bound=HRRVector(
                data=bound_data,
                dimension=self.dim,
                label=f"{a.label}_BIND_{b.label}",
                timestamp_us=int(time.time() * 1_000_000),
                variant_id=self.config.variant_id or "",
            ),
            binding_strength=float(self.similarity(a, b)),
            entropy=float(self._entropy(bound_data)),
            algebra_used=self.config.algebra,
        )
    
    def _bind_circular(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Standard HRR: z = IFFT(FFT(a) ⊙ FFT(b))"""
        fa = fft(a)
        fb = fft(b)
        return np.real(ifft(fa * fb)).astype(np.float32)
    
    def _bind_hadamard(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Hadamard-Transform Binding: z = H * (H*a ⊙ H*b)"""
        ha = self._hadamard @ a
        hb = self._hadamard @ b
        return (self._hadamard @ (ha * hb)).astype(np.float32)
    
    def _bind_e8(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """E8-Lattice Binding: Projiziere auf E8, binde, projiziere zurück"""
        # Projiziere auf nächste E8-Codebook-Vektoren
        sim_a = self._e8_codebook @ a  # [240]
        sim_b = self._e8_codebook @ b  # [240]
        
        # Binde im E8-Raum (elementweise Multiplikation der Koeffizienten)
        bound_coeff = sim_a * sim_b
        
        # Rekonstruiere
        bound = (bound_coeff[:, None] * self._e8_codebook).sum(axis=0)
        return bound.astype(np.float32)
    
    def _bind_walsh(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Walsh-Hadamard Binding (schnell, binär-optimiert)"""
        # Walsh-Hadamard Transform (in-place, O(n log n))
        def wht(x):
            n = len(x)
            h = 1
            while h < n:
                for i in range(0, n, h * 2):
                    for j in range(i, i + h):
                        a_val = x[j]
                        b_val = x[j + h]
                        x[j] = a_val + b_val
                        x[j + h] = a_val - b_val
                h *= 2
            return x / np.sqrt(n)
        
        wa = wht(a.copy())
        wb = wht(b.copy())
        bound = wht(wa * wb)
        return bound.astype(np.float32)
    
    # ═══════════════════════════════════════════════════════════════════
    # UNBINDING + BUNDLING
    # ═══════════════════════════════════════════════════════════════════
    
    def unbind(self, bound: HRRVector, key: HRRVector) -> HRRVector:
        """Unbinding: Extrahiere Filler aus gebundenem Vektor"""
        # Approximierte Inverse: reverse(key) mit Vorzeichen-Flip
        key_inv = key.data.copy()
        key_inv[1:] = key_inv[1:][::-1]
        
        key_inv_vec = HRRVector(data=key_inv, dimension=self.dim, label=f"{key.label}_inv")
        result = self.bind(bound, key_inv_vec)
        result.bound.label = f"unbind({bound.label}, {key.label})"
        return result.bound
    
    def bundle(self, vectors: List[HRRVector], weights: Optional[np.ndarray] = None) -> HRRVector:
        """Bundling: Superposition mehrerer Vektoren"""
        if not vectors:
            return self.random_vector(label="empty_bundle")
        
        if weights is None:
            weights = np.ones(len(vectors), dtype=np.float32)
        
        result = np.zeros(self.dim, dtype=np.float32)
        for v, w in zip(vectors, weights):
            result += w * v.data
        
        norm = np.linalg.norm(result)
        if norm > 1e-8:
            result /= norm
        
        labels = "+".join(v.label for v in vectors[:3])
        if len(vectors) > 3:
            labels += f"+...({len(vectors)} total)"
        
        return HRRVector(
            data=result,
            dimension=self.dim,
            label=f"bundle({labels})",
            timestamp_us=int(time.time() * 1_000_000),
            variant_id=self.config.variant_id or "",
        )
    
    # ═══════════════════════════════════════════════════════════════════
    # ÄHNLICHKEIT + SUCHE
    # ═══════════════════════════════════════════════════════════════════
    
    def similarity(self, a: HRRVector, b: HRRVector) -> float:
        """Kosinus-Ähnlichkeit"""
        dot = float(np.dot(a.data, b.data))
        na = float(np.linalg.norm(a.data))
        nb = float(np.linalg.norm(b.data))
        if na < 1e-8 or nb < 1e-8:
            return 0.0
        return np.clip(dot / (na * nb), -1.0, 1.0)
    
    def search(self, query: HRRVector, k: int = 10) -> List[SimilarityResult]:
        """Top-K Ähnlichkeitssuche im Speicher"""
        if not self.memory:
            return []
        
        # Batch-Similarity (vektorisiert)
        mem_matrix = np.array([v.data for v in self.memory])  # [N, dim]
        sims = mem_matrix @ query.data  # [N]
        
        # Normalisiere
        norms = np.linalg.norm(mem_matrix, axis=1)
        q_norm = np.linalg.norm(query.data)
        valid = (norms > 1e-8) & (q_norm > 1e-8)
        sims[valid] /= (norms[valid] * q_norm)
        sims[~valid] = 0.0
        
        # Top-K
        top_k_idx = np.argsort(sims)[::-1][:k]
        
        results = []
        for idx in top_k_idx:
            v = self.memory[idx]
            results.append(SimilarityResult(
                label=v.label,
                similarity=float(sims[idx]),
                timestamp_us=v.timestamp_us,
            ))
        
        return results
    
    def store(self, vector: HRRVector):
        """Speichere Vektor im Holographic Memory"""
        if len(self.memory) >= self.max_memory:
            self.memory.pop(0)  # FIFO
        self.memory.append(vector)
    
    # ═══════════════════════════════════════════════════════════════════
    # MARKT-ENCODING (kompatibel mit Rust HRR Engine)
    # ═══════════════════════════════════════════════════════════════════
    
    def encode_tick(self, tick: Dict[str, float]) -> HRRVector:
        """
        Kodiert einen Markt-Tick als HRR-Vektor.
        
        tick = {
            "price": 3500.0,
            "volume": 1000000.0,
            "volatility": 0.15,
            "spread": 0.05,
            "mempool_pressure": 0.6,
            "gas_price": 25.0,
            "timestamp": 1700000000.0,
        }
        """
        components = []
        
        role_ranges = {
            "price": (0, 100000),
            "volume": (0, 10000000),
            "volatility": (0, 1),
            "spread": (0, 1),
            "mempool_pressure": (0, 1),
        }
        
        for role, (min_v, max_v) in role_ranges.items():
            if role in tick:
                encoded = self.encode_scalar(tick[role], role, min_v, max_v)
                components.append(encoded)
        
        if not components:
            return self.random_vector(label="empty_tick")
        
        bundled = self.bundle(components)
        bundled.label = f"tick_{tick.get('pair', 'unknown')}_{int(time.time())}"
        bundled.brightness = tick.get("brightness", 0.5)
        return bundled
    
    def encode_causal_link(self, cause: str, effect: str, lag: int, strength: float) -> HRRVector:
        """
        Kodiert einen kausalen Zusammenhang als HRR-Vektor.
        
        cause → effect mit Zeitverzögerung lag und Stärke strength
        """
        cause_vec = self.encode_scalar(hash(cause) % 1000 / 1000, "causal_cause", 0, 1)
        effect_vec = self.encode_scalar(hash(effect) % 1000 / 1000, "causal_effect", 0, 1)
        lag_vec = self.encode_scalar(float(lag), "causal_lag", 0, 100)
        
        # Binde: cause ⊗ effect ⊗ lag
        bound1 = self.bind(cause_vec, effect_vec).bound
        bound2 = self.bind(bound1, lag_vec).bound
        
        bound2.brightness = strength
        bound2.label = f"causal:{cause}→{effect}(lag={lag})"
        return bound2
    
    # ═══════════════════════════════════════════════════════════════════
    # VARIANTEN-BEWERTUNG
    # ═══════════════════════════════════════════════════════════════════
    
    def benchmark(self, test_data: Optional[List[Dict]] = None) -> VariantMetrics:
        """Benchmarkt diese HRR-Variante"""
        metrics = VariantMetrics()
        
        if test_data is None:
            # Synthetische Test-Daten
            test_data = [
                {"price": 3500 + i * 10, "volume": 1000000 + i * 50000, "volatility": 0.1 + i * 0.01}
                for i in range(100)
            ]
        
        # 1. Rekonstruktions-Fehler
        errors = []
        for tick in test_data[:50]:
            encoded = self.encode_tick(tick)
            # Teste Bind→Unbind Konsistenz
            role_vec = self.roles.get("price", self.random_vector())
            bound = self.bind(encoded, role_vec).bound
            recovered = self.unbind(bound, role_vec)
            sim = self.similarity(encoded, recovered)
            errors.append(1.0 - sim)
        metrics.reconstruction_error = float(np.mean(errors))
        
        # 2. Ähnlichkeitssuche Precision
        # Speichere Test-Daten
        for tick in test_data[:50]:
            self.store(self.encode_tick(tick))
        
        correct = 0
        for tick in test_data[50:60]:
            query = self.encode_tick(tick)
            results = self.search(query, k=10)
            if results and results[0].similarity > 0.5:
                correct += 1
        metrics.precision_at_10 = correct / 10.0
        
        # 3. Binding-Latenz
        t0 = time.perf_counter_ns()
        for _ in range(1000):
            a = self.random_vector()
            b = self.random_vector()
            self.bind(a, b)
        metrics.bind_latency_us = (time.perf_counter_ns() - t0) / 1000.0 / 1000.0
        
        # 4. GPU-Beschleunigungs-Potenzial
        # FFT-basierte Algebren profitieren stark von GPU
        if self.config.algebra in (AlgebraType.CIRCULAR_CONV, AlgebraType.WALSH_HADAMARD):
            metrics.gpu_acceleration_score = 0.95  # Hoch
        elif self.config.algebra == AlgebraType.HADAMARD_BIND:
            metrics.gpu_acceleration_score = 0.85  # Matrix-Mult → GPU
        else:
            metrics.gpu_acceleration_score = 0.7   # E8 → Medium
        
        # 5. Speicherbedarf
        metrics.memory_bytes = self.dim * 4  # float32
        
        # 6. Kausale Dichte (Platzhalter — PCMCI kommt in Phase 5)
        metrics.causal_density = 0.5 + 0.3 * (1.0 - metrics.reconstruction_error)
        
        metrics.compute_total()
        
        return metrics
    
    # ═══════════════════════════════════════════════════════════════════
    # HILFSFUNKTIONEN
    # ═══════════════════════════════════════════════════════════════════
    
    def _entropy(self, data: np.ndarray) -> float:
        """Shannon-Entropie der Energieverteilung"""
        squared = data ** 2
        total = squared.sum()
        if total < 1e-8:
            return 0.0
        probs = squared / total
        probs = probs[probs > 1e-8]
        return float(-np.sum(probs * np.log2(probs)))
    
    def stats(self) -> Dict[str, Any]:
        """Gibt Statistiken zurück"""
        return {
            "variant_id": self.config.variant_id,
            "dimension": self.dim,
            "algebra": self.config.algebra.value,
            "randomization": self.config.randomization.value,
            "causal_modulator": self.config.causal_modulator.value,
            "memory_size": len(self.memory),
            "max_memory": self.max_memory,
            "roles_defined": len(self.roles),
            "e8_codebook_size": self._e8_codebook.shape[0],
            "generation": self.config.generation,
        }


# ═══════════════════════════════════════════════════════════════════════
# VARIANTEN-GENERATOR (Evolutionär)
# ═══════════════════════════════════════════════════════════════════════

class HRRVariantGenerator:
    """Generiert und mutiert HRR-Varianten für evolutionäre Optimierung"""
    
    ALL_DIMS = [64, 128, 256, 512]
    ALL_ALGEBRAS = list(AlgebraType)
    ALL_RANDOMIZATIONS = list(RandomizationType)
    ALL_MODULATORS = list(CausalModulator)
    
    def __init__(self, rng_seed: int = 42):
        self.rng = np.random.default_rng(rng_seed)
        self.generation = 0
    
    def generate_random(self, n: int = 5) -> List[HRRVariantConfig]:
        """Generiert N zufällige Varianten"""
        variants = []
        for _ in range(n):
            config = HRRVariantConfig(
                dimension=self.rng.choice(self.ALL_DIMS),
                algebra=self.rng.choice(self.ALL_ALGEBRAS),
                randomization=self.rng.choice(self.ALL_RANDOMIZATIONS),
                causal_modulator=self.rng.choice(self.ALL_MODULATORS),
                sparsity=float(self.rng.uniform(0.05, 0.3)),
                generation=self.generation,
            )
            variants.append(config)
        self.generation += 1
        return variants
    
    def mutate(self, parent: HRRVariantConfig, mutation_rate: float = 0.3) -> HRRVariantConfig:
        """Mutiert eine bestehende Variante"""
        child = HRRVariantConfig(
            dimension=parent.dimension,
            algebra=parent.algebra,
            randomization=parent.randomization,
            causal_modulator=parent.causal_modulator,
            sparsity=parent.sparsity,
            generation=self.generation,
            parent_id=parent.variant_id,
        )
        
        if self.rng.random() < mutation_rate:
            child.dimension = self.rng.choice(self.ALL_DIMS)
        if self.rng.random() < mutation_rate:
            child.algebra = self.rng.choice(self.ALL_ALGEBRAS)
        if self.rng.random() < mutation_rate:
            child.randomization = self.rng.choice(self.ALL_RANDOMIZATIONS)
        if self.rng.random() < mutation_rate:
            child.causal_modulator = self.rng.choice(self.ALL_MODULATORS)
        if self.rng.random() < mutation_rate:
            child.sparsity = float(np.clip(parent.sparsity + self.rng.normal(0, 0.05), 0.01, 0.5))
        
        # Neuen variant_id generieren
        child.variant_id = None
        child.__post_init__()
        
        self.generation += 1
        return child
    
    def crossover(self, parent_a: HRRVariantConfig, parent_b: HRRVariantConfig) -> HRRVariantConfig:
        """Crossover zweier Varianten"""
        child = HRRVariantConfig(
            dimension=self.rng.choice([parent_a.dimension, parent_b.dimension]),
            algebra=self.rng.choice([parent_a.algebra, parent_b.algebra]),
            randomization=self.rng.choice([parent_a.randomization, parent_b.randomization]),
            causal_modulator=self.rng.choice([parent_a.causal_modulator, parent_b.causal_modulator]),
            sparsity=float((parent_a.sparsity + parent_b.sparsity) / 2),
            generation=self.generation,
            parent_id=f"{parent_a.variant_id}+{parent_b.variant_id}",
        )
        child.variant_id = None
        child.__post_init__()
        self.generation += 1
        return child


# ═══════════════════════════════════════════════════════════════════════
# SOPHIA 3 MEMORY INTEGRATION
# ═══════════════════════════════════════════════════════════════════════

class SophiaHRRMemory:
    """
    Sophia 3 Memory: Assoziativer Langzeitspeicher mit HRR-Backend.
    
    Erweitert E8HadamardHRR mit:
    - Echo Records (Erinnerungen mit Kontext)
    - Temporal Decay (ältere Erinnerungen verblassen)
    - Causal Chain Recall (folge kausalen Ketten)
    """
    
    def __init__(self, hrr_engine: E8HadamardHRR, decay_rate: float = 0.001):
        self.hrr = hrr_engine
        self.decay_rate = decay_rate
        self.echo_records: List[Dict] = []
    
    def remember(self, context: str, data: Dict, importance: float = 0.5):
        """Speichere eine Erinnerung"""
        encoded = self.hrr.encode_tick(data) if isinstance(data, dict) else data
        encoded.brightness = importance
        encoded.label = context
        self.hrr.store(encoded)
        
        self.echo_records.append({
            "context": context,
            "timestamp": time.time(),
            "importance": importance,
            "vector_label": encoded.label,
        })
    
    def recall(self, query_context: str, k: int = 5) -> List[SimilarityResult]:
        """Assoziatives Recall basierend auf Kontext"""
        query_vec = self.hrr.random_vector(seed=hash(query_context) % (2**32), label=query_context)
        results = self.hrr.search(query_vec, k=k)
        
        # Temporal Decay anwenden
        now = time.time()
        for r in results:
            age_hours = (now * 1_000_000 - r.timestamp_us) / (3600 * 1_000_000)
            decay = np.exp(-self.decay_rate * age_hours)
            r.similarity *= decay
        
        results.sort(key=lambda r: r.similarity, reverse=True)
        return results
    
    def causal_chain(self, start_event: str, max_depth: int = 5) -> List[Dict]:
        """Folge einer kausalen Kette"""
        chain = []
        current = start_event
        
        for depth in range(max_depth):
            results = self.recall(f"causal:{current}→", k=3)
            if not results or results[0].similarity < 0.3:
                break
            
            best = results[0]
            chain.append({
                "depth": depth,
                "event": current,
                "next": best.label,
                "strength": best.similarity,
            })
            current = best.label
        
        return chain


# ═══════════════════════════════════════════════════════════════════════
# NEURAXON DECISION INTEGRATION
# ═══════════════════════════════════════════════════════════════════════

class NeurAxonHRRDecision:
    """
    NeurAxon Integration: Entscheidungsfindung basierend auf HRR-Memory.
    
    Nimmt aktuelle Marktdaten, sucht ähnliche historische Patterns,
    und trifft gewichtete Entscheidungen.
    """
    
    def __init__(self, sophia: SophiaHRRMemory):
        self.sophia = sophia
        self.decision_history: List[Dict] = []
    
    def decide(self, current_tick: Dict, strategies: List[str]) -> Dict:
        """
        Trifft eine Entscheidung basierend auf:
        1. Aktuellem Tick
        2. Ähnlichen historischen States
        3. Kausalen Ketten
        4. Strategie-Gewichten
        """
        # Kodiere aktuellen Tick
        current_vec = self.sophia.hrr.encode_tick(current_tick)
        
        # Finde ähnliche historische States
        similar = self.sophia.hrr.search(current_vec, k=10)
        
        # Bewerte Strategien
        scores = {}
        for strategy in strategies:
            # Suche historische Ergebnisse dieser Strategie
            strat_results = self.sophia.recall(f"strategy:{strategy}", k=5)
            if strat_results:
                scores[strategy] = sum(r.similarity * r.similarity for r in strat_results) / len(strat_results)
            else:
                scores[strategy] = 0.5  # Default
        
        # Beste Strategie
        best_strategy = max(scores, key=scores.get) if scores else strategies[0]
        
        decision = {
            "timestamp": time.time(),
            "strategy": best_strategy,
            "confidence": scores.get(best_strategy, 0.0),
            "similar_states": len(similar),
            "all_scores": scores,
        }
        
        self.decision_history.append(decision)
        return decision


if __name__ == "__main__":
    # Schnelltest
    logging.basicConfig(level=logging.INFO)
    
    print("=" * 60)
    print("E8-Hadamard HRR Engine — Schnelltest")
    print("=" * 60)
    
    # Teste alle Algebra-Varianten
    for algebra in AlgebraType:
        config = HRRVariantConfig(dimension=1024, algebra=algebra)
        engine = E8HadamardHRR(config)
        
        # Basis-Operationen
        a = engine.random_vector(seed=42, label="test_a")
        b = engine.random_vector(seed=43, label="test_b")
        
        bound = engine.bind(a, b)
        unbound = engine.unbind(bound.bound, b)
        recovery_sim = engine.similarity(a, unbound)
        
        # Benchmark
        metrics = engine.benchmark()
        
        print(f"\n{algebra.value}:")
        print(f"  Recovery Similarity: {recovery_sim:.4f}")
        print(f"  Recon Error: {metrics.reconstruction_error:.4f}")
        print(f"  Bind Latency: {metrics.bind_latency_us:.1f} μs")
        print(f"  GPU Score: {metrics.gpu_acceleration_score:.2f}")
        print(f"  Total Score: {metrics.total_score:.4f}")
    
    print("\n" + "=" * 60)
    print("Sophia 3 Memory Test")
    print("=" * 60)
    
    config = HRRVariantConfig(dimension=1024, algebra=AlgebraType.CIRCULAR_CONV)
    engine = E8HadamardHRR(config)
    sophia = SophiaHRRMemory(engine)
    
    # Speichere ein paar Erinnerungen
    sophia.remember("ETH pump event", {"price": 4000, "volume": 5000000, "volatility": 0.3}, importance=0.9)
    sophia.remember("BTC dump event", {"price": 2000, "volume": 3000000, "volatility": 0.5}, importance=0.8)
    
    # Recall
    results = sophia.recall("ETH volatility", k=3)
    for r in results:
        print(f"  {r.label}: sim={r.similarity:.4f}")
    
    print("\nDone!")
