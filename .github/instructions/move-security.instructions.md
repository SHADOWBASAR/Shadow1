---
applyTo: "**/*.move,**/*.toml,**/*.json"
---

Bei Move-Dateien und Security-Artefakten (Zwei-Welten-Architektur Project SHADOW):
- Immer historisches Domain-Wissen (`move-auditor`, MVD v3.0, MoveScanner 12 Typen, DxD-Labs, Gruppe 1–3) + neue Protokolle und Assets (NAVI Prime, Cetus, Suilend, Scallop, DeepBook v3) berücksichtigen.
- **Schema-Abgrenzung:** `.github/schemas/*.json` (geschlossene Schemas, inkl. `candidate-finding.schema.json`) gelten ausschließlich für **externe Offline-Disclosure-Pakete** — dort keine nicht-schemakonformen Zusatzfelder wie `needs_sandbox_validation` hinzufügen. Aktive interne V13-Laufzeitverträge und Ausführungskandidaten auf GCP `shadow-control` folgen ausschließlich `config/system-contracts.json` (mit Provenance `source_ref`, `package_digest`, `assertion_status` und Anti-False-Positive-Gate inkl. unabhängiger Zweit-Solver-Familie sowie strikter Trennung von technischer Reproduktion `E2` und wirtschaftlicher Priorisierung `Gate C / E3 > $100`).
- Keine autonome Exploit-Code-Generierung oder Live-Mainnet-Interaktion durch Cloud-Agents.
- Isolierte Ausführung, Concolic Fuzzing (Movy), formale Beweise (`sui-prover`/Z3/cvc5) und `PARALLAX sui-fork` Replays laufen ausschließlich in der abgekapselten Sandbox-Welt auf `shadow-control`.
