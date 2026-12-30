#!/usr/bin/env python3
"""
MMode Solver — JAX GPU-optimierter Port
=========================================

Port von: _legacy/jetblock_native/mmode_solver.py + hadacore_phase1/rust_core/src/topology_4d.rs

4D Riemannsche Mannigfaltigkeit für Markt-Topologie:
  x⁰ = Zeit (Block-Timestamp)
  x¹ = Preis-Spread (Arbitrage-Distanz)  
  x² = Volumen/Liquiditätstiefe
  x³ = Mempool-Druck (Gas, Pending-TX Density)

Pipeline:
  Marktdaten → TopologyBuilder → MetricTensor → GeodesicSolver → BrightnessMap
  1M Pfade → 10K (Frequenz) → 1K (Anomalie) → 100 (Kausal) → 10 (Bright)

Läuft auf: Cloud Run L4, Jetson Orin, Colab T4/A100, PC (CPU Fallback)
"""

import numpy as np
import time
import logging
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field

logger = logging.getLogger("mmode_solver")

# JAX mit CPU-Fallback
try:
    import jax
    import jax.numpy as jnp
    from jax import jit, vmap, grad
    HAS_JAX = True
    JAX_DEVICE = str(jax.devices()[0])
    logger.info(f"JAX verfügbar: {JAX_DEVICE}")
except ImportError:
    HAS_JAX = False
    JAX_DEVICE = "cpu_numpy"
    logger.info("JAX nicht verfügbar — NumPy Fallback")

MANIFOLD_DIM = 4
MAX_PATHS = 32
TOP_K_GEODESICS = 10
CURVATURE_WINDOW = 64


@dataclass
class ManifoldPoint:
    """Punkt auf der 4D Mannigfaltigkeit"""
    coords: np.ndarray  # [4] = (t, spread, liquidity, gas)
    curvature: float = 0.0
    brightness: float = 0.0
    signal_class: str = "normal"
    pair: str = "ETH-USDC"
    timestamp: float = 0.0


@dataclass
class Geodesic:
    """Geodäte (kürzester Pfad) auf der Mannigfaltigkeit"""
    points: List[ManifoldPoint] = field(default_factory=list)
    total_length: float = 0.0
    brightness: float = 0.0
    profit_potential: float = 0.0
    risk_curvature: float = 0.0
    pair: str = "ETH-USDC"


@dataclass
class MarketManifold:
    """Komplette Markt-Mannigfaltigkeit"""
    timestamp: float = 0.0
    metric: np.ndarray = field(default_factory=lambda: np.eye(4, dtype=np.float32))
    ricci_scalar: float = 0.0
    points: List[ManifoldPoint] = field(default_factory=list)
    geodesics: List[Geodesic] = field(default_factory=list)
    gravity_center: np.ndarray = field(default_factory=lambda: np.zeros(4, dtype=np.float32))
    total_paths_analyzed: int = 0
    anomaly_score: float = 0.0


