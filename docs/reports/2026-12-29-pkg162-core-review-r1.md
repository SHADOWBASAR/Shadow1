# PKG162 — hashgebundener Kernreview r1

Koordinator-Zusammenfassung der unabhängigen Astra-Schlussmeldung; kein Release- oder Deployment-GO.

- VM2-Staging: `/srv/shadow/staging/pkg162-unified-20261229/repo`, Branch `feat/pkg161-162-unified`, Basis `56d5a0b3405e8de6d2ace829f735f929f68fa5b6` plus eingefrorene Änderungen.
- Freeze-Manifest: `docs/reports/2026-12-29-pkg162-core-review-freeze-r1.json`, SHA256 `c861fe780d3b58831a5d7ad046e538284db255ed4f4a5fcb736d2eb69334887c`.
- Astra: 15/15 Quellhashes vor und nach Review identisch; eigene AST-/SQLite-:memory:-Gegenproben RC0, SSH-Abschluss RC0. Kein Cargo, keine Datei-/DB-/Service-Mutation.
- Übernommener und loghash-verifizierter PID508-Nachweis: 140 PASS in 20.78s, pytest RC0. Dies ist keine Full-Loop-Abnahme.

## Urteile
- A: Bedingtes GO nur für nichtproduktiven Entwicklungs-/Sicherungscheckpoint mit dokumentierten offenen Punkten.
- B: NO-GO für E1-VM-Aktivierung des r1 wegen R1–R4; danach weiterhin Build/G0, Quellcommit, Backup und strikte Rollenbindung.
- C: E2/E3 und ungeprüfte Algebra OFF/NO-GO. Gate B ist keine Voraussetzung für den notwendigen E1-Forschungsbetrieb.

## Gezielte Restfehler
1. **R1:** Orchestrator-Single-SAT-Helper erzeugt unberechtigtes E2 (kein Caller im Review gefunden); der tatsächlich verdrahtete Collector erzeugt E2 aus einem einzelnen Sui-Prover-Counterexample. Gemeinsamer Feed/Graph-Sink übernimmt Tiers ohne autoritativen Witness-/Control-Readback. Producer und Sink fail-closed korrigieren; E1-Kandidatenfluss erhalten.
2. **R2:** Drain-Cursor überspringt fehlgeschlagene Zeile 1, wenn Zeile 2 verarbeitet ist. Nur über lückenlos konsumiertes Präfix vorziehen oder ein dauerhaftes Retry-Set führen.
3. **R3:** Recovery endet nach 4096 Records; Coalesce-Version am alten Offset wird vom Reader verpasst; Kapazitätsprüfung fehlt bei Coalesce/NeverDrop. Vollständige Pagination, version-/ACK-basierter Read und echte Backpressure vor Annahme. Keine Löschung alter Evidenz; SQLite-NORMAL nicht als Powerloss-ACK-Garantie ausgeben.
4. **R4:** Direkte Movy-Follow-ups in main.rs umgehen Rollenprüfung; leere Eligibility öffnet alte Base-Arme; genereller Spawn-Chokepoint fehlt. VM2=0 gilt auch für Non-Fuzz-One-shots. Movy-Test-Mapping muss typgebunden `<type>/object` statt `param=object` sein.
5. **R5 (kein eigenständiger E1-Fuzz-Blocker):** B/D-Schema plus selbst erzeugter Hash ist keine autoritative Aktivierungsfreigabe. Python compare_control akzeptiert fehlende Bindungen. Bibliotheken bleiben deaktiviert; keine Algebra-/E2-Freigabe ableiten.

## Umsetzung nach Abschluss der Nachhashprüfung
- Orchestrator-Owner: R1-Producer, ausschließlich eigener Python-/Regressionstest-Scope.
- Knowledge-Owner: R1-Sink + R2/R3, ein Writer für dieselbe Edge-Datei.
- Framework-Owner: R4 in main.rs/vm_execution_bridge.rs/scheduler.rs und gezielte Native-Verträge.
- Keine neue Feature-/Vollplanwelle. Nächster Review ausschließlich auf konsistentem r2-Manifest.
- SonarCloud: Runnervertrag wird separat getestet; fehlendes GitHub-Secret SONAR_TOKEN bleibt offen. Manuelle Hinterlegung wurde nicht bestätigt; kein CI-Erfolg behauptet.

**E2=0 · E3=0 · full_loop_accepted=false · 0 Mainnet-TX.**
