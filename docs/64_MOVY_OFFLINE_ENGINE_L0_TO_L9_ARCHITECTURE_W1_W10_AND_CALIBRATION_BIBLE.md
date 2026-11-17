# 64: MOVY OFFLINE-ENGINE (L0–L9), 8 MATHEMODELLE (M1–M8 / P1–P8), W1–W10 KANTEN-PRÄDIKATE, 2-ZEUGEN-KALIBRIERUNG & LIVE-VM-STATUS

**Datum:** 04.11.2026  
**Aktives GCP-Projekt:** `shadow-9cd16-513712` (Projektnummer `439916750811`, Konto `fatmabasar001@gmail.com`)  
**Primäre Master-VM:** `instance-20261104-130247` (`europe-west3-a`, `34.107.93.237`, 12 vCPUs Intel Xeon, 96 GB RAM, 32 GB `/dev/shm`, 250 GB NVMe SSD)  
**Grundprinzip (Zeile 0):** *Deterministisch vor Modell. Hoheit über den Zustand vor Analyse. Modelle liefern Hypothesen, das Ledger die Wahrheit. Jede Zahl ist entweder gemessen oder als Schätzung markiert.*

---

## 1. AKTUELLER LIVE-SYSTEMSTATUS AUF `instance-20261104-130247` (GEMESSENE TELEMETRIE)

Abrufbar jederzeit lokal vom Laptop ohne Zusatzskripte über:
```powershell
$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m sui_audit_workflow.mcp_server --diagnose
```
oder per MCP-Tool `get_live_vm_and_belobog_telemetry(include_graph_storage_status=True)`.

### 1.1 Gemessene VM-, RAM-, CPU- & Speicher-Telemetrie (Stand 04.11.2026, 18:28 CET)
| Komponente | Gemessener Ist-Wert | Status & Details |
| :--- | :--- | :--- |
| **VM Hardware & OS** | `12 vCPUs`, `96.550 MB` RAM (`94.077 MB` verfügbar), `32.768 MB` `/dev/shm` | Ubuntu 24.04.5 LTS Pro (`x86_64`), Kernel `7.0.0-1014-gcp` |
| **Google Cloud Ops Agent** | `active` (`v2.73.0`) | Streamt `eval.jsonl`, `*.log` & Prozessmetriken nach `projects/shadow-9cd16-513712/logs/belobog_eval` |
| **Lokaler Checkpoint-Fork (`sui-fork-real`)** | Port `127.0.0.1:9002` (`LISTEN`), PID `9581` (`54.5 MB` RSS) | Checkpoint `339738000` (Epoche `1296`), Daten in `/mnt/disks/shadow-data/sui_fork_data` |
| **Belobog Source-Instanzen 1–3 (Gemessen)** | **836.733 Seeds** / **170.439.026 Move-Instruktionen** | `source_1`: Zyklus `358` (`354.383` Seeds) · `source_2`: Zyklus `202` (`262.851` Seeds) · `source_3`: Zyklus `207` (`219.499` Seeds) |
| **Behobene Belobog-Blocker (Quellcode)** | 3 Root-Causes in `/mnt/disks/shadow-data/upstream_frameworks/belobog` gefixt | 1. `executor.rs:621`: `ProtocolConfig` Fallback auf `latest_protocol_config()`<br>2. `graphql.rs:476,501`: `SUI_GRAPHQL_URL` statt totem `graphql.mainnet.sui.io`<br>3. `-n` (`--no-builtin-oracles`) und `*_mock` aus Startskript entfernt |
| **BigQuery Data House (`shadow-9cd16-513712`)** | `97` Objekte (`89` Tabellen + `8` Views) in `europe-west3` | `function_defect_eval_space`: `373.740` Zeilen · `combinatorics_multi_defect_matrix`: `796` Zeilen · `verified_bounties`: `63` Zeilen |
| **Cloud Spanner (`shadow1`)** | Datenbank `shadow_unified_graph` (`regional-europe-west3`) | ISO GQL Property Graph `ShadowUnifiedGraph` (`GraphNode`, `GraphEdge`, `FrameworkExecution`, `VerifiedFinding`) |
| **Neo4j (`:7687`) & Sophia III SQLite** | Neo4j: `2.106` Nodes, `456` Edges · SQLite: `561` Nodes, `98` Edges | `16` Sophia-Episoden, `13` Cognee-FP-Patterns, Kùzu `data/memory/kuzu_db` aktiv |

---

## 2. ARCHITEKTUR-ENTSCHEIDUNG: WARUM `MOVY` DER MOTOR WIRD UND `BELOBOG` DER SPENDER BLEIBT

