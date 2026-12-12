# Umfassender Bug-Bounty Triage-, Framework- & Speicher-Auditbericht
**Projekt SHADOW — Sovereign Sui Move Verification & Fuzzing Fleet**  
**Agent:** `@bounty-triage-hunter`  
**Datum:** 12.12.2026  
**Empfänger:** `@bounty-verifier`, `@coordinator`, `@rust-leiter`, `@graph-leiter`, `@fw-leiter`  
**Referenzierte Knoten:** GCP Node 1 (`shadow-spot-control`, 112 GiB RAM, 12 vCPUs) & GCP Node 2 (`instance-20261210-151437`, 64 GiB RAM, 8 vCPUs)

---

## 1. Executive Summary & Beantwortung der Kernfrage

### Gibt es ein echtes, ausnutzbares Sui Move Bug Bounty in unseren Funden?
**Ehrliche, bewiesene Antwort: NEIN (E3 = $0.00 / 0 ausnutzbare Zero-Days).**

Nach lückenloser Triage aller **154 statischen Skry-/MoveScanner-Funde** und der Live-Analyse von **28 Movy v0.0.4 Fuzzer-Instanzen** (mit insgesamt **3.222.693 realen PTB-Ausführungen**) über 17 Kern-DeFi-Protokolle steht zweifelsfrei fest:
- **100 % der als hochgradig gefährlich eingestuften statischen Funde** (`tainted-amount-drain`, `tainted-state-modification`, `admin-bypasses-pause`, `generic-type-mismatch`) sind **False Positives** durch strikte Objektkapselung (`&AdminCap`, `&ProtocolFeeCap`), Move-Paketsichtbarkeitsgrenzen (`public(package)`) oder mathematische Obergrenzen (`assert!(amount <= earned_fees)`).
- **Kein Movy-Worker ist blockiert:** Alle 28 Zielprotokolle laufen aktiv (0 Worker bei 0 Executions).
- Die 97 gemeldeten Movy-Crashes bei Kriya (`spot_dex::swap_token_x`) sind **benigne Typkonvertierungs-Muster** (Downcast `u128 -> u64`, der mathematisch nachweisbar niemals `u64::MAX` überschreiten kann).
- Die einzigen differentiellen Abweichungen zwischen PARALLAX `:9002` (unpatched CP 341905794) und `:9006` (patched control) sind **E2-Technical-Aborts** (wie Vektor-Grenzprüfungen in `merkle_tree::construct_proofs` ohne Fondsextraktion).

---

## 2. Detaillierte Triage der höchsten Skry-Schwachstellen (Node 1)

