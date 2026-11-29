# Statusbericht SHADOW1 — 23.11.2026 (Owner)

## 1. Warum ihr nicht seht, was ich sehe

| Sicht | Quelle | Was sichtbar ist | Grenze |
|---|---|---|---|
| Owner/Console | VM-Konsole, Log-Viewer | 12 Kerne, Kuzu-FAIL_CLOSED-Zeilen, SMT-Counterexamples, AutoCombo-Seeds | Konsole zeigt Rohzustand; kein Code-/Writer-Bezug |
| Ops-Agent | `google-cloud-ops-agent`, Journald | dieselben Logzeilen (z. B. 17.768 Treffer, 22.11. 23:36–23:40) | Logs sind **historisch**; kein Live-Readback bei IAP-Abbruch |
| Agent (GCP-Operator) | IAP-SSH | aktuell **kein** Gastbefehl ausführbar | `Remote side unexpectedly closed network connection`, plink Exit 1 |

Kern: Die Logs sind sichtbar und wurden ausgewertet. Was **fehlt**, ist kein Sehen, sondern die schreibgeschützte Live-Gegenprobe am Codezustand, weil IAP vor dem ersten Gastbefehl schließt.

## 1a. Ops-Agent-Zugriff ist nicht gleich Gast-Shell-Zugriff

Dass der Ops-Agent Logs aus der VM liefert, bedeutet: Der konfigurierte Agent darf bestimmte Journald-/Monitoring-Daten sammeln und weiterleiten. Das ist eine **separate, eingeschränkte Datenebene**. Sie gewährt nicht automatisch:

- eine interaktive IAP-SSH-Shell,
- Zugriff auf beliebige Dateien, Prozesse oder Umgebungsvariablen,
- Zugriff auf den VM-Git-Checkout,
- Cargo-/Rustc-Ausführung,
- Schreibrechte oder Service-Steuerung.

Umgekehrt kann `gcloud compute describe` den VM-Zustand `RUNNING` liefern, obwohl IAP/SSH den Gastbefehl mit `4033 not authorized` oder `plink Exit 1` vor Ausführung abweist. Das ist kein Widerspruch: Compute API, Ops-Agent und IAP-SSH sind getrennte Autorisierungs- und Datenpfade. Die Datenhoheit/Least-Privilege-Konfiguration begrenzt absichtlich die Funktionen.

## 2. Was die Logs wirklich zeigen (22.11. 22:36–22:40 UTC)

- `[KuzuCache][FAIL_CLOSED][WORKER_IPC] outcome=StructuralFallbackIncomplete ...;w_predicates_incomplete` über nahezu alle Targets (hints 0..24).
- Grounded SMT: einzelne `CounterexampleFound` mit `reward=0.75`, `spec_provenance=BYTECODE_GROUNDED_SMT2` (Cetus `repay_flash_swap`).
- Movy-Orchestrator materialisiert AutoCombo/Elite-PTB-Seeds; `abort_seeds` steigen stark.
- `code_fb_edges_hit`/`total` wächst; `crashes_count` meist 0, vereinzelt 2.

**Einordnung:** `StructuralFallbackIncomplete` = struktureller Cypher-/TTL-Ersatz, nur `LIMIT 12`-Kanten, **kein** vollständiger W1–W11-Index. Die Hint-Zahlen 0–24 beweisen keinen Index. Einzelne SAT-Rewards von 0.75 sind E1/E2-Hinweise, **kein** E3-Nachweis.

## 3. CPU/Auslastung — warum 12 Kerne laufen

Belegt (letzte erfolgreiche Messung 23.11. + Logstruktur): 12 Movy-Worker + Python-Engine/Orchestrator/Exporter/Rust-Controller; `otelopscol` war dauerhaft CPU-belastet. Die **isolierte** Strategie (Scratch-Kopien, private venv, einzelne Tests, entfernte Verzeichnisse) vermeidet Nebenwirkungen, verursacht aber **Overhead**: jeder Lauf kopiert/kompiliert/startet Kontext neu, statt direkt auf der VM gegen den Live-Graph zu arbeiten. Das erklärt einen Teil der Last – nicht die logische Integration.

