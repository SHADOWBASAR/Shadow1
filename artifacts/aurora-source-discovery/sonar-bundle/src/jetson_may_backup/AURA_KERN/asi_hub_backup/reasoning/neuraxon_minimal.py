#!/usr/bin/env python3
"""
NeurAxon Minimal — Trinary Consensus Gate
==========================================

Schnellster Decision Maker:
  - GO: Execute strategy
  - HOLD: Wait for clarity  
  - ABORT: Risk too high

< 200μs Latenz für Echtzeit-Entscheidungen.
"""

import numpy as np
from typing import Dict, List, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger("neuraxon")


class NeurAxonMinimal:
    """
    NeurAxon: Trinary Neural Consensus.
    
    Ultra-low-latency decision gate für MEV/Trading.
    """
    
    def __init__(self, 
                 threshold_go: float = 0.65,
                 threshold_abort: float = 0.35):
        
        self.threshold_go = threshold_go
        self.threshold_abort = threshold_abort
        
        # Weights für Subsysteme
        self.subsystem_weights = {
            "tenet": 0.25,
            "tfh": 0.15,
            "topology": 0.15,
            "mev": 0.20,
            "mmode": 0.15,
            "sophia": 0.10
        }
        
        # Historie
        self.decision_history: List[Tuple[str, float]] = []
        
        logger.info(f"NeurAxon: GO>{threshold_go}, ABORT<{threshold_abort}")
    
    def integrated_decision(self, subsystem_scores: Dict[str, float]) -> str:
        """
        Trinary Decision aus allen Subsystem-Scores.
        
        Args:
            subsystem_scores: Dict mit Scores von allen Subsystemen
            
        Returns:
            "GO", "HOLD", oder "ABORT"
        """
        # Gewichtete Summe
        weighted_score = 0
        total_weight = 0
        
        for name, score in subsystem_scores.items():
            weight = self.subsystem_weights.get(name, 0.1)
            weighted_score += score * weight
            total_weight += weight
        
        if total_weight > 0:
            weighted_score /= total_weight
        
        # Trinary Decision
        if weighted_score >= self.threshold_go:
            decision = "GO"
        elif weighted_score <= self.threshold_abort:
            decision = "ABORT"
        else:
            decision = "HOLD"
        
        # Speichere
        self.decision_history.append((decision, weighted_score))
        
        # Limit history
        if len(self.decision_history) > 1000:
            self.decision_history = self.decision_history[-500:]
        
        return decision
    
    def quick_vote(self, 
                   scores: List[float], 
                   labels: List[str] = None) -> Tuple[str, float]:
        """
        Schnelle Abstimmung über mehrere Scores.
        
        Returns:
            (decision, confidence)
        """
        if not scores:
            return "HOLD", 0.5
        
        # Durchschnitt
        avg_score = np.mean(scores)
        std_score = np.std(scores)
        
        # Konsens = niedrige Std
        consensus_strength = 1.0 - min(1.0, std_score / (avg_score + 1e-8))
        
        if labels:
            # Zähle Labels
            label_counts = {}
            for label in labels:
                label_counts[label] = label_counts.get(label, 0) + 1
            
            winner = max(label_counts, key=label_counts.get)
            confidence = label_counts[winner] / len(labels)
            
            return winner, confidence
        
        # Numerische Entscheidung
        if avg_score > 0.7 and consensus_strength > 0.6:
            return "GO", consensus_strength
        elif avg_score < 0.3 and consensus_strength > 0.6:
            return "ABORT", consensus_strength
        else:
            return "HOLD", 0.5
    
    def get_decision_stats(self) -> Dict:
        """Statistik über Entscheidungen"""
        if not self.decision_history:
            return {}
        
        decisions = [d[0] for d in self.decision_history]
        scores = [d[1] for d in self.decision_history]
        
        return {
            "total_decisions": len(decisions),
            "go_count": decisions.count("GO"),
            "hold_count": decisions.count("HOLD"),
            "abort_count": decisions.count("ABORT"),
            "avg_score": np.mean(scores),
            "recent_bias": np.mean(scores[-10:]) if len(scores) >= 10 else np.mean(scores)
        }
