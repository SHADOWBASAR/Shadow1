---
applyTo: "**/*.move,**/*.toml,**/*.json"
---

Bei Move-Dateien und Security-Artefakten (Zwei-Welten-Architektur Project SHADOW):
- Immer historisches Domain-Wissen (`move-auditor`, MVD v3.0, MoveScanner 12 Typen, DxD-Labs, Gruppe 1–3) + neue Protokolle und Assets (NAVI Prime, Cetus, Suilend, Scallop, DeepBook v3) berücksichtigen.
- Kandidaten ausschließlich als strukturierte JSON-Artefakte mit Provenance (`source_ref`, `package_digest`, `assertion_status`) ausgeben.
- Jeder Kandidat benötigt `needs_sandbox_validation: true` und muss das 5-Stufen Anti-False-Positive Gate (inkl. unabhängiger Zweit-Solver-Familie) durchlaufen.
- Keine autonome Exploit-Code-Generierung oder Live-Mainnet-Interaktion durch Cloud-Agents.
- Isolierte Ausführung, Concolic Fuzzing (Belobog/Movy), formale Beweise (`sui-prover`/Z3/cvc5) und `PARALLAX sui-fork` Replays laufen ausschließlich in der abgekapselten Sandbox-Welt.
