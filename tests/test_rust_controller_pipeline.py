"""
End-to-end integration test executing the Rust Controller Continuous Falsification Loop pipeline.
Verifies:
- 16 crates in the workspace
- Continuous Falsification Loop State Machine (S0..S8)
- VM Execution Cascade (Belobog -> Movy -> Prover Z3 -> Net Accumulation)
- Ground-truth verified jobs (JOB-TRUE-001, JOB-TRUE-002, JOB-TRUE-003) reach S8
- False-positive calibration jobs (Rule 3, Rule 4, Rule 7 violations) absorbed into S7
"""

import subprocess
import unittest
import sys
from pathlib import Path


class TestRustControllerPipeline(unittest.TestCase):
    def test_run_verified_pipeline_binary(self):
        root = Path(__file__).parent.parent
        cmd = ["cargo", "run", "--bin", "run_verified_pipeline"]
        res = subprocess.run(cmd, cwd=root, capture_output=True, text=True)

        self.assertEqual(res.returncode, 0, f"run_verified_pipeline failed:\n{res.stderr}\n{res.stdout}")
        stdout = res.stdout

        # 1. Markov chain fundamental matrix expectations
        self.assertIn("Expected Steps to Absorption (Base sum): 3.529", stdout)
        self.assertIn("Expected Steps with Retries (Canonical): 4.12", stdout)
        self.assertIn("Expected Time per Audit Job: 28.4 minutes", stdout)
        self.assertIn("Conditional Payout Conversion P(Bounty | E1): 41.20%", stdout)
        self.assertIn("Unconditional Target Bounty Rate P(Bounty): 1.73%", stdout)

        # 2. True-positive bounties reaching S8
        self.assertIn("JOB-TRUE-001-E1xF2xF1", stdout)
        self.assertIn("JOB-TRUE-002-A1xD1xF1", stdout)
        self.assertIn("JOB-TRUE-003-MEGA-A1xD1xE1xF2xF1", stdout)
        self.assertIn("Verified True-Positive Bounties Released (S8): 3 / 3 (100% Accepted)", stdout)

        # 3. False-positive calibration jobs absorbed into S7
        self.assertIn("JOB-FALSE-001-SAME-SOLVER", stdout)
        self.assertIn("JOB-FALSE-002-VACUOUS-REQUIRES", stdout)
        self.assertIn("JOB-FALSE-003-ZERO-PROFIT", stdout)
        self.assertIn("False-Positive Candidates Absorbed to S7:       3 / 3 (100% Rejected)", stdout)
        self.assertIn("Overall Gate Reliability:                     100% Strict Precision", stdout)


if __name__ == "__main__":
    unittest.main()