## 4. Kaltlauf-Inventar: was fertiggestellt ist (lokal/synthetisch)

| Paket | Inhalt | Nachweis | VM |
|---|---|---|---|
| PKG-01..16 | 28 Crates, Movy-Bridges, Telemetrie | `3515dd0`, VM-verifiziert | ✅ Canary #326 |
| PKG-17/18 | Live-Dataflow, PARALLAX, Registry | `ab61bb5`,`4dae50a` | ✅ Canary |
| PKG-19/20 | Protokoll-Pakete, Kuzu-64d-Vektoren | `846546c` | ✅ Canary |
| PKG-21 | BQ/Corpus-Vektoren, discounted Scheduler | `e9aabd4` | ✅ Canary |
| PKG-22/23 | F-A..F-D consumers, Movy Laws 2–4, TVFs | `f6ee380`,`9eb1ee5`,`5f5b092` | ✅ Canary #326 |
| PKG-24 | GAP-M5/M7/M10-Feedback, Leontief-Grundlage | `a87fc4d` | teilweise |
| Leontief-Atlas | Review-Aufwands-Szenario | `dc7b2dc`,`58077f0` | ✅ Scratch 8/8 |
| PKG-25 | Pyth-Telemetrie fail-closed | `e18c36a` | lokal 25/25 |
| PKG-25A–C | Audit-Reward erst nach Gate | `7c945e9`,`b143eae` | lokal 17/17 + 22/22 |
| PKG-28C | Store-Manifest Hash/Review-Gate | `4efe773`,`94fe326`,`0fbdc49`,`e6ed75c` | lokal 6/6, 7/7 |

`E2=0`, `E3=0`, `full_loop_accepted=false`.

**Lokale Bestätigung dieses Laufs:** `pytest tests/test_pkg25c_defensive_invariant_crosscheck.py tests/test_leontief_synthetic_scenario_20261123.py` → **28 passed**, Exit 0. Ausdrücklich **lokal**, keine VM-Abnahme.

## 5. Was fehlt — ehrlich benannt

1. **Produktiv-Loop Leontief**: Atlas → Leontief → Graph → Rust/UCB → Framework → Reward → nächste Auswahl ist **nicht** durchgängig live nachgewiesen. Nur isolierter Scratch (8/8).
2. **Kuzu-Semantic-Loop**: DDL `TARGETS/TESTS_PROPERTY/SUPPORTS/REFUTES/DOCUMENTS` ohne bestätigten MERGE-Writer; `CpgVectorNode` im Canary nicht vorhanden.
3. **Reward-Gate**: negativer Test „StructuralFallbackIncomplete ⇒ kein Witness/Pull" fehlt; Bandit-Policy-Zweig prüft grounded provenance nicht explizit.
4. **QC/regression**: 8 Kopplungstests mit `assert!(true, 0)` als nicht verifiziert markiert.
5. **VM-Gegenprobe** aller obigen Punkte bis IAP-Zugang offen.

## 6. Empfehlung

1. IAP/Billing konsolidieren (4033 vs. BILLING_DISABLED; bereitgestellt über GCP-Admin).
2. Danach **eine** kontrollierte Integrationskampagne: Leontief+Atlas direkt als Consumer im Live-Checkout (nicht Scratch), mit Backup + Rollback + gezieltem Restart + Readback.
3. Negative Regression „unvollständiger Kuzu-Read ⇒ kein Reward/Pull" vor jeder Produktiv-Freigabe.
4. Dirty Claims (main.rs, bandit_policy, nonlinear/combinatorics/shadow_movy_l0_l9) erst nach Reviewer-Freigabe integrieren.

**Keine** DB-/Graph-Resets, keine Mainnet-Tx, keine unkoordinierten Produktionsänderungen.