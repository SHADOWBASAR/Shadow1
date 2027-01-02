# Ersin5 Produktions-Wiederaufnahme — 2027-01-01

**Status:** Teilweise produktiv mit nachgewiesener Writer→Reader→Effect-Kette. **E2=0, E3=0, full_loop_accepted=false.** Keine Mainnet-Transaktionen, keine DB-/Graph-Resets.

## 1. Verbindlicher Stand

- Beide Produktiv-Repos sind sauber auf **e636da26761a1f68223eb51bccd0c985cb2890e0**; derselbe Commit wurde auf origin, gitlab und azure zurückgelesen.
- Kanonischer Root: /srv/shadow/prod; die Kompatibilitäts-Venv ist nur ein Symlink auf /srv/shadow/prod/venv.
- VM1 20.7.147.218: Movy-Orchestrator mit --daemon, Rust-Controller und dedizierter Fork 127.0.0.1:9002; **0 PARALLAX**. Backup: /srv/shadow/prod/backups/pre-deploy-20270101T123931Z.
- VM2 20.84.49.17: PARALLAX :9002/:9005/:9006 loopback-only, orthogonale Frameworks und Graphen; **0 Movy**. Backup: /srv/shadow/prod/backups/pre-deploy-20270101T123906Z.
- Der redundante Multi-Graph-Daemon wurde mit Backup gestoppt und entfernt. Allein shadow-leontief-ucb-loop.service schreibt den Leontief-/UCB-Bus.

## 2. Bewiesene Laufzeitwirkung

1. **Native Gates:** bei beiden finalen Applies 30/30 fokussierte Linux-Tests und cargo check --workspace --locked -j2 bestanden. Die lokale Replay-/Cross-Node-Regression umfasst **66/66** bestandene Tests.
2. **Cross-Node:** zwei natürliche VM2-Transporte mit TRANSPORT_OK, BOUND und delivery.count=1 auf Generation e849b9614898131bbcf902d74fea80053db399bae82e7579b7a60063433e0162.
3. **VM1-Wirkung:** zunächst vier reale Control-Writes (EFFECT_APPLIED), danach REPLAYED mit vier Duplikat-Reads. Der frühere REPLAY_CONFLICT ist nach der Normalisierung des Komma-gruppierten Cetus-Selectors nicht mehr aufgetreten.
4. **Ladybug:** direkte Probe read_only_verified in **0,448 s**; Orcheststrator synced mit PUBLISHED Arrow und Ladybug 0.24.1. Der neu gebaute Controller ist aktiv und meldet CPG-AST bulk source_backend=ladybug sowie Ladybug-GraphHints ohne SUBPROCESS_TIMEOUT.
5. **Rust:** Release-Build bestanden; Binary-SHA-256 17308df59988e088d345ad2d3e77cfc706dde317746a27d88c9c618faea68eed.

## 3. Was weiterhin nicht abgenommen ist

- **Handoff:** lokale Base- und Jetson-Canonical-Generation werden nicht atomar publiziert. Kurze GENERATION_MISMATCH-Phasen bleiben absichtlich fail-closed; kein Guard wurde abgeschwächt und kein Deferred-Erfolg vorgetäuscht.
- **Graphentiefe:** die aktuelle VM1-Zählung enthält weiterhin AstNode=0, CfgBlock=0, TaintFlow=0, CFG_NEXT=0, DATA_DEP=0. W11, kognitive Brücken und Neo4j-L3 sind nicht abgenommen.
- **Frameworks:** MoveScanner native V7 bleibt blockiert; vier Revela-Enum-Module bleiben SUI_V7_ENUM_UNSUPPORTED.
- **CI:** für e636da26 wird kein grünes Gate behauptet. GitHub Run 53139626675 ist failed ohne verfügbaren Fehlerlog; GitLab Pipeline 93 ist failed; ADO88 failed auf adcfd5ce, nicht auf diesem Commit. Historische f9fd781a-Sonar-/ADO-Ergebnisse gelten nicht für diesen HEAD.
- **Recovery:** der separate VM2-EB-Restore bleibt durch den Netplan-MAC-Mismatch blockiert und ist nicht Teil dieses Produktivnachweises.
- **Evidenz:** keine unabhängig bestätigten Funde, kein Bounty-/HackenProof-/Full-Loop-Abschluss.

## 4. Nächste Arbeitsreihenfolge

1. Natürliche Timer weiter beobachten und die Generationsbindung unverändert lassen.
2. Ladybug AST/CFG/TAINT/W11/kognitive Brücken und Neo4j-L3 mit eigenen Readern und Wirkungsnachweisen füllen.
3. MoveScanner-/Revela-Einschränkungen beheben, ohne Fallbacks als Vollsupport auszugeben.
4. Commit-gebundene ADO-/Sonar-/CodeRabbit-Ergebnisse auf e636da26 nachziehen; GitHub-/GitLab-Infrastruktur getrennt ausweisen.
5. E2/E3 erst mit unabhängigen Zeugen, echtem Patched-Control und wirtschaftlichem Nachweis hochstufen.

Maschinenlesbarer Stand: docs/reports/2027-01-01-ersin5-production-resume-and-next-plan.json.