### 2.1 Direktvergleich: `belobog` (`abortfuzz/belobog`) vs. `movy` (`BitsLabSec/movy`)
| Dimension | `belobog` (`abortfuzz/belobog`) | `movy` (`BitsLabSec/movy`) | Architektonische Konsequenz |
| :--- | :--- | :--- | :--- |
| **Reife & Wartung** | 1 Commit (Dez 2025), Paper-Artefakt (ISSTA'26), verweist in eigener README auf `movy` | **106 Commits, 13 Tags (`v0.0.4`, Juli 2026)**, 3 Maintainer bei MoveBit | **Movy ist der aktive Produktionsmotor.** Belobog dient als Spender für `--flash` und die 10 Oracles. |
| **Architektur & API** | Monolithische CLI ohne Library-Abstraktion | **Modulare Cargo-Crates** (`movy-sui`, `movy-fuzz`, `movy-analysis`, `movy-types`) mit `revm`-inspirierter geschichteter DB | Erlaubt **State-Override** (analog `vm.store`/`vm.deal`) und **Sender-Override** (`vm.prank`) direkt im Executor. |
| **Ausführungs-Trace** | Kein strukturierter Call-Tree | **`TreeTracer`** (vollständiger Ausführungsbaum auf Funktions- & Opcode-Ebene) | Basis für Kùzu-Kantenspeicher (`L2`) und K8 On-Chain Incident Backtesting. |
| **Statische Graphen** | Nur flache interne `TypeGraph`-HashMap | **Call-Graph & Type-Graph eingebaut** (`movy analysis export-repo-info / export-call-graph / export-type-graph`) | Ersetzt separate Linter (`move-analyzer`) vollständig. |
| **Oracle-Schnittstelle** | Externe Rust-Trait-Hooks (`CouldDisabledOralce`) | **`movy_pre_*` / `movy_post_*` + `crash_because` + State-Bag** direkt in Move-Testmodulen | Kann **Konjunktionen ($I_1 \land I_2$)** und exakte Bilanzgleichungen vor/nach jeder PTB prüfen. |
| **Offline-Determinismus** | Benötigt laufenden RPC/GraphQL-Fork (`executor.rs:621` ProtocolConfig-Falle) | **`--checkpoint`, `--epoch`, `--epoch-ms`, `--seed`, `--deploy-at` — 100 % offline & deterministisch** | Keine 8-GB-Fork-Farm pro Zweig nötig! Parallele Instanzen sind leichtgewichtige Prozesse ohne geteilten Zustand. |
| **Kombinationsmotor** | Zufällige/gewichtete PTB-Sequenzierung | **`--only-init` + `--object-mapping` + `--test-ty` (wiederholbar)** | Eingebauter **kartesischer Kombinationsmotor ($\text{Objekte} \times \text{Typen}$)** bei stabilen Adressen (`--deploy-at`). |
| **SMT-Solver** | Z3 extern dynamisch gelinkt | **Z3 vendored im Build** (`cmake`, `perl`, `python3` Pflicht) | Z3 gezielt als **Orakel- & Grenzwert-Kompilierer** im Hot Path nutzbar. |

---

### 2.2 Kanonischer Datenfluss des Movy-Offline-Kombinationsmotors

```mermaid
flowchart TD
  CP["pinned checkpoint + epoch"]
  DX["deploy-at fixed address"]
  SD["seed set"]
  I1["instance 1"]
  I2["instance 2"]
  I3["instance n"]
  OM["object mapping matrix"]
  TT["test-ty matrix"]
  TR["tree tracer"]
  OR["oracle pre / post"]
  CR["crash_because"]
  DD["dedup blake3"]
  GT["gate B"]
  LG["ledger"]

  CP --> DX
  DX --> SD
  SD --> I1
  SD --> I2
  SD --> I3

  OM --> I1
  OM --> I2
  OM --> I3
  TT --> I1
  TT --> I2
  TT --> I3

  I1 --> TR
  I2 --> TR
  I3 --> TR

  TR --> OR
  OR --> CR
  CR --> DD
  DD --> GT
  GT --> LG
```

---

## 3. DIE 10 SYSTEM-SCHICHTEN (`L0` BIS `L9`)

1. **`L0` Wahrnehmung:** Direkte gRPC-Streams (`MovePackageService`, `LedgerService`, `SubscriptionService`, `StateService`, `SimulateTransaction`) + lokale Checkpoint-Snapshots. Kein fragiles JSON-RPC-Polling.
2. **`L1` Rohspeicher:** `blake3`-inhaltsadressierte Artefakte, Bytecode-Cache, Checkpoint-Snapshots (`/mnt/disks/shadow-data/sui_fork_data`), TTL 48 h für flüchtige Läufe.
3. **`L2` Wahrheit (Kùzu Embedded Kantenspeicher):** Deterministische Kanten aus AST/Bytecode und `TreeTracer`:
   - `reads_feed(func, oracle_obj, staleness_gate)`
   - `guards(func, version_field, check_kind)`
   - `writes_shared(func, shared_obj_type)`
   - `upgraded_from(pkg_v_new, pkg_v_old)`
   - `pinned_to(test_arg, object_id, type_tag)`
   - `takes_cap(func, cap_type, owner_bound)`
   - `checks_sender(func, sender_predicate)`
4. **`L3` Reduktion:** Zustandsklassen, Tripelmatrix (`4.060` Tripel / `796` Kern-Triplets), Versionsdiff (`Alt` vs. `Neu`), Nahtprädikate:
   $$\text{skala}(A) == \text{skala}(B), \quad \text{rundung}(A) \neq \text{rundung}(B), \quad \text{oracle}(A) == \text{oracle}(B)$$
5. **`L4` Arithmetik (`M1`–`M8` / `P1`–`P8`):** Mathematische Vorfilter-Prädikate, gewichtet vom Regler (siehe Abschnitt 4).
6. **`L5` Orakel:** Ausführbare Move-Module mit `movy_pre_*` / `movy_post_*`, State-Bag und `crash_because("<Class>:<Predicate>")`.
7. **`L6` Ausführung:** `movy` mit `--checkpoint`, `--epoch`, `--seed`, `--deploy-at`, `--object-mapping`, `--test-ty` (bis zu 20–100 parallele Offline-Prozesse ohne Shared-State-Locking).
8. **`L7` Gates:**
   - **Gate A:** Evidenz & `blake3`-Deduplizierung gegen bekannte Bugs.
   - **Gate B:** $N$-von-$M$ unabhängige Zeugen (Bayes-Schwelle $\ge 93{,}5\%$) + deterministische Reproduktion.
   - **Gate C:** Rechen- & Zeit-Budget.
   - **Gate D:** Scope-, Breaker- & Policy-Prüfung.
9. **`L8` Ledger:** Hash-verkettetes Ergebnis-Ledger (Cloud Spanner `ShadowUnifiedGraph` + BigQuery `shadow_asi_arch` + Git-Spiegel).
10. **`L9` Adaption:** **Discounted UCB ($\gamma = 0{,}95$)** für nicht-stationäre Belohnungen + **MAP-Elites** (1 Zelle pro $\text{Klasse} \times \text{Kanal}$). Harter Zügel: *Der Regler gewichtet nur Generatoren, er ändert niemals das Orakel. Fällt die Präzision einer Klasse unter $0{,}60$, wird sie deaktiviert.*

---

## 4. DIE 8 MATHEMODELLE (`M1`–`M8` & `P1`–`P8`) UND DER 373.520-RAUM

### 4.1 Die 8 Prüfbaren Mathematischen Filter (`M1`–`M8` / `P1`–`P8`)
| Modell | Formel & Arithmetik (`P1`–`P8`) | Invariante | Deterministischer Prüfpfad |
| :--- | :--- | :--- | :--- |
| **`M1` Lag-Fenster** (`P6` Health) | $\text{netto} = N \cdot (\sigma\sqrt{\tau} - f)$ mit $\text{HF} = \frac{\sum (c \cdot \text{LT})}{\text{debt}} \in [1{,}00, 1{,}05]$ | $\text{netto} \le 0$ unter Breaker-Kappung | Fee $f$ gegen Volatilität $\sigma\sqrt{\tau}$ & Keeper-Intervall $\tau$ vor dem Fuzzing prüfen. |
| **`M2` Rundungsrichtung** (`P1` Truncation) | $e = \sum_{i=1}^n \frac{(a_i \cdot b_i) \bmod d}{d}$ *(Schätzung: $10^4$ Ops bei $10^9 \approx 0{,}001\%$)* | Rundungsrichtung kehrt bei Hin-/Rückkonvertierung um | Z3 (`QF_BV` 256) über Skalenfaktoren lösen, dann Sequenz-Iteration. |
| **`M3` Share-Inflation** (`P3` Inflation) | $s = \left\lfloor \frac{a \cdot (S + \delta_S)}{A + D + \delta_A} \right\rfloor$ durch Direktspende $D$ | $s > 0$ für jede Einzahlung $a \ge a_{\min}$ | Pool-Objekt im Initialzustand pinnen (`--object-mapping`), Spende + Deposit im selben PTB. |
| **`M4` Versions-Skew** | $R = \{(v, \text{obj}) : \text{guard}(v, \text{obj}) = 0\}$ über $V_1 \dots V_k \times \text{SharedObjects}$ | $R = \emptyset$ (keine ungeschützten Alt-Einstiegspunkte) | `ListPackageVersions` (Kùzu `upgraded_from`), jede $(v, \text{obj})$-Kombination simulieren. |
| **`M5` Invarianten-Konjunktion** | $I_1(s) \land I_2(s) \to \bot$ (Einzel-Invarianten halten, Konjunktion bricht) | $I_1(s') \land I_2(s')$ gilt nach jedem PTB | Beide `movy_post_*`-Orakel gleichzeitig im selben Testlauf scharf schalten. |
| **`M6` Hot-Potato-Settlement** | $\sum \text{in} = \sum \text{out} + \text{fee}$ (lineare Ressourcenbilanz pro PTB) | Receipt wird im selben PTB konsumiert & Bilanz geschlossen | `TreeTracer` auf Receipt-Erzeugung/Verbrauch + `balance::value` Vorher/Nachher prüfen. |
| **`M7` Liquidations-Dust** | $r = \text{Schuld} - \text{Schwelle}$ mit $0 < r < \text{min\_repay}$ | $r = 0 \lor r \ge \text{min\_repay}$ (kein uneinbringlicher Bad Debt) | Zustandsklasse per Z3/State-Override direkt an die Schwelle $\text{min\_repay}$ pinnen. |
| **`M8` Index-Drift** (`P2/P4/P5/P7/P8`) | $\text{idx}(t) = \text{idx}(t_0)\cdot(1+\rho)^{\Delta t} - \lfloor\cdot\rfloor$, Shl $x < 2^{192}$, Skalenbruch $10^{17}$, Tick $p=(\sqrt{P}/2^{96})^2$ | Index ist monoton & driftfrei gegen geschlossene Referenzformel | `cvc5` gegen geschlossene Referenzformel bei Uneinigkeit mit Z3. |

### 4.2 Durchsatz- & Raumzerlegung (Gemessen vs. Geschätzt)
- **Gesamtraum:** $4.060 \text{ Tripel} \times 92 \text{ Objekt-/Seed-Varianten} = \mathbf{373.520}$ (in BigQuery `function_defect_eval_space` aktuell **gemessen: `373.740` Zeilen**).
- **Vorfilterung durch `M1`–`M8` (Schätzung 15 % Basisrate):** $56.028$ Kandidaten.
- **Nach Gate B & 2-Zeugen-Kalibrierung (Schätzung 0,5 % meldefähig):** $1.868$ hochpräzise Prüfpfade.
- **Laufzeit für kompletten Raumdurchlauf:**
  - Bei **20 parallelen Offline-Instanzen:** $\approx \mathbf{5{,}2\text{ h}}$ *(Schätzung)*.
  - Bei **100 parallelen Offline-Instanzen:** $\approx \mathbf{1{,}04\text{ h}}$ *(Schätzung)*.

---

## 5. DIE 10 PRÄDIKATS-PFADE (`W1`–`W10`) ALS KÙZU-KANTEN IN SCHICHT `L2`

Jeder Pfad `W1`–`W10` ist **kein Freitext**, sondern eine deterministische Graph-Abfrage (Cypher/GQL) auf den Kanten in Kùzu (`L2`) und Cloud Spanner (`ShadowUnifiedGraph`):

### 5.1 Pool-Pfade (`W1`–`W5`)
| ID | Klasse | Exaktes L2-Graph-Prädikat (Kùzu / Spanner GQL) |
| :--- | :--- | :--- |
| **`W1`** | **Shared Object ohne Sender-/Cap-Prüfung** *(Typus-Klasse)* | `MATCH (f:Function)-[:writes_shared]->(o:SharedObject) WHERE f.is_entry_or_public = true AND NOT (f)-[:checks_sender]->() AND NOT (f)-[:takes_cap]->()` |
| **`W2`** | **Versions-Skew** ($V_{\text{old}}$ gegen neues Shared Object) | `MATCH (p_new:Package)-[:upgraded_from*1..]->(p_old:Package)-[:CONTAINS]->(f:Function)-[:writes_shared]->(o:SharedObject) WHERE NOT (f)-[:guards {check_kind: 'assert_version'}]->(o)` |
| **`W3`** | **Rundungsfarm** (`P1` kumulierte Truncation) | `MATCH (f1:Function)-[:writes_shared]->(o:SharedObject)<-[:writes_shared]-(f2:Function) WHERE f1.rounding_dir == f2.rounding_dir AND f1.scale_factor != f2.scale_factor` |
| **`W4`** | **Lag-Fenster unter Breaker-Kappung** (`P6` + `M1`) | `MATCH (f:Function)-[:reads_feed]->(or:Oracle) WHERE or.staleness_window_ms > tau_keeper AND N_notional * (sigma * sqrt(tau) - fee) > 0 AND N_notional <= o.breaker_cap` |
| **`W5`** | **Share-Inflation / Erster Einzahler** (`P3`) | `MATCH (f:Function)-[:writes_shared]->(p:PoolObject) WHERE f.mints_shares = true AND p.virtual_offset_shares == 0 AND p.allows_direct_balance_join = true` |

### 5.2 Wallet- & Berechtigungs-Pfade (`W6`–`W10`) — Konkrete L2-Kantenattribute
| ID | Klasse | Konkrete L2-Kanten & Felder (`takes_cap`, `checks_sender`, `wraps_object`, `domain_key`) |
| :--- | :--- | :--- |
| **`W6`** | **Capability-Leck** | Kante `(:Function)-[:takes_cap {cap_type, passed_by_value, stored_in_shared, checks_owner_field}]->(:CapObject)`: schlägt an, wenn `stored_in_shared == true` und `checks_owner_field == false` (Capability liegt in einem Shared Object / Wrapper ohne Bindung an `tx_context::sender(ctx)`). |
| **`W7`** | **Sponsored-Tx-Annahme** | Kante `(:Function)-[:checks_sender {uses_gas_sponsor, validates_tx_effects, checks_sender_eq_sponsor}]->(:TxContext)`: schlägt an, wenn `uses_gas_sponsor == true` und `validates_tx_effects == false`. |
| **`W8`** | **Typverwechslung (`Balance<T>` vs. `Coin<T>`)** | Kante `(:Function)-[:pinned_to {generic_param_idx, bound_to_pool_type, uses_type_name_get}]->(:TypeTag)`: schlägt an, wenn `coin::from_balance<T>` oder `bag::borrow<K, Balance<T>>` aufgerufen wird, aber `bound_to_pool_type == false` (oder `std::type_name::get` ohne Defining-ID-Prüfung genutzt wird). |
| **`W9`** | **Dynamic-Field-Kollision** | Kante `(:Function)-[:writes_shared {df_key_type, has_domain_prefix, user_controlled_key}]->(:DynamicField)`: schlägt an, wenn `df::add` / `df::borrow_mut` einen `user_controlled_key == true` mit `has_domain_prefix == false` auf demselben `UID` nutzt. |
| **`W10`** | **Objekt-Wrapping ohne Herkunftsprüfung** | Kante `(:Function)-[:wraps_object {wrapper_type, inner_type, verifies_inner_package_id, verifies_inner_object_id}]->(:Object)`: schlägt an, wenn beim `unwrap` `verifies_inner_object_id == false` ist (beliebiges gefälschtes Wrapper-/Receipt-Objekt wird akzeptiert). |

---

## 6. SEED-SCHEMA, BAYES-KALIBRIERUNG (2 ZEUGEN = 93,5 %) & VERTEIDIGUNGSMONITOR

### 6.1 Das Kanonische Seed-Schema (`data/seeds/schema_v4.json`)
Wissen reist **mit dem Seed**, nicht im LLM-Prompt:
```json
{
  "seed_id": "SEED-W2-M4-NAVI-001",
  "blake3_hash": "e4d909c290d0fb1ca068ffaddf22cbd0...",
  "class": "W2_VERSION_SKEW",
  "invariant": "forall (v, obj) in Reachable: guard(v, obj) == 1",
  "precondition": "PoolObject.version > Package.published_version",
  "touch": ["0xPkg::storage::Storage.version", "tx_context::sender"],
  "oracle": "movy_post_assert_version_monotonic_and_solvency",
  "source": "Fix-Commit / Historical Upgrade Audit",
  "calibration": {
    "sample_size": 200,
    "true_negatives_tested": 100,
    "precision": 0.935,
    "false_positive_rate": 0.065
  },
  "decay": {
    "expires_on_package_upgrade": true,
    "pinned_checkpoint": 339738000
  }
}
```

### 6.2 Warum Gate B zwingend 2 unabhängige Zeugen verlangt (Bayes-Beweis)
Gegeben:
- Basisrate echter Schwachstellen im vorgefilterten Raum: $P(V) = 0{,}15$ ($P(\neg V) = 0{,}85$).
- Sensitivität je Detektor: $P(E_i \mid V) = 0{,}90$.
- Spezifität je Detektor: $P(\neg E_i \mid \neg V) = 0{,}90 \implies \text{Falsch-Positiv-Rate } P(E_i \mid \neg V) = 0{,}10$.

1. **Präzision nach 1 positiven Zeugen ($E_1$):**
   $$P(V \mid E_1) = \frac{0{,}15 \cdot 0{,}90}{0{,}15 \cdot 0{,}90 + 0{,}85 \cdot 0{,}10} = \frac{0{,}135}{0{,}135 + 0{,}085} = \mathbf{61{,}36\%}$$
2. **Präzision nach 2 stochastisch unabhängigen Zeugen ($E_1 \land E_2$, z. B. `Movy TreeTracer/Oracle` + `Sui Prover / Skry / cvc5`):**
   $$P(V \mid E_1 \land E_2) = \frac{0{,}15 \cdot 0{,}90^2}{0{,}15 \cdot 0{,}90^2 + 0{,}85 \cdot 0{,}10^2} = \frac{0{,}1215}{0{,}1215 + 0{,}0085} = \mathbf{93{,}46\% \approx 93{,}5\%}$$

### 6.3 Verteidigungs- & Circuit-Breaker-Monitor (`L7 Gate D`)
Vor jeder Notional-Berechnung in `M1`/`W4` liest der Monitor die On-Chain-Breaker-Grenzen aus dem gepinnten Checkpoint:
- **Scallop Circuit Breaker:** Max. `10 %` Pool-Liquidität pro Transaktion (bei `9,96 Mio. USD` Pool = `996.000 USD` Obergrenze), max. `500 %` Reward-Rate/Stunde $\to$ darüber automatischer *Restricted Mode*.
- **Oracle-Gates:** Unterscheidet `pyth::get_price_no_older_than` (hartes $\tau$-Gate) vs. `get_price_unsafe` vs. Switchboard ohne Staleness-Gate.
- **Unverteidigte Primärfläche:** **Package-Upgrade-Fläche (`W2` / `M4`)**, da Circuit-Breaker nur Volumina kappen, aber fehlende `assert_version()`-Guards in $V_1$-Modulen nicht blockieren.

---

## 7. ROLLENTEILUNG ALLER ZUSATZ-FRAMEWORKS (KEINE DOPPELARBEIT!)

| Komponente | Entscheidung | Exakte Rolle & Strikte Einsatzbedingung |
| :--- | :--- | :--- |
| **`movy` (`BitsLabSec/movy`)** | **PRIMÄRER MOTOR** | Offline-Ausführung (`--checkpoint`, `--deploy-at`), `--only-init`, `--object-mapping`, `--test-ty`, `TreeTracer`, Call-/Type-Graph, `movy_pre_*/post_*`, vendored Z3. |
| **`belobog` (`abortfuzz/belobog`)** | **SPENDER & REFERENZ** | Spendet den `--flash`-Pool-Wrapper (NAVI/Scallop/Cetus/DeepBook) und die 10 Bytecode-Oracles an das `movy`-Test-Harness. |
| **`sui-prover` (Asymptotic)** | **KEEP (Asynchron, Eigener Toolchain-Pin)** | Beweist die **Abwesenheit** von Gegenbeispielen nach einem Fix und beweist **semantische Äquivalenz (`Alt` vs. `Neu`, analog `hevm equiv`)**. Nie im heißen Pfad! |
| **`cvc5` (`1.2.0`)** | **KEEP (Nur bei Uneinigkeit)** | Zweitsolver für nichtlineare `u256`-Arithmetik (`M2` Rundung, `M8` Index-Drift), **nur** wenn Z3 `unknown`/`timeout` liefert oder Prover und Fuzzer sich widersprechen. |
| **`Revela` (`revela_sui`)** | **KEEP (Bedingt)** | **Nur** wenn `verify-source` scheitert (Quellcode fehlt oder historische $V_1$-Paketversion ohne Git-Zweig). Dekompilierte Kanten erhalten `confidence = 0.70` (kein alleiniger Beweis). |
| **`Skry` (`nowarp/skry`)** | **KEEP (Als 2. Zeuge)** | Unabhängiger zweiter Zeuge für den Sprung von `61 %` auf `93,5 %` Präzision vor Gate B. Nie alleiniger Entscheider. |
| **`Kùzu` / `Neo4j` / `Graphnosis` / `Sophia III`** | **INFRASTRUKTUR** | `Kùzu`: Embedded L2-Kantenspeicher (`<5ms`) · `Neo4j`: Lese-Spiegel (`:7687`) · `Graphnosis`: Deterministische Subgraphen · `Sophia III`: Meta-Regler (Discounted UCB `0.95`). |

---

## 8. ANTWORT AUF SCHRITT 5: DAS KANARISCHE WEGWERF-PAKET (`shadow_canary_pkg`)

Für **Schritt 5 (`movy sui test --locals <pkg> --only-init`)** nutzen wir **kein** produktives DeFi-Paket und kein altes Mock, sondern unser speziell konstruiertes, deterministisches **Kanarisches Test-Paket `shadow_canary_pkg`** (`/mnt/disks/shadow-data/shadow_canary_pkg`).

**Warum genau dieses Paket?**
Es ist minimal (kompiliert in `< 1 s`), komplett isoliert und enthält auf 60 Zeilen exakt **alle 4 strukturellen L2-Kantentypen** sowie einen `movy_init`- und `movy_pre_*/movy_post_*`-Hook:
1. **`writes_shared`:** `VaultPool<phantom T>` als `Shared Object` (`transfer::share_object`).
2. **`takes_cap`:** `AdminCap` als `Owned Object` (`transfer::transfer` an Deployer).
3. **`checks_sender`:** Explizite Prüfung `assert!(tx_context::sender(ctx) == pool.admin, E_NOT_ADMIN)`.
4. **`guards`:** Versions-Guard `assert!(pool.version == CURRENT_VERSION, E_WRONG_VERSION)`.

Damit können wir vor jedem echten Ziellauf gefahrlos prüfen, dass:
- `movy sui test --locals /mnt/disks/shadow-data/shadow_canary_pkg --only-init` sowohl `VaultPool` als auch `AdminCap` und alle offenen Testfunktionen auflistet,
- `--deploy-at 0xca0a` die Paketadresse stabil hält,
- `--object-mapping` und `--test-ty` das kartesische Produkt binden, und
- `crash_because` exakt dann auslöst, wenn die Invariante verletzt wird.

---

## 9. SYNTHESE: WIE UNSERE OKTOBER/NOVEMBER-CRATES (`BELOBOG` + `RUST_CONTROLLER`) MIT `MOVY v0.0.4`, ALLEN 10 FRAMEWORKS (`DOCS/62`) UND DEN 6 GRAPH-SPEICHERN EINE ÜBERLEGENE BUG-BOUNTY-ENGINE BILDEN

### 9.1 Was unsere Oktober/November-Crates (`30.10. – 01.11.`) so überlegen machte (und nicht verloren gehen darf!)
Zwischen dem **30.10. und 01.11.** hatten unsere KIs in [`external_frameworks/belobog`](file:///c:/Users/User/Desktop/Shadow1/external_frameworks/belobog) und [`rust_controller`](file:///c:/Users/User/Desktop/Shadow1/rust_controller) sieben entscheidende Erweiterungen eingebaut, die normales Upstream-Belobog weit übertrafen:
1. **Multi-Protokoll Flash-Superposition (`flash.rs`):** Nativer `FlashWrapper` für DeepBook v3, Cetus CLMM, Scallop und NAVI (Borrow $\to$ beliebige Ziel-PTB-Sequenz $\to$ Repay in einem einzigen atomaren Block).
2. **Interne Typ-Abhängigkeits-Matrix $G=(V,E)$ (`meta.rs`):** Automatische Auflösung von `Hot Potato`-Receipts (`BorrowReceipt`, `FlashLoanReceipt` ohne `drop`-Ability), sodass jede generierte PTB garantiert typsicher terminiert.
3. **16 GB Z3 `QF_BV` Solver-Arena (`solver.rs`):** Bit-genaue 256-Bit Festkomma-Pfadinvertierung (`memory_max_size = 16384`, adaptives Timeout `5000 ms`) statt blindem Zufalls-Fuzzing.
4. **Dynamic Object Field Harvester (`ObjectResolverTable`):** Live-Auflösung versteckter `sui::dynamic_field`- und `sui::table`-Einträge aus dem lokalen Checkpoint-Cache (`/dev/shm/belobog_cache.lmdb`).
5. **64 KiB LCOV Edge-Coverage-Bitmap (`MAP_SIZE = 65536`):** Keine Hash-Kollisionen bei großen DeFi-Protokollen mit >10.000 Bytecode-Kanten.
6. **Alle 10 internen Bytecode-Oracles aktiv (OHNE `-n`):** `ProceedsOracle`, `PrecisionLossOracle`, `OverflowOracle`, `DivByZeroOracle`, `TypeConfusionOracle`, `HotPotatoDropOracle`, `ArbitraryTransferOracle`, `SharedObjectLockOracle`, `VersionGuardBypassOracle`, `TypedBugOracle` (`abort 19260817`).
7. **Der `rust_controller` 4-Artefakt-Compiler ([`property_spec.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L86-L165)) + Closed-Loop-Bridge ([`belobog_to_z3_closed_loop_bridge.py`](file:///c:/Users/User/Desktop/Shadow1/scripts/belobog_to_z3_closed_loop_bridge.py)):** Kompiliert jede Invariante gleichzeitig in ein Laufzeit-Oracle, eine formale `sui-prover` MSL-Spezifikation, eine Certora `cvlm`-Regel und ein `QF_BV`-SMT-LIB2-Theorem.

### 9.2 Warum nach dem 01.11. die Leistung einbrach (Die 5 behobenen Regressions-Fehler)
Nicht die mathematischen Modelle waren falsch, sondern **5 operative Verdrahtungsfehler** (dokumentiert in [`docs/000 WICHTIG ALle fehler naCH 30 10.md`](file:///c:/Users/User/Desktop/Shadow1/docs/000%20WICHTIG%20ALle%20fehler%20naCH%2030%2010.md)):
1. **`-n` (`--no-builtin-oracles`) im Startskript:** Schaltete alle 10 internen Oracles stumm $\to$ Millionen Instruktionen ohne einen einzigen Oracle-Check (**jetzt behoben**).
2. **`executor.rs:621` (`no protocol config`) & `graphql.rs:476`:** On-Chain-Instanz brach bei Checkpoint `339738000` (Epoche `1296`) sofort mit `cycle: 0` ab (**jetzt im Binary behoben**).
3. **Künstliches Queue-Pruning (`len > 250`):** Schnitt den Concolic-Baum ab und drückte den RAM auf 2 GB (**jetzt auf `>= 50.000` fixiert**).
4. **Mock-Verunreinigung (`navi_prime_mock`):** Verwässerte echte Zielpakete (**jetzt durch `is_calibration_mock == FALSE` und `launch_high_capacity_cluster_clean.sh` eliminiert**).
5. **Tausende isolierte Einmal-Skripte statt Graph-Rückkopplung:** Ergebnisse flossen nicht deterministisch in `Kùzu` $\leftrightarrow$ `Spanner` $\leftrightarrow$ `BigQuery` zurück (**jetzt über `StorageRouter` und MCP-Diagnose zentralisiert**).

### 9.3 Wie `Movy v0.0.4` + Patched `Belobog` + die 10 Frameworks aus `docs/62` + die 6 Graph-Speicher jetzt als EINE Hochleistungs-Pipeline arbeiten
Anstatt `Movy` und unser gepatchtes `Belobog` gegeneinander auszuspielen, schalten wir sie in einer **strikten 5-Stufen-Kaskade** hintereinander:

```mermaid
flowchart LR
  subgraph S1["1. Statische & Semantische Kanten-Extraktion (L2)"]
    REV["Revela + MoveScanner (12 Templates)"]
    MVA["Movy analysis export-call-graph / export-type-graph"]
    DUAL["rust_controller::dual_graph (Cross-Package V1 vs V2)"]
  end

  subgraph S2["2. Graph-Gedächtnis & 373.740 -> 796 -> Top-K Filter (L2/L4)"]
    KUZU["Kùzu Embedded (<5ms, W1-W10 Prädikate)"]
    SPAN["Cloud Spanner ShadowUnifiedGraph + BigQuery (373.740 Matrix)"]
    SOPH["Sophia III (Discounted UCB 0.95 + Cognee Negativ-Cache)"]
  end

  subgraph S3["3. 4-Artefakt-Kompilierung (property_spec.rs)"]
    PROP["PropertySpec (M1-M8 / P1-P8)"]
  end

  subgraph S4["4. Dual-Motor-Ausführung & Formale Beweiskette (L5/L6)"]
    MOVY["Movy v0.0.4 Offline-Motor (--checkpoint, --deploy-at, --object-mapping, --test-ty, TreeTracer, movy_pre_*/post_*)"]
    BELO["Patched Belobog (4 Instanzen, 10 Oracles aktiv, DeepBook/Cetus FlashWrapper, 64KiB Bitmap)"]
    SMT["Z3 4.13.4 + cvc5 1.2.0 (256-Bit QF_BV Racing) + Skry (2. Zeuge)"]
    PROV["Asymptotic sui-prover (Move 2024 specs/) + Certora cvlm"]
  end

  subgraph S5["5. Gate B (93,5% Bayes) & Ledger-Wahrheit (L7-L9)"]
    FORK["PARALLAX & sui-fork (:9002 Checkpoint 339738000, E_anom > tau)"]
    LEDG["Verified Finding -> Spanner + BigQuery + Neo4j (:7687)"]
  end

  REV --> KUZU
  MVA --> KUZU
  DUAL --> KUZU
  KUZU <--> SPAN
  SPAN <--> SOPH
  SOPH --> PROP
  PROP --> MOVY
  PROP --> BELO
  PROP --> SMT
  PROP --> PROV
  MOVY <--> SMT
  BELO <--> SMT
  MOVY --> FORK
  BELO --> FORK
  SMT --> FORK
  PROV --> FORK
  FORK --> LEDG
  LEDG --> SOPH
```

### 9.4 Die exakte mathematische & operative Synergie jedes Bausteins
1. **Stufe 1 & 2 — Keine blinde Suche mehr (Reduktion von $373.740$ auf die schärfsten Ziele):**
   - `movy analysis export-call-graph` + `export-type-graph`, `Revela` (für $V_1$-Bytecode ohne Git-Source) und [`dual_graph.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L101-L160) (`diff_cross_package_upgrade`) speisen alle 8 strukturellen Kantentypen (`reads_feed`, `guards`, `writes_shared`, `upgraded_from`, `pinned_to`, `takes_cap`, `checks_sender`, `wraps_object`) in **Kùzu (`<5 ms`)**, **Cloud Spanner (`shadow1.shadow_unified_graph`)** und **BigQuery (`shadow-9cd16-513712.shadow_asi_arch`)**.
   - Dort filtern die **W1–W10 Cypher/GQL-Prädikate** und die **796 nicht-trivialen Triplets** ($D2 \times D5 \times C3$ etc.) diejenigen Funktionen heraus, bei denen z. B. eine $V_1$-Funktion ohne `assert_version()` noch auf ein migriertes `Shared Object` schreibt (`W2` / `M4`) oder ein `Q64.64`-Divisionspfad vor der Multiplikation rundet (`W3` / `M2`).
   - **Sophia III (`asi_arch_memory.db`) + Cognee ECL (`cognee_feedback.json`)** wenden **Discounted UCB ($\gamma = 0{,}95$)** und **MAP-Elites ($10 \times 4 \times 5 = 200$ Zellen)** an und blockieren sofort alle 13 bekannten False-Positive-Muster (wie `balance::join`-Verwechslungen oder geschützte `AdminCap`-Funktionen).

2. **Stufe 3 — Der 4-Artefakt-Compiler ([`property_spec.rs`](file:///c:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs)):**
   - Für jedes ausgewählte Ziel aus `W1`–`W10` generiert `PropertySpec::compile_all()` automatisch:
     1. **Movy & Belobog Move-Oracle:** `movy_pre_*` / `movy_post_*` mit `crash_because` (prüft Konjunktionen $I_1 \land I_2$) sowie Belobog `ProceedsOracle` / `TypedBugOracle`.
     2. **Asymptotic `sui-prover` Move 2024 Spec:** `#[ext(spec(prove))]` mit `requires`, `ensures`, `asserts`.
     3. **Deterministische Kartesische Test-Matrix:** `movy sui test --checkpoint 339738000 --deploy-at <addr> --object-mapping <pool> --test-ty <coin>`.
     4. **256-Bit `QF_BV` SMT-LIB2 Formel:** Für das Dual-Solver-Racing zwischen Z3 (`4.13.4`) und `cvc5` (`1.2.0 --bv-sat-solver=cryptominisat`).

3. **Stufe 4 — Warum `Movy` UND gepatchtes `Belobog` zusammen 10x mehr finden als jedes Tool allein:**
   - **`Movy v0.0.4` (Der deterministische Präzisions-Skalpell-Motor):**
     - Läuft **100 % offline** mit `--checkpoint`, `--epoch`, `--seed`, `--deploy-at`.
     - Scannt mit `--only-init` alle offenen Objekt- und Typparameter und spannt über `--object-mapping` und `--test-ty` das exakte **kartesische Produkt ($\text{Objekte} \times \text{Typen}$)** auf.
     - Zeichnet über `TreeTracer` den kompletten Call- und Opcode-Baum auf und prüft in `movy_pre_*`/`movy_post_*` exakte Bilanz- und Invariantengleichungen (`M1`–`M8`).
   - **Gepatchtes `Belobog` (Der Multi-Protokoll Flashloan-Superpositions-Motor):**
     - Nutzt unsere **7 Oktober/November-Crates-Erweiterungen** (alle **10 Oracles aktiv ohne `-n`**, `DeepBook v3`/`Cetus` `FlashWrapper`, `ObjectResolverTable` DOF-Harvester, 64 KiB Coverage-Bitmap) direkt gegen `sui-fork` (`127.0.0.1:9002`), um tiefe, protokollübergreifende Flashloan-PTB-Sequenzen zu mutieren.
   - **Bidirektionale SMT-Brücke (`Z3` + `cvc5`):**
     - Hängt `Movy` oder `Belobog` an einer komplexen `u256`/`Q64.64`-Guard-Bedingung (`SolveOutcome::Timeout`), lösen `Z3` und `cvc5` die Bedingung bitgenau:
       - **Bei `SAT`:** Die exakten Variablenwerte werden als konkreter Seed in die Queue von `Movy` und `Belobog` injiziert $\to$ Guard sofort durchbrochen!
       - **Bei `UNSAT`:** Der tote Pfad wird aus dem Speicher geprunt $\to$ kein RAM-Waste, keine Endlosschleifen!

4. **Stufe 5 — Das 2-Zeugen-Gate (`Gate B`, `93,5 %` Bayes-Präzision) & Ledger-Beweis (`PARALLAX`):**
   - Kein einzelnes Tool darf allein einen Alarm auslösen ($61{,}36\,\%$ Präzision reicht nicht). Erst wenn **Zeuge 1** (`Movy TreeTracer/Oracle` oder `Belobog 10-Oracle`) **UND** **Zeuge 2** (`Skry`, `Z3/cvc5 SAT-Modell` oder `sui-prover` Gegenbeispiel) unabhängig anschlagen ($\mathbf{93{,}46\,\%}$ Bayes-Präzision), geht die PTB an `sui-fork` (`:9002`).
   - Nur wenn die reale Ausführung auf Checkpoint `339738000` (unter Beachtung der On-Chain Circuit-Breaker `Gate D`) eine positive Netto-Extraktion
     $$E_{\text{anom}} = \Delta V_{\text{extracted}} - F_{\text{legitimate}} - M_{\text{baseline}} - G_{\text{gas}} > \tau_{\text{explainable}}$$
     beweist, wird der Fund mit `blake3`-Hash in **Cloud Spanner (`VerifiedFinding`)**, **BigQuery (`verified_bounties`)**, **Neo4j (`:7687`)** und **Sophia III** festgeschrieben.
