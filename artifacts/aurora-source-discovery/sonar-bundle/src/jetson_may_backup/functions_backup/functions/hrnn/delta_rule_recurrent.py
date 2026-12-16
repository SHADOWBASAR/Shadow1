"""Gated Delta Rule Recurrent Network for LCOF variant research.

Implements a recurrent cell inspired by the delta rule with:
  - FP32 state maintenance (no precision loss over long sequences)
  - BF16-compatible matrix multiplications (for GPU efficiency)
  - Gated write/erase mechanism for selective memory updates
"""

from __future__ import annotations

import numpy as np


class DeltaRuleCell:
    """Gated Delta Rule recurrent cell.

    State update rule:
        δ = target - current_retrieval
        gate_w = σ(W_g [x, h])        # write gate
        gate_e = σ(W_e [x, h])        # erase gate
        M' = M + gate_w ⊗ (key ⊗ δ^T) - gate_e ⊗ M
        h' = tanh(M' @ query + b)

    The delta rule learns to associate keys with values and
    corrects errors via the delta (prediction error) signal.
    """

    def __init__(
        self,
        input_dim: int = 256,
        hidden_dim: int = 256,
        memory_slots: int = 64,
        seed: int = 42,
    ):
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.memory_slots = memory_slots

        rng = np.random.default_rng(seed)
        scale = np.sqrt(2.0 / (input_dim + hidden_dim))

        self.W_key = rng.standard_normal((memory_slots, input_dim + hidden_dim)) * scale
        self.W_query = rng.standard_normal((memory_slots, input_dim + hidden_dim)) * scale
        self.W_value = rng.standard_normal((hidden_dim, input_dim + hidden_dim)) * scale
        self.W_gate_w = rng.standard_normal((memory_slots, input_dim + hidden_dim)) * scale
        self.W_gate_e = rng.standard_normal((memory_slots, input_dim + hidden_dim)) * scale
        self.b_out = np.zeros(hidden_dim)

        self.M = np.zeros((memory_slots, hidden_dim), dtype=np.float64)

    def _sigmoid(self, x: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-np.clip(x, -500, 500)))

    def reset_memory(self) -> None:
        """Reset the external memory matrix to zeros."""
        self.M = np.zeros(
            (self.memory_slots, self.hidden_dim), dtype=np.float64
        )

    def forward(self, x: np.ndarray, h_prev: np.ndarray) -> np.ndarray:
        """Single step of the delta rule cell.

        Args:
            x: (input_dim,) input vector.
            h_prev: (hidden_dim,) previous hidden state.

        Returns:
            (hidden_dim,) new hidden state.
        """
        combined = np.concatenate([x, h_prev])

        key = np.tanh(self.W_key @ combined)
        query = np.tanh(self.W_query @ combined)
        target_value = np.tanh(self.W_value @ combined)

        current_retrieval = self.M.T @ query
        delta = target_value - current_retrieval

        gate_w = self._sigmoid(self.W_gate_w @ combined)
        gate_e = self._sigmoid(self.W_gate_e @ combined)

        write_update = np.outer(gate_w * key, delta)
        erase_update = (gate_e.reshape(-1, 1)) * self.M

        self.M = self.M + write_update - erase_update * 0.01

        h_new = np.tanh(self.M.T @ query + self.b_out)
        return h_new


class DeltaRuleRecurrent:
    """Multi-layer gated delta rule recurrent network.

    Stacks multiple DeltaRuleCell layers for deeper temporal modeling.
    Maintains FP64 state for numerical stability over long sequences.
    """

    def __init__(
        self,
        input_dim: int = 256,
        hidden_dim: int = 256,
        num_layers: int = 2,
        memory_slots: int = 64,
    ):
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers

        self.cells = [
            DeltaRuleCell(
                input_dim=input_dim if i == 0 else hidden_dim,
                hidden_dim=hidden_dim,
                memory_slots=memory_slots,
                seed=42 + i,
            )
            for i in range(num_layers)
        ]

    def reset(self) -> None:
        """Reset all cell memories."""
        for cell in self.cells:
            cell.reset_memory()

    def forward_sequence(
        self, inputs: list[np.ndarray]
    ) -> tuple[list[np.ndarray], np.ndarray]:
        """Process a sequence of inputs.

        Args:
            inputs: List of (input_dim,) vectors.

        Returns:
            (all_outputs, final_hidden) where all_outputs is a list
            of hidden states and final_hidden is the last state.
        """
        hidden_states = [
            np.zeros(self.hidden_dim, dtype=np.float64)
            for _ in range(self.num_layers)
        ]

        all_outputs: list[np.ndarray] = []

        for x in inputs:
            current_input = x
            for layer_idx, cell in enumerate(self.cells):
                hidden_states[layer_idx] = cell.forward(
                    current_input, hidden_states[layer_idx]
                )
                current_input = hidden_states[layer_idx]

            all_outputs.append(hidden_states[-1].copy())

        return all_outputs, hidden_states[-1]

    def forward_single(
        self,
        x: np.ndarray,
        hidden_states: list[np.ndarray] | None = None,
    ) -> tuple[np.ndarray, list[np.ndarray]]:
        """Process a single time step (for online/streaming use).

        Args:
            x: (input_dim,) input vector.
            hidden_states: Previous hidden states per layer.

        Returns:
            (output, new_hidden_states).
        """
        if hidden_states is None:
            hidden_states = [
                np.zeros(self.hidden_dim, dtype=np.float64)
                for _ in range(self.num_layers)
            ]

        current_input = x
        new_states = []
        for layer_idx, cell in enumerate(self.cells):
            h = cell.forward(current_input, hidden_states[layer_idx])
            new_states.append(h)
            current_input = h

        return new_states[-1], new_states
