"""Topological Hierarchical RNN for LCOF variant research.

Processes data hierarchically along simplex layers:
  0-cells (nodes) → 1-cells (edges) → 2-cells (faces)

Each hierarchy level has its own RNN cell, and information
flows upward via HRR binding for compositional encoding.
"""

from __future__ import annotations

import numpy as np

from ..gnn.message_passing_hrr import circular_conv


class TopoRNNCell:
    """A single GRU-like RNN cell with HRR-aware gating."""

    def __init__(self, input_dim: int, hidden_dim: int, seed: int = 42):
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim

        rng = np.random.default_rng(seed)
        scale = np.sqrt(2.0 / (input_dim + hidden_dim))

        self.W_z = rng.standard_normal((hidden_dim, input_dim + hidden_dim)) * scale
        self.W_r = rng.standard_normal((hidden_dim, input_dim + hidden_dim)) * scale
        self.W_h = rng.standard_normal((hidden_dim, input_dim + hidden_dim)) * scale
        self.b_z = np.zeros(hidden_dim)
        self.b_r = np.zeros(hidden_dim)
        self.b_h = np.zeros(hidden_dim)

    def _sigmoid(self, x: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-np.clip(x, -500, 500)))

    def forward(self, x: np.ndarray, h_prev: np.ndarray) -> np.ndarray:
        """Single step: (input, prev_hidden) -> new_hidden."""
        combined = np.concatenate([x, h_prev])
        z = self._sigmoid(self.W_z @ combined + self.b_z)
        r = self._sigmoid(self.W_r @ combined + self.b_r)
        combined_r = np.concatenate([x, r * h_prev])
        h_tilde = np.tanh(self.W_h @ combined_r + self.b_h)
        return (1 - z) * h_prev + z * h_tilde


class TopoHRNN:
    """Hierarchical RNN operating on simplex layer hierarchy.

    Architecture:
      Level 0 (nodes):  GRU processes node features sequentially
      Level 1 (edges):  GRU processes edge features, initialized from
                        HRR-bound node pair states
      Level 2 (faces):  GRU processes face features, initialized from
                        HRR-bound edge triple states

    The final output is a composition of all hierarchy levels.
    """

    def __init__(
        self,
        input_dim: int = 256,
        hidden_dim: int = 256,
        num_levels: int = 3,
    ):
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.num_levels = num_levels

        self.cells = [
            TopoRNNCell(input_dim, hidden_dim, seed=42 + i)
            for i in range(num_levels)
        ]

    def _process_level(
        self,
        cell: TopoRNNCell,
        sequences: list[np.ndarray],
        init_hidden: np.ndarray | None = None,
    ) -> list[np.ndarray]:
        """Process a sequence of feature vectors through one RNN level.

        Args:
            cell: The RNN cell for this level.
            sequences: List of feature vectors to process sequentially.
            init_hidden: Optional initial hidden state.

        Returns:
            List of hidden states after processing each input.
        """
        h = init_hidden if init_hidden is not None else np.zeros(
            self.hidden_dim, dtype=np.float64
        )
        outputs = []
        for x in sequences:
            if x.shape[0] != self.input_dim:
                pad = np.zeros(self.input_dim)
                pad[: min(len(x), self.input_dim)] = x[: self.input_dim]
                x = pad
            h = cell.forward(x, h)
            outputs.append(h.copy())
        return outputs

    def forward(
        self,
        node_features: np.ndarray,
        edge_index: np.ndarray | None = None,
        face_index: np.ndarray | None = None,
    ) -> np.ndarray:
        """Forward pass through the topological hierarchy.

        Args:
            node_features: (N, input_dim) node feature matrix.
            edge_index: (E, 2) edge index pairs. If None, process nodes only.
            face_index: (F, 3) face index triples. If None, skip level 2.

        Returns:
            (hidden_dim,) graph-level representation.
        """
        node_list = [node_features[i] for i in range(node_features.shape[0])]
        level0_states = self._process_level(self.cells[0], node_list)

        if not level0_states:
            return np.zeros(self.hidden_dim, dtype=np.float64)

        if edge_index is not None and len(edge_index) > 0 and self.num_levels > 1:
            edge_inputs = []
            for src, dst in edge_index:
                bound = circular_conv(level0_states[src], level0_states[dst])
                edge_inputs.append(bound)
            level1_states = self._process_level(
                self.cells[1], edge_inputs, init_hidden=level0_states[-1]
            )
        else:
            level1_states = level0_states

        if (
            face_index is not None
            and len(face_index) > 0
            and self.num_levels > 2
            and edge_index is not None
        ):
            face_inputs = []
            for a, b, c in face_index:
                bound = circular_conv(
                    circular_conv(level0_states[a], level0_states[b]),
                    level0_states[c],
                )
                face_inputs.append(bound)
            level2_states = self._process_level(
                self.cells[2], face_inputs, init_hidden=level1_states[-1]
            )
        else:
            level2_states = level1_states

        final = level2_states[-1] if level2_states else np.zeros(
            self.hidden_dim, dtype=np.float64
        )
        return final

    def forward_sequence(
        self,
        time_steps: list[np.ndarray],
        edge_indices: list[np.ndarray | None] | None = None,
    ) -> list[np.ndarray]:
        """Process a temporal sequence of graphs.

        Args:
            time_steps: List of (N_t, input_dim) feature matrices per time step.
            edge_indices: Optional list of edge indices per time step.

        Returns:
            List of graph-level representations per time step.
        """
        outputs = []
        for t, features in enumerate(time_steps):
            edges = edge_indices[t] if edge_indices and t < len(edge_indices) else None
            out = self.forward(features, edge_index=edges)
            outputs.append(out)
        return outputs