class MModeSolverJAX:
    """
    Multi-Mode Topology Solver — JAX GPU-optimiert.
    
    Drei Modi:
      1. ENCODE: Marktdaten → 4D Mannigfaltigkeits-Koordinaten
      2. SOLVE:  Geodäten auf Mannigfaltigkeit finden
      3. INJECT: Geodäten-Info als Features zurückgeben
    """
    
    def __init__(
        self,
        n_paths: int = MAX_PATHS,
        n_geodesics: int = TOP_K_GEODESICS,
        curvature_window: int = CURVATURE_WINDOW,
        use_jax: bool = True,
    ):
        self.n_paths = n_paths
        self.n_geodesics = n_geodesics
        self.curvature_window = curvature_window
        self.use_jax = use_jax and HAS_JAX
        
        # Lernbare Parameter (metrischer Tensor)
        self._metric_weights = np.eye(4, dtype=np.float32)
        self._metric_bias = np.zeros((4, 4), dtype=np.float32)
        
        # History für gleitende Berechnung
        self._history: List[np.ndarray] = []
        self._manifold_cache: Optional[MarketManifold] = None
        
        # Statistiken
        self.total_ticks_processed = 0
        self.total_geodesics_found = 0
        self.total_anomalies = 0
        
        if self.use_jax:
            self._jit_compute_metric = jit(self._compute_metric_jax)
            self._jit_compute_geodesics = jit(self._compute_geodesics_jax)
            logger.info(f"MMode Solver initialisiert (JAX: {JAX_DEVICE})")
        else:
            logger.info("MMode Solver initialisiert (NumPy CPU)")
    
    # ═══════════════════════════════════════════════════════════════
    # MODE 1: ENCODE — Marktdaten → 4D Koordinaten
    # ═══════════════════════════════════════════════════════════════
    
    def encode_ticks(self, ticks: List[Dict]) -> np.ndarray:
        """
        Konvertiert Markt-Ticks in 4D Mannigfaltigkeits-Koordinaten.
        
        Returns: [N, 4] Array mit normalisierten Koordinaten
        """
        if not ticks:
            return np.zeros((0, 4), dtype=np.float32)
        
        N = len(ticks)
        coords = np.zeros((N, 4), dtype=np.float32)
        
        for i, tick in enumerate(ticks):
            # x⁰ = normalisierte Zeit
            coords[i, 0] = tick.get("timestamp", time.time()) % 86400 / 86400.0
            # x¹ = Preis-Spread (als Proxy: Volatilität)
            coords[i, 1] = min(tick.get("spread", 0.01), 1.0)
            # x² = Volumen (log-normalisiert)
            vol = max(tick.get("volume", 1.0), 1.0)
            coords[i, 2] = min(np.log10(vol) / 10.0, 1.0)
            # x³ = Mempool-Druck / Gas
            coords[i, 3] = min(tick.get("mempool_pressure", 0.5), 1.0)
        
        self.total_ticks_processed += N
        return coords
    
    # ═══════════════════════════════════════════════════════════════
    # MODE 2: SOLVE — Geodäten + Metrischer Tensor
    # ═══════════════════════════════════════════════════════════════
    
    def solve(self, coords: np.ndarray) -> MarketManifold:
        """
        Hauptfunktion: Berechnet Mannigfaltigkeit + Geodäten.
        
        Input: [N, 4] Koordinaten
        Returns: MarketManifold mit Metrik, Geodäten, Anomalien
        """
        t0 = time.time()
        N = coords.shape[0]
        
        if N < 3:
            return MarketManifold()
        
        # 1. Metrischer Tensor berechnen
        if self.use_jax:
            metric = np.array(self._jit_compute_metric(jnp.array(coords)))
        else:
            metric = self._compute_metric_numpy(coords)
        
        # 2. Ricci-Skalar (vereinfacht: Determinante der Metrik)
        ricci = float(np.linalg.det(metric))
        
        # 3. Schwerpunkt
        gravity_center = coords.mean(axis=0)
        
        # 4. Krümmung pro Punkt
        curvatures = self._compute_curvatures(coords, metric)
        
        # 5. Geodäten finden (Top-K hellste Pfade)
        if self.use_jax:
            geo_data = np.array(self._jit_compute_geodesics(
                jnp.array(coords), jnp.array(metric), jnp.array(curvatures)
            ))
        else:
            geo_data = self._compute_geodesics_numpy(coords, metric, curvatures)
        
        # 6. Geodäten als Objekte
        geodesics = []
        for i in range(min(self.n_geodesics, geo_data.shape[0])):
            g = Geodesic(
                total_length=float(geo_data[i, 0]),
                brightness=float(geo_data[i, 1]),
                profit_potential=float(geo_data[i, 2]),
                risk_curvature=float(geo_data[i, 3]),
            )
            geodesics.append(g)
        
        # 7. Anomalie-Score
        anomaly_score = self._compute_anomaly_score(curvatures, ricci)
        if anomaly_score > 0.7:
            self.total_anomalies += 1
        
        self.total_geodesics_found += len(geodesics)
        
        manifold = MarketManifold(
            timestamp=time.time(),
            metric=metric,
            ricci_scalar=ricci,
            geodesics=geodesics,
            gravity_center=gravity_center,
            total_paths_analyzed=N * (N - 1) // 2,
            anomaly_score=anomaly_score,
        )
        
        self._manifold_cache = manifold
        duration = time.time() - t0
        logger.debug(f"MMode Solve: {N} Punkte, {len(geodesics)} Geodäten, "
                     f"Ricci={ricci:.4f}, Anomaly={anomaly_score:.3f} [{duration*1000:.1f}ms]")
        
        return manifold
    
    # ═══════════════════════════════════════════════════════════════
    # MODE 3: INJECT — Features für HRR/Downstream
    # ═══════════════════════════════════════════════════════════════
    
    def extract_features(self, manifold: Optional[MarketManifold] = None) -> Dict[str, Any]:
        """
        Extrahiert Features aus der Mannigfaltigkeit für HRR-Encoding.
        
        Returns: Dict mit skalierbaren Features
        """
        m = manifold or self._manifold_cache
        if m is None:
            return {"ricci_scalar": 0.0, "anomaly_score": 0.0, "n_bright_geodesics": 0}
        
        bright = [g for g in m.geodesics if g.brightness > 0.5]
        profitable = [g for g in m.geodesics if g.profit_potential > 0.3]
        
        return {
            "ricci_scalar": m.ricci_scalar,
            "anomaly_score": m.anomaly_score,
            "gravity_center": m.gravity_center.tolist(),
            "metric_det": float(np.linalg.det(m.metric)),
            "metric_trace": float(np.trace(m.metric)),
            "n_bright_geodesics": len(bright),
            "n_profitable_geodesics": len(profitable),
            "avg_brightness": float(np.mean([g.brightness for g in m.geodesics])) if m.geodesics else 0.0,
            "max_profit_potential": max((g.profit_potential for g in m.geodesics), default=0.0),
            "avg_risk_curvature": float(np.mean([g.risk_curvature for g in m.geodesics])) if m.geodesics else 0.0,
            "total_paths": m.total_paths_analyzed,
        }
    
    def full_pipeline(self, ticks: List[Dict]) -> Dict[str, Any]:
        """Komplette Pipeline: Ticks → Encode → Solve → Features"""
        coords = self.encode_ticks(ticks)
        manifold = self.solve(coords)
        features = self.extract_features(manifold)
        features["n_ticks"] = len(ticks)
        features["timestamp"] = time.time()
        return features
    
    # ═══════════════════════════════════════════════════════════════
    # JAX KERNELS
    # ═══════════════════════════════════════════════════════════════
    
    @staticmethod
    def _compute_metric_jax(coords):
        """JAX: Metrischer Tensor g_μν aus Kovarianzmatrix"""
        centered = coords - coords.mean(axis=0)
        cov = (centered.T @ centered) / max(coords.shape[0] - 1, 1)
        # Regularisierung
        metric = cov + 0.01 * jnp.eye(MANIFOLD_DIM)
        return metric
    
    @staticmethod
    def _compute_geodesics_jax(coords, metric, curvatures):
        """JAX: Geodäten als kürzeste Pfade (approximiert via Metrik-Distanzen)"""
        N = coords.shape[0]
        K = min(TOP_K_GEODESICS, N - 1)
        
        # Paarweise Distanzen mit Metrik
        diffs = coords[:K+1] - coords[0:1]  # Simplifiziert: vom Schwerpunkt
        metric_inv = jnp.linalg.inv(metric + 0.01 * jnp.eye(4))
        
        # Geodätische Distanz: d² = (x-y)ᵀ g⁻¹ (x-y)
        distances = jnp.sqrt(jnp.einsum('ij,jk,ik->i', diffs, metric_inv, diffs) + 1e-8)
        brightness = 1.0 / (distances + 1e-6)
        
        # Profit potential aus Krümmung
        profit = curvatures[:K+1] * brightness[:K+1]
        risk = jnp.abs(curvatures[:K+1])
        
        # [K, 4]: length, brightness, profit, risk
        result = jnp.stack([distances[:K], brightness[:K], profit[:K], risk[:K]], axis=-1)
        
        # Sortiere nach Brightness (absteigend)
        sort_idx = jnp.argsort(-brightness[:K])
        return result[sort_idx]
    
    # ═══════════════════════════════════════════════════════════════
    # NUMPY FALLBACK
    # ═══════════════════════════════════════════════════════════════
    
    def _compute_metric_numpy(self, coords: np.ndarray) -> np.ndarray:
        """NumPy: Metrischer Tensor g_μν"""
        centered = coords - coords.mean(axis=0)
        cov = (centered.T @ centered) / max(coords.shape[0] - 1, 1)
        return cov + 0.01 * np.eye(MANIFOLD_DIM, dtype=np.float32)
    
    def _compute_geodesics_numpy(
        self, coords: np.ndarray, metric: np.ndarray, curvatures: np.ndarray
    ) -> np.ndarray:
        """NumPy: Geodäten-Berechnung"""
        N = coords.shape[0]
        K = min(self.n_geodesics, N - 1)
        
        center = coords.mean(axis=0)
        diffs = coords[:K+1] - center
        metric_inv = np.linalg.inv(metric + 0.01 * np.eye(4))
        
        distances = np.sqrt(np.einsum('ij,jk,ik->i', diffs, metric_inv, diffs) + 1e-8)
        brightness = 1.0 / (distances + 1e-6)
        profit = curvatures[:K+1] * brightness[:K+1]
        risk = np.abs(curvatures[:K+1])
        
        result = np.stack([distances[:K], brightness[:K], profit[:K], risk[:K]], axis=-1)
        sort_idx = np.argsort(-brightness[:K])
        return result[sort_idx]
    
    def _compute_curvatures(self, coords: np.ndarray, metric: np.ndarray) -> np.ndarray:
        """Berechnet Krümmung pro Punkt (approximiert via lokale Abweichung)"""
        N = coords.shape[0]
        curvatures = np.zeros(N, dtype=np.float32)
        
        metric_inv = np.linalg.inv(metric + 0.01 * np.eye(4))
        center = coords.mean(axis=0)
        
        for i in range(N):
            diff = coords[i] - center
            dist = float(diff @ metric_inv @ diff)
            curvatures[i] = 1.0 / (dist + 0.1)  # Höhere Krümmung = näher am Schwerpunkt
        
        # Normalisiere
        max_c = curvatures.max()
        if max_c > 0:
            curvatures /= max_c
        
        return curvatures
    
    def _compute_anomaly_score(self, curvatures: np.ndarray, ricci: float) -> float:
        """Anomalie-Score: Hohe Krümmung + ungewöhnlicher Ricci = Anomalie"""
        if len(curvatures) == 0:
            return 0.0
        
        std = float(np.std(curvatures))
        max_c = float(np.max(curvatures))
        
        # Anomalie = hohe Varianz + extreme Krümmung + ungewöhnliche Determinante
        score = 0.0
        score += min(std * 2, 0.3)
        score += min(max_c * 0.3, 0.3)
        score += min(abs(ricci - 1.0) * 0.4, 0.4)
        
        return min(score, 1.0)
    
    def get_stats(self) -> Dict:
        return {
            "total_ticks": self.total_ticks_processed,
            "total_geodesics": self.total_geodesics_found,
            "total_anomalies": self.total_anomalies,
            "device": JAX_DEVICE if self.use_jax else "cpu_numpy",
            "cached_manifold": self._manifold_cache is not None,
        }