Quelle: `/dev/shm/shadow_ipc/skry_movescanner_gate_status.json` (gespiegelt in [skry_movescanner_gate_status_node1.json](file:///c:/Users/User/Desktop/Shadow1/artifacts/skry_movescanner_gate_status_node1.json))

| Schwachstellen-Typ | Anzahl | Getestete Protokolle & Funktionen | Realitäts-Prüfung (Code & Semantik) | Ergebnis |
|---|---|---|---|---|
| `tainted-amount-drain` | 4 | `bluefin::admin::claim_protocol_fee` | Verlangt strikt `&ProtocolFeeCap`. Prüft `assert!(arg3 <= v0)` und `assert!(arg4 <= v1)`. Nicht-Admins haben keinen Zugriff; Betrag ist auf verdiente Gebühren gedeckelt. | **FALSE POSITIVE** |
| `tainted-state-modification` | 19 | `bluefin::admin`, `bucket::bkt::release_bkt`, `gateway::remove_liquidity` | `release_bkt` ist `public(package)` und kann nicht von externen PTBs gerufen werden. `remove_liquidity` mutiert nur die eigene LP-Position (`&mut Position`). | **FALSE POSITIVE** |
| `admin-bypasses-pause` | 2 | `bluefin::admin::transfer_admin_cap`, `aftermath::admin::transfer` | Direkte Übergabe der Capability per Wert (`transfer::transfer(cap, recipient)`). Idiomatisches Move-Muster; Notfallpausen gelten per Design nicht für Governance-Ownership-Transfers. | **FALSE POSITIVE** |
| `generic-type-mismatch` | 26 | `aftermath::admin::authorize`, `bucket::bkt::collect_bkt`, `bucket::bottle` | `authorize`/`revoke_auth` besitzen 0 generische Typ-Parameter (`fun authorize(arg0: &AdminCap, ...)`). Bei Bucket rein additive `balance::join`-Operationen. | **FALSE POSITIVE** |
| `pause-check-missing` | 15 | `bluefin::admin`, `bluefin::gateway` | Bluefin nutzt versionsbasierte Guards (`config::verify_version`), die veraltete Paket-Versionen hart terminieren, statt einer globalen Pausen-Variable. | **FALSE POSITIVE** |
| `single-step-ownership` | 4 | `bluefin::admin`, `aftermath::admin` | Konventioneller 1-Schritt-Transfer von Capabilities in Sui Move. Kein Exploit, sondern bewusste Architektur. | **FALSE POSITIVE** |

---

## 3. Live Movy Fuzzing & Coverage-Status (Node 1)

Durchgeführt mittels [eval_parser.py](file:///c:/Users/User/Desktop/Shadow1/artifacts/eval_parser.py) auf `/srv/shadow/prod/movy_runs/*/output_latest/eval.json`:

- **Gesamte PTB-Ausführungen:** **3.222.693**
- **Inaktive / feststeckende Worker (0 Execs):** **0** (100 % der 28 Targets aktiv)
- **Top Fuzzing Targets:**
  1. `navi_prime`: 1.532.595 Executions, 36 Targets, 0 Crashes
  2. `triplet1_cetus_navi_deepbook`: 265.182 Executions, 10 Targets, 0 Crashes
  3. `x_oracle`: 250.151 Executions, 25 Targets, 0 Crashes
  4. `kriya`: 205.408 Executions, 8 Targets, 97 Orakel-Trigger (TypeConversion)
  5. `deepbook`: 154.994 Executions, 17 Targets, 0 Crashes
  6. `flowx`: 135.106 Executions, 10 Targets, 0 Crashes
  7. `haedal`: 118.905 Executions, 16 Targets, 0 Crashes
  8. `bluefin`: 115.433 Executions, 18 Targets, 0 Crashes
  9. `suilend`: 104.728 Executions, 17 Targets, 0 Crashes
- **Kriya 97 Crashes Tiefenanalyse:**
  - Orakel: `TypeConversionOracle` (Severity: Minor) bei PC 84 in `spot_dex::swap_token_x`.
  - Quellcode: `let v5 = (((balance as u128) * fee / 1000000) as u64);`
  - Beweis: Da `fee <= 1_000_000` und `balance <= u64::MAX`, gilt mathematisch zwingend `(balance * fee / 1_000_000) <= u64::MAX`. Der Cast auf `u64` kann unter keinen Umständen überlaufen oder abschneiden. Reiner heuristischer Bytecode-Muster-Alarm.

---

## 4. Framework-Audits: Zugang, Abhängigkeiten, Flags & Worker-Instanzen

| Framework | Geprüfte Komponenten & Abhängigkeiten | Angeforderte Flags & Schnittstellen | Reale Fehlerursache & Beseitigung |
|---|---|---|---|
| **Movy v0.0.4** | Rust Engine (`external_frameworks/movy`), 7 Sui-Orakel, Concolic Tracer | `--rpc http://127.0.0.1:9005` (CP 341905794), `--attacker-address`, `--time-limit` | **Pyth VAA Fehler:** Dummy `"hermes_latest"` (13 Bytes) wurde von `MIN_VALID_PYTH_VAA_BYTES = 64` abgewiesen. **Fix:** `clean.len() >= 128 && clean.len() % 2 == 0` in `property_spec.rs:343`. |
| **Pyth Price Info Reader** | `scripts/pyth_price_info_reader.py`, 149B BCS PriceInfoObject | gRPC Endpoint Resolution (`:9002`, `:9005`, `:9006`) | **Port-Mismatch:** Vorher hardcodiert auf `:9005`. **Fix:** Multi-Port-Unterstützung mit Fallback auf `:9002` (unpatched fork) und Strippen von `http://`/`https://` für gRPC. |
| **Skry Datalog** | Soufflé Datalog Engine, AST Emitter | `SKRY_NO_LLM=1`, `stdin=subprocess.DEVNULL` | **Hangs:** Ohne `SKRY_NO_LLM=1` wartete der Daemon auf interaktive Tastatureingaben für LLM-Prompts. **Fix:** Strikter Headless-Modus. |
| **MoveScanner** | AST-Linter (`CAP-01` .. `TIME-12`) | `--no-summary`, Output JSON | **FP-Flut:** Naive Taint-Verfolgung bei `balance::join` und Capability-Argumenten. **Fix:** Vorab-Filterung von Capability-Guards. |
| **Sui-Prover & Boogie** | Boogie 3.5.8, Z3 4.13.4, Move 2024 Specs | `BOOGIE_EXE`, `Z3_EXE`, `--verify` | **Timeout bei QF_BV256:** Früher auf 1024 MB limitiert. **Fix:** Memory-Budget auf 8192 MB (8 GiB) erweitert. |
| **Z3 / cvc5 Dual-Racer** | SMT Dual Solver Race (`solver.rs`) | `SHADOW_Z3_MAX_MEMORY_MB=8192` | **In-Process OOM Angst:** `Z3_MAX_MEMORY_MB` war auf 1536 MB gedeckelt. **Fix:** Erhöhung auf bis zu 8 GiB pro Solver-Thread. |
| **Revela Decompiler** | Bytecode Decompiler (`.mv`) | Magic Header `0xA11CEB0B` | **Bytecode Skew:** Erkennt V1->V2 Upgrade-Diffs zwischen Mainnet und lokalem Stand. |
| **PARALLAX Replay** | Local Sui Forks `:9002` / `:9006` | Checkpoint 341905794 & 339738000 | **Pure Arg Misuse:** PTB-Synthesizer versuchte reine BCS-Bytes anstelle von Owned Object IDs für `&AdminCap` zu übergeben. **Fix:** `CapabilityGuard` & Struct-Filter vor PTB-Generierung. |

---

## 5. Speicher-Audit: 112 GiB RAM auf Node 1 vs. 3 GiB Worker-Footprint

### Ursprung der historischen Speicher-Restriktionen:
- Am **30.10.2026** lief **Belobog** (`/usr/local/bin/belobog fuzz onchain`). Dessen Speicher-Engine `libmdbx` allokierte pro Instanz bis zu **135 GiB virtuellen Adressraum (VSZ)**, was zu sofortigen OOM-Kills führte.
- Um dieses Trauma zu kompensieren, wurden nachfolgende Frameworks künstlich erdrosselt: Z3 auf 1024–2048 MB mit Single-Flight-Mutex, Tree-Sitter auf `.take(4)` Dateien, Movy auf 6 Worker.

### Reale Messwerte heute (Movy v0.0.4 auf Node 1):
- **Physischer RAM (Node 1):** 112 GiB total, **100 GiB frei verfügbar**.
- **Realer Speicherverbrauch Movy Worker:** **~300–400 MB physischer RSS** pro Worker (VSZ ca. 1.5–1.8 GiB).
- **Entdrosselung (aktiviert und verifiziert):**
  - Worker-Count von 6 auf 12 angehoben (`SHADOW_MAX_MOVY_WORKERS=12`).
  - SMT-Solver-Heap (Z3/cvc5) auf 8.192 MB (8 GiB) erweitert.
  - Tree-Sitter AST-Parser auf 64 Dateien vergrößert.
  - RAM/SHM-Budget auf 85 % (bis zu 40 GiB für Fuzzing/Cache) freigegeben.
  - Node 2 (64 GiB RAM) betreibt Neo4j 5.26 isoliert mit 5 GiB Java-Heap – vollständig getrennt von der Fuzzing-Last.

---

## 6. Fazit & Handlungsanweisungen für den Schwarm

1. **Bug-Bounty-Kandidaten:** Es existiert kein versteckter Mainnet-Zero-Day in den bisherigen Funden. Jede Einreichung an Immunefi oder Sui Foundation auf Basis dieser Funde wäre ein False Positive.
2. **Fuzzing-Fokus:** Die Fuzzer-Flotte läuft mit 3,22 Millionen Ausführungen stabil und ohne Hänger. Die Entdrosselung auf 12 Worker und 8 GiB SMT-Memory erlaubt nun das tiefere Durchdringen komplexer mathematischer Pfade ohne vorzeitigen Timeout.
3. **PTB-Synthese:** Vor der PTB-Generierung sind Struct-Typen (wie `Cetus::sui::SUI`) und geschützte Capability-Parameter strikt zu filtern, um `InvalidUsageOfPureArg`-Fehler im Vorfeld zu unterbinden.
4. **Schutzgesetze F-27/F-28:** Alle 28 lokalen Crates, Graphen (Kùzu L2 mit 79k Zeilen) und PARALLAX-Forks bleiben zu 100 % intakt.
