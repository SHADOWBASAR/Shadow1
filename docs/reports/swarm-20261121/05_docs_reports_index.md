# 05 — SHADOW Docs-, Reports- & Steuerdokumente-Index (READ-ONLY)

- **Geprüfter Checkout:** `C:/Users/User/Desktop/Shadow1` (Branch `feat/movy-01-06-integration`, HEAD `bd411f8`, Stand Analyse: `2026-11-21`, **0 Schreiboperationen im Repo**)
- **Maschinenlesbare Volltabelle (CSV):** [`05_docs_reports_index.csv`](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/05_docs_reports_index.csv) (`283` Einträge)

## 1. Kennzahlen auf einen Blick

| Kennzahl | Wert | Detail |
|---|---|---|
| `.md`/`.json` unter `docs/` gesamt | **283** (9.46 MB) | `163` `.md`, `120` `.json` |
| Davon git-getrackt | **242** (7.98 MB) | `237` clean, `5` dirty/modified im Working Tree |
| Davon git-ignoriert (lokal vorhanden) | **41** (1.48 MB) | `37` in `heavy_worker_recon_20261114/`, `3` in `gcloud_inventory_20261114/`, `1` Streu-Buildartefakt `docs/reports/_f6_standalone/target/.rustc_info.json` |
| Verlinkt aus Hub und/oder Master | **78 / 283 (27.6 %)** | `36` in beiden, `16` nur Hub, `26` nur Master |
| **Verwaist (weder Hub noch Master)** | **205 / 283 (72.4 %)** | **`164` git-getrackte** (`78` `docs/`-Root, `74` `docs/reports/`, `10` `recovery-evidence/`, `2` `history/`) + `41` git-ignorierte |
| 7. Steuerdokument außerhalb `docs/` | `implementation_plan.md` | `3.520` Zeilen, `702.956 B` (`686,5 KB`), dirty `M` |
| `artifacts/` (Top-Level, nicht tief traversiert) | `20` Einträge | `17` Ordner (`b1-causal-integration-2026-11-17`, `c06-operational-acceptance-2026-11-17`, `ci-evidence`, `cutover-2026-11-14`, `gcloud_inventory_20261114`, `indexing`, `jobs`, `logs`, `manifests`, `openclaw-vm-python-backends-2026-11-17`, `recovery-v10.1`, `ref-run-2026-11-17`, `ref-run-2026-11-18`, `runtime-repair-2026-11-17`, `system-index`, `telemetry`, `test-results`) + `3` Dateien (`README.md`, `jetson-source-audit-2026-11-17.json`, `python-unit-summary.json`) |

> **Hinweis zu defekten/fehlenden Verweisen in `docs/00-NAVIGATION-HUB.md` (L79):** Die beiden dort erwähnten Berichte `docs/reports/web-github-mcp-movy-belobog-pyth-audit-2026-11-15.json` und `docs/reports/downloads-and-00-docs-deep-extraction-2026-11-15.json` sind lokal wie ausgewiesen nicht vorhanden (`exists=False`). Zudem liegt unter `docs/reports/_f6_standalone/target/` ein git-ignorierter Rust-Debug-Build-Baum (inkl. `.rustc_info.json`), der nicht in `docs/reports/` gehört.

## 2. Widersprüche zwischen den 7 Steuerdokumenten (mit Zeilenbelegen)

### 2.1 Bestandsmatrix der 7 Steuerdokumente

| Dokument | Zeilen / Größe | Git-Status (`HEAD bd411f8`) | Gemeldeter Stand / Revision | Gemeldeter aktueller Auftrag | `core_loop` / `full_loop` | Genannte Owner / Koordinatoren |
|---|---|---|---|---|---|---|
| `docs/00-MASTER-ARCHITECTURE-PLAN.md` | 3.656 / 407 KB | `clean` (Git 2026-11-19) | L29 `10.11.2026`; L3582 `main 9d21b546`; L3656 `19.11. d34bcd9` | L11 verweist auf `coordination.json`; L23 „Sovereign-Kaskade → 7 PropertySpec“; L3656 endet bei V13 `Paket V` | L3656 `true` / `false` | L29 Gemini 4 Argon (hist.); L3250 Verweis auf `coordination.json` |
| `docs/00-NAVIGATION-HUB.md` | 137 / 23,5 KB | `clean` (Git 2026-11-19) | L1/L3/L60 `19.11. d34bcd9`; L101 `15.11.2026`; L121 `f02f654c` | L3/L60 V13 `Paket V`; L14 `coordination.json#/current_execution`; L62 `C-ARCHITECTURE-COMPLETE-20261117-01` | L96 `true` / L71 `false` | L71/L125 W1 GitHub Copilot; L5 ARGON Pakete R/J/V |
| `docs/00-EDITOR-HANDOFF.md` | 386 / 80,2 KB | **`M` (dirty)** | L39 `19.11. d34bcd9`; L168 `21.11.2026`; L280 `16.11.`; L385 `17.11. 9d21b546` | **L168 Owner-Auftrag 21.11. (A–J, `#restoration-evidence-contract`), P3 kein Startsignal** vs. L176–177 `coordination.json#/current_execution/next_action` (sagt noch P3!) | L48 `true` / `false` | L156 ARGON (Runtime/Ops), Codex (Prüfung), W1 Copilot |
| `docs/00-PROGRESS.md` | 794 / 152,9 KB | `clean` (Git 2026-11-20) | L3 `20.11. 03:15 CET` (`d34bcd9`, `bf36a67`, `6c7b75d`, `87f83e7`, `A-20261120-P25-LIVE-01`) | **L12 Nächster Schritt: Phase P3** (kein 21.11.-Override, keine `bd411f8`-Commits) | L3 `true` / `false` | L4/L10 ARGON/Lead + RO-Reviewer `f5fb8876` |
| `docs/progress.json` | 1.114 / 74,5 KB | **`M` (dirty)** | **L3 `restoration_2026_11_21_1932`** vs. L4 `updated_at=2026-11-20T03:15`, L5/L12 `d34bcd9`, L1072 `87f83e7` | **L3 `next_step`: E2E-Run-ID/Artefakt beschaffen** vs. L6 `current_phase=V13_LIVE_CUTOVER...` vs. L1069 `v14_p25` | L13/L1111 `true` / `false`, aber **L3 stuft `A-20261119-V13-CUTOVER-PAKETV-01` als `historical_only` ein & `vm_execution=false`** | L3 `restoration`; L156–190 hist. Specialists E0/A/B/CD; L683 `next_owner=ARGON` |
| `docs/coordination.json` | 620 / 38,3 KB | **`M` (dirty)** | L3 `date=2026-11-19`; L4/L278 `updated_at=2026-11-20T03:15`; L280/L307 `d34bcd9`; L390 `bf36a67`; **L276/L290 `2026_11_21`** (kein `bd411f8`) | **L276 `owner_override_2026_11_21` („historical P3 priorities below do not dispatch work“)** vs. **L287–289 `next_action`/`execution_priority` = Phase P3 aktiv** vs. L290–298 Mischqueue (`4× OWNER-RESTORE-*` + `2× P3-*`) | L289/L320/L355 `true` / `false`; L294 VM-E2E `blocked` | **L5 `Codex coordinates`** vs. **L393 `coordinator: ARGON`** vs. **L291–297 `shadow-coordinator` / `shadow-framework-engineer` / `ARGON`** |
| `implementation_plan.md` | 3.520 / 703,0 KB | **`M` (dirty)** | L1 `v13.0`; **L2511 `21.11.2026`**; L3088 `19.11.`; L3364/L3437 `20.11.`; **L3439/L3443 nennt `HEAD bd411f8` & VM `a1a0df41` dirty** | L2509–2516 `#restoration-evidence-contract` (21.11.) vs. L3333/L3385 „P3 ist der aktuelle Hand-off“ (20.11.) vs. L2560 `§31.13` „AUSFÜHRUNG ANHALTEN“ | L3379/L3431/L3513 `true` / `false`; **L3449 nennt 6 offene Kognitions-Schleifenlücken** | L3385/L3429 `ARGON` (P3), `Codex` (`:9101`), `Copilot` (`W1`) |

### 2.2 Konkrete Widersprüche nach Dimension (mit Zeilenbelegen)

#### A. Aktueller Auftrag & Arbeitszeiger (schwerwiegendster Konflikt)
1. **Selbstwiderspruch in `docs/coordination.json` (`current_execution`):** `L276` (`owner_override_2026_11_21`) erklärt ausdrücklich `"historical P3 priorities below do not dispatch work"` und setzt `implementation_plan.md#restoration-evidence-contract` als verbindlich. Unmittelbar darunter weisen `L287` (`next_owner`), `L288` (`next_action`) und `L289` (`execution_priority`) aber unverändert **Phase P3** als aktiven Auftrag an (`"Phase P3 implementation active: first local package is static Codewissen JSONL projection"`). Die Queue `active_implementation_queue_20261121` (`L290–298`) mischt 4 `OWNER-RESTORE-*`-Pakete (wobei `L291` sagt `"P3 queue priority superseded"`) mit 2 aktiven `P3-*`-Paketen (`P3-SMT-EVIDENCE-BOUNDARY` `L292`, `P3-KNOWLEDGE-STORE-INGESTION` `L297` mit `status="next_after_projection"`).
2. **Veraltete Pointer innerhalb `docs/coordination.json`:** `L281` (`entry`), `L282` (`architecture`), `L283` (`implementation`) zeigen noch auf die V13-Anker vom 19.11. (`#audit-20261119-verified-baseline`, `#v13-cooperative-handoff-contract`, `#v13-audit-corrections-20261119`), **nicht** auf `#restoration-evidence-contract` (`implementation_plan.md:2509`). `L285` (`state_pointer`) zeigt auf `docs/progress.json#/v14_p25_...` (20.11.) statt auf `docs/progress.json#/restoration_2026_11_21_1932` (`docs/progress.json:3`).
3. **Selbstwiderspruch in `docs/00-EDITOR-HANDOFF.md`:** `L168` (dirty, 21.11.) widerruft P3 als Startsignal (`"Der P3-Zeiger vom 20.11. bleibt historischer Nachweis und ist kein Startsignal"`), während `L176–177` direkt darunter anweisen, den nächsten Schritt **ausschließlich** aus `coordination.json#/current_execution/next_action` zu lesen — dort steht aber noch **Phase P3** (`docs/coordination.json:288`).
4. **Clean vs. Dirty Split der Steuerdateien:** `docs/00-PROGRESS.md` (`L1–12`, clean) führt **Phase P3** als nächsten Schritt und kennt den 21.11.-Owner-Override nicht. `docs/00-NAVIGATION-HUB.md` (`L3, L60`, clean) und `docs/00-MASTER-ARCHITECTURE-PLAN.md` (`L3656`, clean) enden sogar noch bei **V13 `Paket V` (19.11., `d34bcd9`)** und kennen weder V14 P0–P2.5 noch P3 noch den 21.11.-Vertrag. In `docs/00-MASTER-ARCHITECTURE-PLAN.md:23` steht zudem noch eine ältere „Nächste Umsetzung: Sovereign-Kaskade → sieben PropertySpec-Ausgaben“.
5. **Chronologische Inversion in `implementation_plan.md`:** `#restoration-evidence-contract` (21.11.) liegt mitten im Dokument bei `L2509–2516`, `§31.13` (`L2560`, 18.11.) trägt einen „AUSFÜHRUNG ANHALTEN“-Banner, `§31.16` (`L3088–3460`, 19.–20.11.) meldet `L3333`/`L3385` P3 als aktuellen Hand-off, und erst am **Dateiende** (`L3461–3518`) steht wieder das ältere `§31.15.10` (`#v13-audit-corrections-20261119`, 19.11.).

#### B. HEAD, Revision, Zeitstempel & laufendes VM-Binary
1. **6 verschiedene Revisions-/Datumstände in 7 Dokumenten vs. realem `HEAD bd411f8`:**
   - Realer Desktop-Checkout: Branch `feat/movy-01-06-integration`, **`HEAD bd411f8`** (20.11., 12 Commits nach `87f83e7` / P2.5) + dirty Working Tree.
   - `implementation_plan.md:3439,3443`: einziges Steuerdokument, das `bd411f8` nennt — und gleichzeitig dokumentiert, dass der VM-Checkout auf **`a1a0df417b7e...` + dirty `main.rs`/`storage_router.rs` + untracked `bandit_policy.rs`** steht (`L3443`, also keine Source-to-Running-Attestation von `bd411f8` zum laufenden VM-Binary).
   - `docs/00-PROGRESS.md:3`: nennt `d34bcd9`, `bf36a67`, `6c7b75d`, `87f83e7` (20.11. 03:15 CET); die 12 folgenden P3-/Doku-Commits bis `bd411f8` fehlen.
   - `docs/coordination.json:3,4,278,280,307,390`: `date="2026-11-19"`, `updated_at="2026-11-20T03:15:00+01:00"` (nicht aktualisiert trotz 21.11.-Einträgen in `L276`/`L290`!), `base_commit="d34bcd9"`, `evidence.commit_sha="d34bcd9"`, `p0_commit="bf36a67"`.
   - `docs/progress.json:3,4,5,12,1072`: `L3` ist vom `2026-11-21 19:32`, aber `L4` (`updated_at`) steht auf `2026-11-20T03:15`, `L5`/`L12` auf `d34bcd9` (19.11.), `L1072` auf `87f83e7` (20.11.).
   - `docs/00-NAVIGATION-HUB.md:1,3,101,121`: nennt nebeneinander `19.11.2026` (`d34bcd9`), `Stand: 15. November 2026` (`L101`) und `Codebasis: f02f654c...` (`L121`).
   - `docs/00-MASTER-ARCHITECTURE-PLAN.md:29,3582,3656`: Kopfzeile `Stand: 10. November 2026` (`L29`), `main 9d21b546` (`L3582`), Live-Anker `19.11. d34bcd9` (`L3656`).
2. **Widersprüchliches Live-VM-Binary:** `docs/coordination.json:311–313` (`evidence.live_vm_binaries`) nennt noch das alte V13-Controller-Binary `d0c14c98...` (`d34bcd9`), während `docs/coordination.json:288–289`, `docs/00-PROGRESS.md:10`, `docs/progress.json:1101–1102` und `implementation_plan.md:3443` das neuere P2.5-Binary **`6039991f...` (PID `3630782`)** nennen — und `docs/progress.json:3` meldet zuletzt **`runtime_binding: "UNKNOWN: later SSH unit probe timed out"`**.

#### C. Status-Flags (`core_loop_accepted`, `full_loop_accepted`, Phasen & Zählwerte)
1. **`full_loop_accepted = false`:** Als einziges Flag über alle 7 Dokumente konsistent (`coordination.json:289,320,356`, `progress.json:5,14,138,1112`, `00-PROGRESS.md:3`, `00-EDITOR-HANDOFF.md:48`, `00-NAVIGATION-HUB.md:71`, `00-MASTER-ARCHITECTURE-PLAN.md:3584,3656`, `implementation_plan.md:3379,3431,3513`).
2. **`core_loop_accepted = true` vs. Herabstufung auf `historical_only` / unbewiesene kognitive Schleife:**
   - Alle 7 Dokumente führen formal `core_loop_accepted = true` (gebunden an V13 `d34bcd9` / `A-20261119-V13-CUTOVER-PAKETV-01`, u. a. `progress.json:10–13`, `coordination.json:355`, `00-PROGRESS.md:3`, `00-MASTER-ARCHITECTURE-PLAN.md:3656`).
   - Dem widersprechen drei neuere Befunde direkt: (a) `docs/progress.json:3` (`restoration_2026_11_21_1932`) stuft **`A-20261119-V13-CUTOVER-PAKETV-01` explizit als `historical_only`** ein (`status="local_readback_verified_current_e2e_unbound"`, `e2e_reference=null`, `vm_execution=false`); (b) `docs/coordination.json:294` blockiert VM-E2E mangels isoliertem Ziel (`blocked_waiting_for_separate_isolated_execution_target_after_all_local_slices_passed`); (c) `implementation_plan.md:3449` benennt nach der 20.11.-VM-Stichprobe **6 ungeschlossene Kernpunkte** der kognitiven Schleifenabnahme (kausale Folgeauswahl, Restart-Reload-Parität, Upgrade-Staleness, direkter Kùzu-/Neo4j-Readback, Graph/Recall→Movy-Eingabe, Framework-übergreifender 8-Glieder-Trace).
3. **Veraltetes `current_phase`-Flag in `docs/progress.json`:** `L6` meldet `current_phase="V13_LIVE_CUTOVER_AND_PAKET_V_CORE_LOOP_ACCEPTED"`, obwohl dieselbe Datei V14 `P0`/`P1`/`P2-Rev`/`P2.5` (`L919–1113`) und `restoration_2026_11_21_1932` (`L3`) enthält.
4. **Zählwert-Drift:** Systemd/Services werden teils als **`8/8`** (`coordination.json:318`, `progress.json:5`, `00-EDITOR-HANDOFF.md:44`, `implementation_plan.md:3509`), teils als **`9/9`** (inkl. Docker `shadow-neo4j`: `coordination.json:288–289`, `00-PROGRESS.md:10`, `progress.json:1103`) angegeben. Katalogmuster schwanken zwischen **`94`** (`00-NAVIGATION-HUB.md:89,93`), **`82` valide / `12` korrupte Stubs** (`00-PROGRESS.md:21`) und **`68` Metadata / `75` real** (`implementation_plan.md:3251`).

#### D. Owner-, Coordinator-, Claim- & Worktree-Angaben
1. **Drei konkurrierende Koordinatoren-/Owner-Namensräume in `docs/coordination.json`:**
   - `L5` (`authority`): **`Codex coordinates`**, GitHub Copilot owns migration.
   - `L393` (`accepted_plan_claims.coordinator`): **`ARGON`** (alle 3 Pakete `AGENT-A/B/C` in `L396–429` stehen bereits auf `status="completed"`).
   - `L287` (`current_execution.next_owner`): **`ARGON`** (P3), `Codex` (`:9101` Exporter), `GitHub Copilot` (`W1`).
   - `L291–297` (`active_implementation_queue_20261121`): **`shadow-coordinator`** (3 Pakete), **`shadow-framework-engineer`** (2 Pakete), **`ARGON`** (1 Paket `P3-KNOWLEDGE-STORE-INGESTION`).
2. **Exporter-Claim abgeschlossen vs. aktiv:** `docs/coordination.json:487,498` markiert `codex_exporter_package` als `deployed_and_verified...` mit `next_owner="completed"`, während `docs/coordination.json:287` und `implementation_plan.md:3429` weiterhin `Codex keeps :9101 exporter ownership` als laufenden Claim führen.
3. **Veraltete `tracks` & `communication`-Zeiger in `docs/coordination.json`:** `W1` (`L60–63`) steht noch auf `status="copying_latest_source"` und `W2` (`L94–95`) auf `blocked_on_W1_and_billing` (Stand ~14.11., obwohl `shadow-control` in `shadow-511912` aktiv läuft und Master `L2995` die Billing-Freigabe meldet). `communication.last_argon_message` (`L456–460`) hängt bei `A-20261119-V13-CUTOVER-PAKETV-01` (19.11.), obwohl in `00-PROGRESS.md` bereits vier spätere `A-20261120-*`-Abschlüsse stehen.
4. **Worktree-Referenzen uneinheitlich:** `docs/00-MASTER-ARCHITECTURE-PLAN.md:30` nennt `C:\Users\User\Desktop\shadowworktree`, `docs/coordination.json:535` den historischen inaktiven Worktree `C:\Users\User\.codex\worktrees\devops-bootstrap\Shadow1`, `docs/progress.json:3` meldet `Desktop registered; coordinator workspace not a repository` (der zweite aktive Worktree `C:/Users/User/Desktop/Shadow1-main` fehlt in den Steuerdateien).

## 3. Verteilung nach Ordnern und Themenclustern

### 3.1 Nach Unterordner unter `docs/`

| Unterordner | Gesamt | Getrackt | Git-ignoriert | Verlinkt (Hub/Master) | Verwaist | Volumen |
|---|---:|---:|---:|---:|---:|---:|
| `(docs-root)` | 120 | 120 | 0 | 42 | **78** | 4.84 MB |
| `devops` | 1 | 1 | 0 | 1 | **0** | 0.00 MB |
| `gcloud_inventory_20261114` | 3 | 0 | 3 | 0 | **3** | 0.02 MB |
| `heavy_worker_recon_20261114` | 37 | 0 | 37 | 0 | **37** | 1.46 MB |
| `history` | 3 | 3 | 0 | 1 | **2** | 0.09 MB |
| `recovery-evidence` | 11 | 11 | 0 | 1 | **10** | 0.28 MB |
| `reports` | 108 | 107 | 1 | 33 | **75** | 2.77 MB |

### 3.2 Nach den 8 Themenclustern (Primärcluster + Multi-Label-Abdeckung)

| Themencluster | Primärcluster (Dateien) | Davon verlinkt | Davon verwaist | Multi-Label-Treffer (Primär+Sekundär) |
|---|---:|---:|---:|---:|
| **Movy/Frameworks** | 104 | 18 | 86 | 167 |
| **Graph/Kùzu/CPG** | 2 | 0 | 2 | 15 |
| **Gedächtnis Sophia/Cognee/Neo4j** | 10 | 3 | 7 | 35 |
| **Domänenwissen** | 28 | 5 | 23 | 52 |
| **UCB/Steuerung** | 9 | 5 | 4 | 40 |
| **VM/Betrieb** | 60 | 22 | 38 | 135 |
| **Funde/Evidenz** | 36 | 13 | 23 | 139 |
| **Koordination/Agenten** | 31 | 11 | 20 | 57 |
| **Sonstiges** | 3 | 1 | 2 | 3 |

> *Methodik:* Maschinelle Klassifikation über gewichtete Schlüsselwort-Treffer in Pfad/Titel (`3×`) und den ersten 4.000 Zeichen (`1×`, gekappt) — ohne generische Begriffe wie `sui`/`move`, damit Spezialthemen nicht überdeckt werden. Da viele SHADOW-Berichte Querschnittsaudits sind (z. B. Movy + Kùzu + Sophia + VM), weist die CSV sowohl `primary_cluster` als auch bis zu 3 `clusters` (Multi-Label) aus.

## 4. Verwaiste wichtige Audits (nicht in Hub oder Master verlinkt)

Von den **205** unverlinkten `.md`/`.json`-Dateien sind **164 git-getrackt** und **41 git-ignoriert**. Die wichtigsten verwaisten Audits nach Dringlichkeit:

### 4.1 Kritische verwaiste Audits in `docs/reports/` (git-getrackt, 74 gesamt — Top-Auswahl)

| Pfad | Größe | Git-Datum | Primärcluster | Bedeutung / Grund für Aufnahme |
|---|---:|---|---|---|
| `docs/reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json` *(dirty `M`)* | 33.9 KB | 2026-11-19 | VM/Betrieb | In `GEMINI.md` als Evidenzverzeichnis referenziert & dirty `M`, aber **weder in Hub noch Master verlinkt**! |
| `docs/reports/antigravity-latest-handoff.json` | 39.4 KB | 2026-11-17 | Koordination/Agenten | Vollständiger strukturierter Antigravity-Handoff (`40 KB`), unverlinkt. |
| `docs/reports/antigravity-vm-execution-handoff-2026-11-17.json` | 8.6 KB | 2026-11-17 | Koordination/Agenten | Maschinenlesbares Gegenstück zu `ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md`. |
| `docs/reports/codex-current-state-review-2026-11-17.json` | 7.7 KB | 2026-11-17 | Koordination/Agenten | Unabhängiges Codex-Review des Antigravity-Fortschritts & Remote-Belege. |
| `docs/reports/architecture-platform-review-2026-11-16-codex.json` | 30.6 KB | 2026-11-17 | VM/Betrieb | 31 KB Plattform-/Architektur-Review (Codex, Revision/Working-Tree/Quellen). |
| `docs/reports/paket-a-b2-movy-toolchain-and-8frameworks-2026-11-17.json` | 26.0 KB | 2026-11-17 | Movy/Frameworks | Paket A1/A2/B2 Verifikation: Movy Sovereign Core & 8 Frameworks (+ `.md` `12,6 KB`). |
| `docs/reports/paket-d-ops-reference-and-dr-acceptance-2026-11-17.json` | 38.7 KB | 2026-11-17 | VM/Betrieb | Paket D Ops-Diagnose, Cloud Logging/Monitoring & DR-Abnahme (`39,6 KB` + `.md` `22,8 KB`). |
| `docs/reports/paket-e-ci-codespaces-devops-2026-11-17.json` | 26.1 KB | 2026-11-17 | Movy/Frameworks | Paket E unabhängige CI/DevOps/Codespaces & Closed-Loop-Auditierung (`26,8 KB` + `.md` `15,3 KB`). |
| `docs/reports/paket1-hydrogen-storage-checkpoint-writer-manifest-2026-11-16.json` | 21.2 KB | 2026-11-17 | Movy/Frameworks | Hydrogen Speicher-, Checkpoint- & Single-Writer-Manifest (`21,7 KB` + `.md` `15,7 KB`). |
| `docs/reports/paket2-hydrogen-causal-integration-and-selection-shift-2026-11-17.json` | 18.9 KB | 2026-11-17 | Movy/Frameworks | Paket 2 Kausalintegration, MCP/Feedback-Fix & Selection-Shift (`19,3 KB` + `.md` `12,4 KB`). |
| `docs/reports/paket3-verification-2026-11-17.json` | 15.6 KB | 2026-11-17 | UCB/Steuerung | Paket 3 UCB-/Steuerungs-Verifikation (`16,0 KB`) + `paket3-flash-metric-semantics-...` (`12,2 KB` + `.md`). |
| `docs/reports/kuzu-multihop-373k-neo4j-jetson-audit-2026-11-17.json` | 14.7 KB | 2026-11-17 | VM/Betrieb | Kùzu Multi-Hop, 373.740-Suchraum, Neo4j PC/VM, Jetson & 5 Knowledge Stores (`15,0 KB` + `.md` `8,5 KB`). |
| `docs/reports/bigquery-cypherlake-spanner-reverse-etl-2026-11-17.json` | 18.4 KB | 2026-11-17 | Gedächtnis Sophia/Cognee/Neo4j | BigQuery CypherLake, Cloud Spanner `ShadowUnifiedGraph` & Reverse-ETL (`18,9 KB` + `.md` `13,9 KB`). |
| `docs/reports/adaptive-movy-and-multitarget-scaleup-2026-11-17.json` | 11.7 KB | 2026-11-17 | Movy/Frameworks | Adaptive Movy Control, Controller Target Rotation & Multi-Protocol Scaleup (`12,0 KB` + `.md` `10,3 KB`). |
| `docs/reports/external-frameworks-real-builds-2026-11-17.json` | 7.2 KB | 2026-11-17 | Movy/Frameworks | Real Builds & Honest Verification der externen Frameworks (`7,3 KB` + `.md` `6,0 KB`). |
| `docs/reports/adapters-and-controller-wiring-2026-11-17.json` | 7.0 KB | 2026-11-17 | Movy/Frameworks | Adapter- & Controller-Verdrahtungsbericht (`7,2 KB` + `.md` `5,7 KB`). |
| `docs/reports/local-git-vm-completeness-2026-11-17.json` | 17.6 KB | 2026-11-17 | VM/Betrieb | S1 Vollständigkeitsmatrix Lokal vs. GitHub vs. Cloud-VM (`18,1 KB` + `.md` `5,7 KB`). |
| `docs/reports/openclaw-vm-python-backends-2026-11-17.json` | 27.1 KB | 2026-11-17 | Koordination/Agenten | OpenClaw VM Python-Backend-Prüfung (Kùzu/Z3, `27,8 KB`) + `openclaw-four-format-independent-review-2026-11-17.json` (`7,4 KB`). |
| `docs/reports/ops-agent-offline-chain-and-fork-verification-2026-11-17.json` | 28.1 KB | 2026-11-17 | Koordination/Agenten | Ops-Agent Offline-Chain & Fork-Verifikation (`28,7 KB`). |
| `docs/reports/v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-2026-11-16.json` | 7.9 KB | 2026-11-17 | Movy/Frameworks | v12.3 Movy In-Tree Crates, `eval.jsonl`, Graph/Kùzu & Live-Crashes (`8,1 KB`). |
| `docs/reports/fatma-bigquery-copy-2026-11-14.json` | 224.8 KB | 2026-11-17 | Funde/Evidenz | Größter Bericht in `docs/reports/` (`230,2 KB`): vollständiger BigQuery-Migrationsbeleg Fatma→Proton. |
| `docs/reports/hydrogen-kuzu-neo4j-smt-corpus-seed-injection-and-math-loop-2026-11-15.json` | 15.1 KB | 2026-11-17 | Movy/Frameworks | Kùzu/Neo4j/SMT Corpus-Seed-Injektion & Math-Loop (`15,5 KB`) + `hydrogen-bq-cyber-sources-...` (`32,3 KB`). |
| `docs/reports/phase1-vm-storage-kuzu-obs-2026-11-15.json` | 8.9 KB | 2026-11-17 | Graph/Kùzu/CPG | VM Storage / `kuzu_cpg_engine.py` / Kùzu-Observability (`9,1 KB`). |
| `docs/reports/kuzu-rust-backend-audit-2026-11-13.json` | 5.7 KB | 2026-11-13 | Gedächtnis Sophia/Cognee/Neo4j | Bounded Audit Rust Graph-/Context-Crates vs. Python Kùzu-Backend (`5,8 KB`). |
| `docs/reports/graph-continuity-audit-2026-11-13.json` | 9.9 KB | 2026-11-13 | Gedächtnis Sophia/Cognee/Neo4j | BigQuery Graph-Kontinuitätsaudit (`10,2 KB`). |
| `docs/reports/target-framework-entrypoints-2026-11-13.json` | 6.1 KB | 2026-11-13 | Movy/Frameworks | Target-Framework-Entrypoints-Audit (`6,2 KB`). |

### 4.2 Wichtige verwaiste Architektur-, Fach- & Fund-Audits in `docs/`-Root (git-getrackt, 78 gesamt — Top-Auswahl)

| Pfad | Größe | Git-Datum | Primärcluster | Bedeutung / Grund für Aufnahme |
|---|---:|---|---|---|
| `docs/67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md` | 125.7 KB | 2026-11-17 | Movy/Frameworks | Größtes verwaistes Fachdokument im Root (`128,7 KB`): Agent Execution Tree & Movy L0–L9 / M1–M8. |
| `docs/47_ESSENTIAL_3010_TO_0311_ARCHITECTURE_RUST_CONTROLLER_AND_FRAMEWORKS_BIBLE.md` | 77.5 KB | 2026-11-17 | Movy/Frameworks | Zentrales Zeitzeugen-/Rekonstruktionsdokument der 30.10.–03.11.-Architektur (`79,4 KB`). |
| `docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md` | 30.3 KB | 2026-11-17 | Movy/Frameworks | In `00-PROGRESS.md:22` als Referenz (`docs/64 §4.1`) zitiert, aber in Hub/Master unverlinkt (`31,0 KB`). |
| `docs/65_DEEP_MATHEMATICAL_MODELS_4096_373740_796_SPACE_AND_MOVE_ARITHMETIC_BIBLE.md` | 26.2 KB | 2026-11-17 | Domänenwissen | Tiefen-Spezifikation des 4096/373.740/796-Suchraums & Move-Arithmetik (`26,9 KB`). |
| `docs/07_CODEX_GAP_REPORT.md` | 34.3 KB | 2026-11-17 | Movy/Frameworks | Codex Status- und Gap-Analyse des Rust-Controllers (`35,1 KB`). |
| `docs/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md` | 25.3 KB | 2026-11-17 | Movy/Frameworks | Vereinigtes Master-Graph-Modell & Anti-FP-Blueprint (`25,9 KB`). |
| `docs/68_FORENSIC_AUDIT_38B_INSTRUCTIONS_10_FRAMEWORKS_AND_CUSTOM_BUILD_PREPARATION.md` | 33.0 KB | 2026-11-17 | Movy/Frameworks | Skeptical Audit 38,11B Instructions & 10 Frameworks (`33,8 KB`). |
| `docs/62_MASTER_128GB_EMERALD_VM_ALL_FRAMEWORKS_GRAPHQL_AND_MATH_BIBLE.md` | 43.9 KB | 2026-11-17 | Movy/Frameworks | Single-VM 96/128 GB Architektur-Blueprint (`44,9 KB`). |
| `docs/15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md` | 40.1 KB | 2026-11-17 | Movy/Frameworks | Move-Dekompilierer-Analyse & Integrationsmatrix (Revela/Skry, `41,1 KB`). |
| `docs/14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md` | 33.1 KB | 2026-11-17 | Movy/Frameworks | Multi-Tier-Speicherpersistenz & Framework-Ausbau (`33,9 KB`). |
| `docs/16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md` | 30.7 KB | 2026-10-30 | Movy/Frameworks | Architekturvergleich Movy vs. Belobog & Domain-Gap-Audit (`31,4 KB`). |
| `docs/34_ADVERSARIAL_FALSIFICATION_AND_ANTI_FP_VERDICT_MATRIX.md` | 20.3 KB | 2026-11-17 | Funde/Evidenz | Adversarial Skeptic & Falsification / Anti-FP Verdict Matrix (`20,8 KB`). |
| `docs/58_BACKUP_TIME_SERIES_RECOVERY_EVIDENCE_MATRIX.md` | 21.0 KB | 2026-11-17 | VM/Betrieb | Backup-Zeitreihe & selektive Recovery-Evidenzmatrix (`21,5 KB`). |
| `docs/61_GOLD_DATA_RECOVERY_MIGRATION_AND_SINGLE_VM_ACCEPTANCE_PLAN.md` | 14.6 KB | 2026-11-17 | VM/Betrieb | Gold-Daten-Recovery, Migration & Single-VM-Abnahmeplan (`15,0 KB`). |
| `docs/04_STORAGE_DATABASES_AND_5_MEMORY_LAYERS.md` | 7.4 KB | 2026-11-13 | Gedächtnis Sophia/Cognee/Neo4j | Kompaktspezifikation der 5 Memory-Layer & Datenbanken (`7,6 KB`). |
| `docs/02_ALL_10_FRAMEWORKS_INPUT_OUTPUT_SPEC.md` | 13.7 KB | 2026-11-13 | Movy/Frameworks | Input/Output-Spezifikation aller 10 Frameworks (`14,0 KB`). |
| `docs/05_RUST_MODULES_CRATES_AND_MOVY_ADAPTED.md` | 8.1 KB | 2026-11-13 | Movy/Frameworks | Rust-Module, Crates & `movy-adapted`-Isolationsarchitektur (`8,3 KB`). |
| `docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md` | 17.4 KB | 2026-10-29 | Koordination/Agenten | Architekturvergleich OpenClaw vs. Codex CLI (`17,8 KB`). |
| `docs/COMPLETE_CONVERSATION_HISTORY.md` | 193.6 KB | 2026-10-29 | Koordination/Agenten | Historisches Gesamttranskript (`198,2 KB`, 29.10.2026) — reine historische Quelle. |
| `docs/HEAVY_WORKER_24_30_OCT_RECONSTRUCTION.md` | 9.4 KB | 2026-11-17 | Movy/Frameworks | Rekonstruktion der Heavy-Worker-Timeline 24.–30.10. (`9,6 KB`). |
| `docs/FINDINGS_16_RECHECK_20261114.md` | 8.4 KB | 2026-11-17 | Movy/Frameworks | Offline-Movy-Recheck der historischen 16 Findings (`8,6 KB`). |
| `docs/72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md` | 15.9 KB | 2026-11-17 | Movy/Frameworks | Lead-Architect Forensik & Framework-Completion-Plan (`16,2 KB`). |

### 4.3 Verwaiste Dateien in `docs/recovery-evidence/` & git-ignorierte Altbestände (`docs/heavy_worker_recon_20261114/`, `docs/gcloud_inventory_20261114/`)

- **`docs/recovery-evidence/` (10 von 11 Dateien nicht direkt in Hub/Master verlinkt; Hub L137 verlinkt nur `recovery-evidence/README.md`):** Enthält `manifest.json` (`4,7 KB`), die Cutover-Belege `cutover-2026-11-13/{bq-cutover.json (207,6 KB), spanner-restore-journal.json (10,0 KB), gcs-soft-deleted-preserved.json, gcs-metadata-archive-receipt.json, compute-copy-summary.json}` sowie `jetson-originals/readable_backup/{08_..., 14_..., PROVENANCE_GAPS.md}`.
- **Git-ignorierte lokale Recon-Bestände (`41` Dateien, `1,48 MB`, 0 in Hub/Master verlinkt):**
  - `docs/heavy_worker_recon_20261114/` (`37` Dateien, `1,46 MB`): historische Belobog-/Heavy-Worker-Dumps vom 30.10.–14.11., u. a. `brain/MASTER_473_VERIFIED_PRODUCTION_FINDINGS_CATALOG.md` (`338,7 KB`), `brain/33_EXHAUSTIVE_286_AUTONOMOUS_FINDINGS_CATALOG.md` (`265,1 KB`), `brain/ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md` (`38,7 KB`), `backups_20261030/{synthesized_cross_protocol_defect_missions.json, multi_framework_verification_report.json}`, `v2_knowledge/{foundry_belobog_movy_provers_and_vm_cache_synthesis.md, openclaw_foundry_skeptical_audit_synthesis.md}`, `vm_configs/*.json`. **Achtung Evidenzgrenze:** Historische unbestätigte Kataloge/Snapshots — keine aktuellen E2/E3-Belege!
  - `docs/gcloud_inventory_20261114/` (`3` Dateien, `20 KB`): `GMX_ACCOUNT.md`, `INVENTORY.md`, `inventory.json` (historisches GCP-Inventar vom 14.11.).
  - `docs/reports/_f6_standalone/target/.rustc_info.json` (`1` Datei, `642 B`): Streu-Buildartefakt eines Debug-Builds im Reports-Verzeichnis.

## 5. Vollständiger Index aller `.md`/`.json` in `docs/` (`283` Dateien)

Die identische Volltabelle im maschinenlesbaren CSV-Format liegt direkt daneben: [`05_docs_reports_index.csv`](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/05_docs_reports_index.csv).

### 5.1 `docs/` Root (120 Dateien, alle git-getrackt)

| Pfad | Größe | Datum (`git log -1` / mtime) | Status | Titel / Erste Überschrift | Themencluster | Hub/Master |
|---|---:|---|---|---|---|---|
| `docs/00-AGENT-COMMUNICATION.md` | 294.0 KB | 2026-11-20 | **MOD** | SHADOW — laufende Kommunikation Codex ↔ ARGON | Koordination/Agenten | Hub+Master |
| `docs/00-EDITOR-HANDOFF.md` | 78.3 KB | 2026-11-19 | **MOD** | Verifiziertes 5-Pakete-Read-Only-Audit (`2026-11-19T10:24–10:40Z`, `A-2026111… | Funde/Evidenz; UCB/Steuerung; Domänenwissen | Hub+Master |
| `docs/00-EXECUTION-AND-COORDINATION.md` | 17.1 KB | 2026-11-18 | trk | SHADOW — gemeinsamer Ausführungs- und Koordinationsplan | Koordination/Agenten; Movy/Frameworks; Gedächtn… | Hub+Master |
| `docs/00-FUNCTION-RECONCILIATION.md` | 4.6 KB | 2026-11-13 | trk | SHADOW — Funktionsvergleich historisch / aktuell | Movy/Frameworks; Funde/Evidenz | Hub+Master |
| `docs/00-MASTER-ARCHITECTURE-PLAN.md` | 397.7 KB | 2026-11-19 | trk | 00-MASTER-ARCHITECTURE-PLAN — SHADOW (Sui Move Multi-Protocol Bug Bounty & De… | Koordination/Agenten; VM/Betrieb | Hub+Master |
| `docs/00-MASTER-EXTENSION-PLAN-v1.md` | 4.5 KB | 2026-11-10 | trk | 00-MASTER — Erweiterungsplan v1 (Ausführungs-Architektur, 2026-11-10) | VM/Betrieb; UCB/Steuerung; Koordination/Agenten | Master |
| `docs/00-NAVIGATION-HUB.md` | 23.0 KB | 2026-11-19 | trk | SHADOW — Navigation und Nachweisstand (redaktioneller Abgleich: 19.11.2026) | Koordination/Agenten; VM/Betrieb; Funde/Evidenz | Hub+Master |
| `docs/00-PROGRESS.md` | 149.3 KB | 2026-11-20 | trk | V14 Phase P2.5 Live-Cutover: P0-Security, Fail-Closed Anti-FP-Gate, `Skry`/`K… | Movy/Frameworks; VM/Betrieb; Graph/Kùzu/CPG | Hub |
| `docs/00-RECOVERY-PRIORITY.md` | 4.8 KB | 2026-11-13 | trk | P0 — Vorhandenen SHADOW-Betrieb wiederherstellen | VM/Betrieb | Master |
| `docs/00-STATUS-UND-TOKENBERICHT-2026-11-13.md` | 23.3 KB | 2026-11-13 | trk | SHADOW – Gesamtstatus und Tokenbericht | Koordination/Agenten | nein |
| `docs/00-TAGESSTATUS-UND-FEHLER-LEDGER.md` | 8.0 KB | 2026-11-10 | trk | 00-TAGESSTATUS-UND-FEHLER-LEDGER: Was heute gemacht wurde · Wo Fehler sind · … | Movy/Frameworks; Koordination/Agenten | nein |
| `docs/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md` | 64.9 KB | 2026-11-17 | trk | 00: SYSTEMATISCHER TEIL-FÜR-TEIL-PLANUNGSVERGLEICH & CLOSED-LOOP-GESAMTSYNTHE… | Koordination/Agenten; Funde/Evidenz | Master |
| `docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md` | 18.0 KB | 2026-11-17 | trk | Technische Spezifikation: Alle 10 Frameworks & Rust-Controller Schnittstellen | Movy/Frameworks; UCB/Steuerung | Hub |
| `docs/01_INFRASTRUCTURE_CLOUD_AND_SSH_MAP.md` | 9.0 KB | 2026-11-13 | trk | 01: INFRASTRUCTURE, CLOUD SERVICES & SSH TOPOLOGY MAP | VM/Betrieb | nein |
| `docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md` | 6.8 KB | 2026-10-29 | trk | Persistente Memory- & RAG-Architektur: Google ADK & Azure Foundry IQ | Gedächtnis Sophia/Cognee/Neo4j; Koordination/Ag… | Hub |
| `docs/02_ALL_10_FRAMEWORKS_INPUT_OUTPUT_SPEC.md` | 13.7 KB | 2026-11-13 | trk | 02: ALL 10 FRAMEWORKS INPUT / OUTPUT SPECIFICATION | Movy/Frameworks | nein |
| `docs/03_ALL_STARTUP_SCRIPTS_AND_SERVICES.md` | 15.0 KB | 2026-11-13 | trk | 03: ALL STARTUP SCRIPTS, DAEMONS & SERVICES | Movy/Frameworks; VM/Betrieb; UCB/Steuerung | nein |
| `docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md` | 41.0 KB | 2026-11-17 | trk | Reale Sui & Move Vulnerability-Datenbanken & Ingestion-Pipelines (v2.0 Master… | Domänenwissen; Movy/Frameworks; Funde/Evidenz | Hub |
| `docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md` | 6.2 KB | 2026-10-29 | trk | 04 — Antigravity Desktop, Antigravity IDE & CLI: Tunneling, Sidecar (`agentap… | Koordination/Agenten | nein |
| `docs/04_STORAGE_DATABASES_AND_5_MEMORY_LAYERS.md` | 7.4 KB | 2026-11-13 | trk | 04: STORAGE, DATABASES & THE 5 MEMORY LAYERS | Gedächtnis Sophia/Cognee/Neo4j; Graph/Kùzu/CPG;… | nein |
| `docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md` | 9.4 KB | 2026-10-29 | trk | 05_CHAT_HANDOVER_AND_PROGRESS_LEDGER: Lückenlose Übergabe & Fortschritts-Ledg… | Koordination/Agenten | nein |
| `docs/05_RUST_MODULES_CRATES_AND_MOVY_ADAPTED.md` | 8.1 KB | 2026-11-13 | trk | 05: RUST MODULES, CRATES & MOVY-ADAPTED ISOLATION ARCHITECTURE | Movy/Frameworks; UCB/Steuerung; Funde/Evidenz | nein |
| `docs/06_MATHEMATICAL_MODELS_AND_VERIFICATION_MATRIX.md` | 14.4 KB | 2026-11-17 | trk | 06: MATHEMATICAL MODELS, MARKOV DYNAMICS & VERIFICATION MATRIX | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md` | 96.2 KB | 2026-11-17 | trk | 06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | Master |
| `docs/07_BACKUPS_FINDINGS_CATALOG_AND_COLD_RECOVERY.md` | 13.2 KB | 2026-11-17 | trk | 07: BACKUPS, COMPLETE FINDINGS CATALOG & COLD DISASTER RECOVERY RUNBOOK | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/07_CODEX_GAP_REPORT.md` | 34.3 KB | 2026-11-17 | trk | Project SHADOW — Status- und Gap-Analyse des Rust-Controllers | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/08_LEAD_ARCHITECT_DEEP_RESEARCH_AND_STATE_PRIMAT.md` | 7.0 KB | 2026-11-17 | trk | 08: LEAD ARCHITECT FORENSISCHE RECHERCHE & STATE-PRIMAT (OFFLINE-BACKUP) | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md` | 25.3 KB | 2026-11-17 | trk | 08 — Vereinigtes Master-Graph-Modell, Framework-Logik-Transparenz, Anti-False… | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/09_CROSS_PACKAGE_AND_MULTI_TIER_EXECUTION_MASTER_GUIDE.md` | 16.2 KB | 2026-11-17 | trk | 09-CROSS-PACKAGE-AND-MULTI-TIER-EXECUTION-MASTER-GUIDE | Movy/Frameworks; Funde/Evidenz; UCB/Steuerung | nein |
| `docs/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md` | 49.0 KB | 2026-11-17 | trk | 09: VOLLSPEZIFIKATION DER 20 NATIVEN MOVY-CRATES, 7 ADAPTER-CRATES, 16 SHADOW… | Movy/Frameworks | Hub+Master |
| `docs/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md` | 42.8 KB | 2026-11-17 | trk | 10: ARCHITEKTUR & DATENFLUSS DES GESCHLOSSENEN DOMÄNENWISSENS- & KOGNITIONS-R… | Gedächtnis Sophia/Cognee/Neo4j; Movy/Frameworks… | Hub+Master |
| `docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md` | 26.5 KB | 2026-11-17 | trk | 10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md | Movy/Frameworks | nein |
| `docs/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md` | 30.4 KB | 2026-11-17 | trk | 11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md` | 52.3 KB | 2026-11-17 | trk | 12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md` | 31.5 KB | 2026-11-17 | trk | 13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md` | 33.1 KB | 2026-11-17 | trk | 14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md` | 40.1 KB | 2026-11-17 | trk | 15: MOVE SMART CONTRACT DECOMPILER ANALYSIS & INTEGRATION MATRIX | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md` | 30.7 KB | 2026-10-30 | trk | 16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md | Movy/Frameworks; Domänenwissen; Funde/Evidenz | nein |
| `docs/17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md` | 16.1 KB | 2026-10-30 | trk | 17. Master Cluster Verification & Zero-Day Discovery Report | Funde/Evidenz; Domänenwissen; Movy/Frameworks | nein |
| `docs/18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md` | 19.1 KB | 2026-10-30 | trk | 18. Interconnected Cross-Protocol Graph & Zero-Day Action Matrix | Domänenwissen; Movy/Frameworks | nein |
| `docs/19_ZERO_DAY_FORMAL_SPECIFICATIONS_AND_FALSIFICATION_PROOFS.md` | 12.7 KB | 2026-10-30 | trk | 19. Zero-Day Formal Specifications & Falsification Proofs (MSL / Z3 / Anti-FP) | Movy/Frameworks; Domänenwissen; Funde/Evidenz | nein |
| `docs/21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md` | 10.5 KB | 2026-11-17 | trk | 21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md | VM/Betrieb; Gedächtnis Sophia/Cognee/Neo4j; Mov… | Hub+Master |
| `docs/22_AUTONOMOUS_ZERO_DAY_DISCOVERY_AND_CROSS_PROTOCOL_FALSIFICATION_REPORT.md` | 17.2 KB | 2026-10-30 | trk | 22_AUTONOMOUS_ZERO_DAY_DISCOVERY_AND_CROSS_PROTOCOL_FALSIFICATION_REPORT.md | Funde/Evidenz; Domänenwissen | nein |
| `docs/23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md` | 6.7 KB | 2026-11-13 | trk | 23: LIVE MULTI-AGENT EXECUTION & VERIFICATION LEDGER | Funde/Evidenz; Movy/Frameworks | Master |
| `docs/23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md` | 23.0 KB | 2026-10-30 | trk | 23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md | Domänenwissen; Movy/Frameworks; Funde/Evidenz | nein |
| `docs/24_MULTI_VARIATE_SMT_BV_FORMAL_VERIFICATION_REPORT.md` | 22.9 KB | 2026-10-30 | trk | 24. Multi-Variate Non-Linear Constraint Engine: SMT-LIB2 / Z3 Bit-Vector Form… | Movy/Frameworks; Funde/Evidenz; Domänenwissen | nein |
| `docs/24_UNIFIED_OMNI_DIMENSIONAL_HYPER_AGENT_AND_FULL_AUDIT_REPORT.md` | 14.3 KB | 2026-10-30 | trk | 24_UNIFIED_OMNI_DIMENSIONAL_HYPER_AGENT_AND_FULL_AUDIT_REPORT.md | Domänenwissen; Movy/Frameworks; Koordination/Ag… | nein |
| `docs/25_DEFINITIVE_OMNI_DIMENSIONAL_HYPER_VERIFICATION_REPORT.md` | 32.9 KB | 2026-10-30 | trk | 25. DEFINITIVE OMNI-DIMENSIONAL HYPER-VERIFICATION REPORT | Funde/Evidenz; Domänenwissen; Movy/Frameworks | nein |
| `docs/26_DEEP_OMNI_DIMENSIONAL_ZERO_DAYS_VERIFICATION_REPORT.md` | 25.0 KB | 2026-10-30 | trk | 26. DEEP OMNI-DIMENSIONAL ZERO-DAYS & MULTI-PROTOCOL EVIDENCE SYNTHESIS REPORT | Funde/Evidenz | nein |
| `docs/27_DEEP_COMBINATORIAL_ORACLE_AND_LENDING_ZERO_DAYS_REPORT.md` | 13.7 KB | 2026-10-30 | trk | 27_DEEP_COMBINATORIAL_ORACLE_AND_LENDING_ZERO_DAYS_REPORT.md | Funde/Evidenz; Movy/Frameworks; Domänenwissen | nein |
| `docs/28_DEEPBOOK_MARGIN_AND_PROTOCOL_ZERO_DAYS_REPORT.md` | 18.8 KB | 2026-10-30 | trk | 28_DEEPBOOK_MARGIN_AND_PROTOCOL_ZERO_DAYS_REPORT.md | Domänenwissen; Funde/Evidenz | nein |
| `docs/29_PRIME_VAULTS_AND_ORACLE_ZERO_DAYS_REPORT.md` | 14.6 KB | 2026-10-30 | trk | 29_PRIME_VAULTS_AND_ORACLE_ZERO_DAYS_REPORT.md | Domänenwissen; Funde/Evidenz; VM/Betrieb | nein |
| `docs/30_COMPREHENSIVE_EXPANDED_ZERO_DAYS_AND_VM_PERFORMANCE_AUDIT.md` | 17.9 KB | 2026-10-30 | trk | Comprehensive Defensive Security Suite Audit: VM Framework Performance, Real … | Movy/Frameworks; VM/Betrieb; Funde/Evidenz | nein |
| `docs/31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md` | 68.2 KB | 2026-10-30 | trk | Project SHADOW: Kanonischer Gesamtkatalog aller 56 Verifizierten Zero-Days | Domänenwissen; Movy/Frameworks; Funde/Evidenz | Master |
| `docs/32_MASTER_COMPREHENSIVE_ALL_REAL_ZERO_DAYS_AND_PROVER_CATALOG.md` | 14.1 KB | 2026-11-17 | trk | 32. Master Comprehensive All Real Zero-Days & Formal Prover Catalog | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/34_ADVERSARIAL_FALSIFICATION_AND_ANTI_FP_VERDICT_MATRIX.md` | 20.3 KB | 2026-11-17 | trk | 34. Adversarial Skeptic & Falsification Report: Definitive Anti-FP Verdict Ma… | Funde/Evidenz; Movy/Frameworks | nein |
| `docs/35_FORMAL_PROVER_MSL_AND_SMT_CONSTRAINT_VERIFICATION_REPORT.md` | 22.5 KB | 2026-11-17 | trk | 35_FORMAL_PROVER_MSL_AND_SMT_CONSTRAINT_VERIFICATION_REPORT.md | Domänenwissen; Funde/Evidenz; Movy/Frameworks | nein |
| `docs/36_AUTONOMOUS_FRAMEWORK_FEEDBACK_LOOP_AND_CONTINUOUS_REINFORCEMENT.md` | 4.2 KB | 2026-11-17 | trk | 36-AUTONOMOUS-FRAMEWORK-FEEDBACK-LOOP: Kontinuierliche Feedback- & Verstärkun… | Movy/Frameworks; Domänenwissen | nein |
| `docs/37_WORKER1_C3_HIGHMEM_MIGRATION_AND_START_SCRIPTS.md` | 6.9 KB | 2026-11-17 | trk | 37-WORKER1-C3-HIGHMEM-MIGRATION: Kanonische Startskripte & 64 GB VM-Setup | VM/Betrieb; Movy/Frameworks | nein |
| `docs/38_FORMAL_INVARIANT_VERIFICATION_AND_TELEMETRY_REPORT.md` | 14.2 KB | 2026-11-17 | trk | 38_FORMAL_INVARIANT_VERIFICATION_AND_TELEMETRY_REPORT.md | Funde/Evidenz; Domänenwissen; Movy/Frameworks | nein |
| `docs/39_VM3_DEDICATED_DECOMPILER_AND_CLUSTER_TOPOLOGY_REPORT.md` | 14.6 KB | 2026-11-17 | trk | 39_VM3_DEDICATED_DECOMPILER_AND_CLUSTER_TOPOLOGY_REPORT: Dedizierte VM 3 Deco… | Movy/Frameworks; VM/Betrieb | nein |
| `docs/40_AUTONOMOUS_CROSS_PROTOCOL_INVARIANT_AUDIT_REPORT.md` | 35.5 KB | 2026-11-17 | trk | 40_AUTONOMOUS_CROSS_PROTOCOL_INVARIANT_AUDIT_REPORT.md | Domänenwissen; Funde/Evidenz; Movy/Frameworks | nein |
| `docs/41_AUTONOMOUS_CONTINUOUS_CLUSTER_FINDINGS_REPORT.md` | 10.5 KB | 2026-11-17 | trk | 41_AUTONOMOUS_CONTINUOUS_CLUSTER_FINDINGS_REPORT.md | Movy/Frameworks; Funde/Evidenz; Domänenwissen | nein |
| `docs/42_AUTONOMOUS_FEEDBACK_LOOP_CONTINUOUS_TELEMETRY_REPORT.md` | 6.8 KB | 2026-11-17 | trk | 42_AUTONOMOUS_FEEDBACK_LOOP_CONTINUOUS_TELEMETRY_REPORT.md | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/43_MULTI_FRAMEWORK_FORK_VERIFIED_FINDINGS_REPORT.md` | 17.4 KB | 2026-11-17 | trk | 43_MULTI_FRAMEWORK_FORK_VERIFIED_FINDINGS_REPORT.md | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/44_BELOBOG_HIGHMEM_CLOSED_LOOP_AND_7_FRAMEWORK_SYNTHESIS.md` | 22.3 KB | 2026-11-17 | trk | 44_BELOBOG_HIGHMEM_CLOSED_LOOP_AND_7_FRAMEWORK_SYNTHESIS.md | Movy/Frameworks | nein |
| `docs/47_ESSENTIAL_3010_TO_0311_ARCHITECTURE_RUST_CONTROLLER_AND_FRAMEWORKS_BIBLE.md` | 77.5 KB | 2026-11-17 | trk | 1. CHRONOLOGISCHE EVOLUTION & ROOT-CAUSE-VERGLEICH: STÄRKSTER REKONSTRUIERBAR… | Movy/Frameworks; VM/Betrieb; Koordination/Agent… | nein |
| `docs/48_MASTER_IMPLEMENTATION_PLAN_64GB_VM_CONSOLIDATION_AND_LIVE_MCP_TELEMETRY.md` | 6.4 KB | 2026-11-17 | trk | Master-Implementierungsplan: Konsolidierung auf der 8-vCPU / 64 GB RAM VM (`3… | Gedächtnis Sophia/Cognee/Neo4j; VM/Betrieb; Gra… | nein |
| `docs/55_SUILEND_INVARIANT_AND_DEFENSIVE_VERIFICATION_REPORT.md` | 14.9 KB | 2026-11-17 | trk | 55. Suilend Invariant & Defensive Verification Report | Domänenwissen; Funde/Evidenz | nein |
| `docs/56_MARGIN_AND_PERP_INVARIANT_AUDIT_REPORT.md` | 12.3 KB | 2026-11-17 | trk | Project SHADOW: Defensiver mathematischer Invarianten-Prüfbericht | Domänenwissen | nein |
| `docs/57_CLMM_MATH_AND_TICK_INVARIANT_AUDIT_REPORT.md` | 21.6 KB | 2026-11-17 | trk | Defensive Mathematical Invariant Audit: CLMM & Fixed-Point Implementations | Domänenwissen; Funde/Evidenz | nein |
| `docs/58_BACKUP_TIME_SERIES_RECOVERY_EVIDENCE_MATRIX.md` | 21.0 KB | 2026-11-17 | trk | Project SHADOW – Backup-Zeitreihe und selektive Recovery-Evidenzmatrix | VM/Betrieb; Koordination/Agenten; Movy/Framewor… | nein |
| `docs/61_GOLD_DATA_RECOVERY_MIGRATION_AND_SINGLE_VM_ACCEPTANCE_PLAN.md` | 14.6 KB | 2026-11-17 | trk | Project SHADOW – Gold-Daten-Recovery, Migration und Ein-VM-Abnahmeplan | VM/Betrieb; Graph/Kùzu/CPG; Gedächtnis Sophia/C… | nein |
| `docs/62_MASTER_128GB_EMERALD_VM_ALL_FRAMEWORKS_GRAPHQL_AND_MATH_BIBLE.md` | 43.9 KB | 2026-11-17 | trk | 62. MASTER BLUEPRINT: 96/128 GB SINGLE-VM ARCHITEKTUR (`instance-20261104-130… | Movy/Frameworks | nein |
| `docs/63_GROK_DASHBOARD_BOT_MASTER_SPEC_APIS_MCP_SSH_AND_STORAGE.md` | 20.7 KB | 2026-11-17 | trk | 63. GROK DASHBOARD & BOT MASTER-SPEZIFIKATION: ALLE FRAMEWORKS, FUNKTIONEN, S… | VM/Betrieb | nein |
| `docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md` | 30.3 KB | 2026-11-17 | trk | 64: MOVY OFFLINE-ENGINE (L0–L9), 8 MATHEMODELLE (M1–M8 / P1–P8), W1–W10 KANTE… | Movy/Frameworks; VM/Betrieb; Gedächtnis Sophia/… | nein |
| `docs/65_DEEP_MATHEMATICAL_MODELS_4096_373740_796_SPACE_AND_MOVE_ARITHMETIC_BIBLE.md` | 26.2 KB | 2026-11-17 | trk | 65: DEEP MATHEMATICAL MODELS, 4096 / 373.740 / 796 RAUM-ARCHITEKTUR & SUI MOV… | Domänenwissen; Movy/Frameworks; Funde/Evidenz | nein |
| `docs/67_AGENT_EXECUTION_TREE_AND_MOVY_MASTER_STATE.md` | 125.7 KB | 2026-11-17 | trk | DOCS 67: AGENT EXECUTION TREE & VOLLSTÃ„NDIGE MOVY L0â€“L9 / M1â€“M8 / W1â€“W… | Movy/Frameworks; Koordination/Agenten; VM/Betri… | nein |
| `docs/68_FORENSIC_AUDIT_38B_INSTRUCTIONS_10_FRAMEWORKS_AND_CUSTOM_BUILD_PREPARATION.md` | 33.0 KB | 2026-11-17 | trk | 68: Forensischer Abschlussbericht (Skeptical Audit), 38,11 Milliarden MoveVM-… | Movy/Frameworks | nein |
| `docs/69_CONSOLIDATED_FRAMEWORK_GRAPH_AND_STORAGE_REGISTRY.md` | 12.3 KB | 2026-11-17 | trk | 69: KONSOLIDIERTE FRAMEWORK-, GRAPH- UND STORAGE-REGISTRY (PROJECT SHADOW) | Movy/Frameworks; Gedächtnis Sophia/Cognee/Neo4j… | nein |
| `docs/69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md` | 13.8 KB | 2026-11-17 | trk | 69: Movy v0.0.4 Sovereign Core Transition, 20+ Crates Adaption & Vollständige… | Movy/Frameworks; VM/Betrieb | nein |
| `docs/70_ALL_VERIFIED_DEFI_ZERO_DAYS_AND_CRASHES_PHD_COMPENDIUM.md` | 16.8 KB | 2026-11-17 | trk | 70: Forensisches Kompendium aller verifizierten Sui Move DeFi Zero-Days, Mult… | Movy/Frameworks; Funde/Evidenz; Domänenwissen | nein |
| `docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` | 115.5 KB | 2026-11-17 | trk | 70: Vollständiges Forensisches VM-Audit, 8-Framework-Spezifikation + Movy v0.… | Movy/Frameworks; Funde/Evidenz | Hub+Master |
| `docs/71_DISSERTATION_DEFENSE_MASTER_FINDINGS_CATALOG_AND_ANTI_FP_EVIDENCES.md` | 21.5 KB | 2026-11-17 | trk | 71: DISSERTATION MASTER DEFENSE KOMPENDIUM – VERIFIZIERTE DEFI ZERO-DAYS, ANT… | Domänenwissen; Funde/Evidenz; Movy/Frameworks | nein |
| `docs/72_LEAD_ARCHITECT_DEEP_RESEARCH_CRITICAL_VALIDATION_AND_FRAMEWORK_COMPLETION_PLAN.md` | 15.9 KB | 2026-11-17 | trk | 72: LEAD ARCHITECT MASTER-PLAN: FORENSISCHE CODE-RECHERCHE, KRITISCHE VALIDIE… | Movy/Frameworks | nein |
| `docs/ANLEITUNG_UND_MASTER_ROADMAP.md` | 5.4 KB | 2026-10-29 | trk | ANLEITUNG & MASTER-ROADMAP: ARTEFAKTE, PRÜFUNG DER ALTEN SCHEMAS & DEEP FORSC… | Koordination/Agenten; Gedächtnis Sophia/Cognee/… | Master |
| `docs/ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md` | 39.7 KB | 2026-11-18 | trk | Antigravity: VM-Ausführung, Integration und laufende Diagnose | Koordination/Agenten; VM/Betrieb | Hub |
| `docs/AZURE_APPROVAL_MATRIX.md` | 719 B | 2026-10-02 | trk | Azure Approval Matrix | VM/Betrieb; Funde/Evidenz | Master |
| `docs/AZURE_PLATFORM_TODO.md` | 23.1 KB | 2026-10-02 | trk | Azure-First Defensive Sui Audit Platform Backlog | VM/Betrieb; Funde/Evidenz | Master |
| `docs/CANONICAL_BQ_GRAPH_ADK_V1.md` | 16.1 KB | 2026-10-29 | trk | Canonical BigQuery + BigQuery Graph + Vertex AI Search + ADK + Move Prover V1… | Movy/Frameworks; Gedächtnis Sophia/Cognee/Neo4j | nein |
| `docs/CODEX-TASKS.md` | 3.6 KB | 2026-11-10 | trk | Codex-Aufgabenpakete — Project SHADOW | Movy/Frameworks; UCB/Steuerung; Koordination/Ag… | Master |
| `docs/COMPLETE_CONVERSATION_HISTORY.md` | 193.6 KB | 2026-10-29 | trk | COMPLETE CHAT & WORKFLOW TRANSCRIPT (PROJECT SHADOW) | Koordination/Agenten; Gedächtnis Sophia/Cognee/… | nein |
| `docs/DOMAIN_KNOWLEDGE_CATALOG.md` | 10.9 KB | 2026-11-13 | trk | Sui Move Defensive Knowledge and Framework Catalog | Domänenwissen; Movy/Frameworks; Funde/Evidenz | Master |
| `docs/FINDINGS_16_RECHECK_20261114.md` | 8.4 KB | 2026-11-17 | trk | FINDINGS_16_RECHECK — Datei "16" + Offline-Movy-Recheck (2026-11-14) | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/FOUNDRY_IQ_TARGET_STATE.md` | 939 B | 2026-10-02 | trk | Foundry IQ Target State | VM/Betrieb | Master |
| `docs/FOUNDRY_MODEL_ROUTER_AUDIT_REPORT.md` | 27.2 KB | 2026-10-30 | trk | Project SHADOW: Status- und Gap-Analyse des Rust-Controllers | Funde/Evidenz; UCB/Steuerung; VM/Betrieb | nein |
| `docs/FREE_TIER_RESEARCH.md` | 1.0 KB | 2026-10-02 | trk | Free-Tier / Low-Cost Research Notes | Domänenwissen | Master |
| `docs/GCLOUD_STUDIO_UND_ADK_PROMPTS.md` | 24.9 KB | 2026-10-29 | trk | GCLOUD_STUDIO_UND_ADK_PROMPTS.md — Produktions-Prompts & Multi-License Orches… | VM/Betrieb; Koordination/Agenten; UCB/Steuerung | Master |
| `docs/GEMINI_ENTERPRISE_CLOUD_CODE_FIX_UND_TERRAFORM.md` | 11.7 KB | 2026-10-29 | trk | GEMINI_ENTERPRISE_CLOUD_CODE_FIX_UND_TERRAFORM.md — Cloud Code Assist Lizenz-… | VM/Betrieb; Koordination/Agenten; Gedächtnis So… | Master |
| `docs/HEAVY_WORKER_24_30_OCT_RECONSTRUCTION.md` | 9.4 KB | 2026-11-17 | trk | 1. VM-Konstellation — Timeline (Beweis: `vm_configs/*.json`, Erstellungs-Time… | Movy/Frameworks; VM/Betrieb | nein |
| `docs/IMPLEMENTATION_NEXT_STEPS.md` | 1.6 KB | 2026-10-02 | trk | Implementation Next Steps | VM/Betrieb; Funde/Evidenz | nein |
| `docs/IMPLEMENTATION_STATUS.md` | 808 B | 2026-10-02 | trk | Implementation Status | VM/Betrieb | nein |
| `docs/IMPLEMENTATION_TODO.md` | 44.0 KB | 2026-10-02 | trk | Implementation Roadmap | VM/Betrieb; Funde/Evidenz; Koordination/Agenten | Master |
| `docs/INSTTRUCTIONEN.md` | 13.0 KB | 2026-10-02 | trk | Move Security Analysis – Defensive Patterns | Funde/Evidenz; Domänenwissen; Koordination/Agen… | Master |
| `docs/LOCAL_STRATEGY_20261114.md` | 15.7 KB | 2026-11-17 | trk | LOCAL STRATEGY — 14.11.2026 (Laptop DESKTOP-Q0JLIN8, `C:\Users\User\Desktop\S… | Koordination/Agenten; Movy/Frameworks; Gedächtn… | nein |
| `docs/OFFICIAL_SUI_SOURCE_REGISTRY.md` | 1.1 KB | 2026-10-02 | trk | Official Sui Source Registry | Domänenwissen | Master |
| `docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md` | 17.4 KB | 2026-10-29 | trk | OpenClaw vs. OpenAI Codex CLI: Architektur-, Synergie- & Entscheidungs-Dokume… | Koordination/Agenten | nein |
| `docs/Optimierte Move-Verifikations- & Cloud-Pipeline.md` | 1140.2 KB | 2026-11-13 | trk | **Hochoptimierte System- und Pipeline-Architektur für automatisierte Move-Sma… | Movy/Frameworks; Funde/Evidenz; Gedächtnis Soph… | Hub+Master |
| `docs/PROVENANCE_GAPS.md` | 867 B | 2026-10-02 | trk | Provenance Gaps | Domänenwissen | nein |
| `docs/README.md` | 12.5 KB | 2026-11-13 | trk | DOKUMENTATIONS-INDEX & MASTER-ARCHITEKTUR-KATALOG (DOCS) | Gedächtnis Sophia/Cognee/Neo4j; Movy/Frameworks… | Hub+Master |
| `docs/RESEARCH_AND_ARCHITECTURE.md` | 23.2 KB | 2026-10-02 | trk | Research and Architecture | Koordination/Agenten; VM/Betrieb; Funde/Evidenz | Master |
| `docs/SHADOW_MULTI_TIER_PIPELINE_AND_CROSS_FRAMEWORK_VERIFICATION_REPORT.md` | 10.0 KB | 2026-11-17 | trk | SHADOW Multi-Tier Pipeline & Cross-Framework Verification Report | Movy/Frameworks; Funde/Evidenz; Gedächtnis Soph… | nein |
| `docs/SHADOW_SYSTEM_RESTORATION_AND_FULL_DIAGNOSIS_REPORT.md` | 23.6 KB | 2026-11-17 | trk | Project SHADOW: Vollständiger Restaurierungs-, Master-Cluster & Forensik-Diag… | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/SWARM_ZERO_SHOT_BOOTSTRAP.md` | 23.0 KB | 2026-11-17 | trk | SWARM_ZERO_SHOT_BOOTSTRAP.md — Universal Zero-Relearning Onboarding Guide for… | Movy/Frameworks; Koordination/Agenten | Master |
| `docs/coordination.json` | 37.4 KB | 2026-11-20 | **MOD** | JSON keys: schema_version, date, updated_at, authority, project, source_works… | VM/Betrieb; Koordination/Agenten | Hub+Master |
| `docs/discovery-evidence-index.json` | 74.4 KB | 2026-11-17 | trk | purpose: Discoverability index; individual reports retain scope/date/limitati… | VM/Betrieb; Funde/Evidenz; Movy/Frameworks | Hub+Master |
| `docs/function-reconciliation.json` | 84.7 KB | 2026-11-17 | trk | JSON keys: schema_version, source_revision, method, historical_source, compon… | Movy/Frameworks; UCB/Steuerung; Domänenwissen | Hub+Master |
| `docs/gemini forschung alle architkturne wichtig.md` | 52.3 KB | 2026-11-17 | trk | Gerne, ich habe den Bericht vollständig aktualisiert und erweitert. Alle fehl… | Movy/Frameworks; Gedächtnis Sophia/Cognee/Neo4j… | nein |
| `docs/implementation-traceability.json` | 14.7 KB | 2026-11-19 | trk | JSON keys: schema_version, date, implementation_plan, plan_sha256, architectu… | Koordination/Agenten; Movy/Frameworks; Funde/Ev… | Hub+Master |
| `docs/progress.json` | 72.8 KB | 2026-11-20 | **MOD** | JSON keys: schema_version, restoration_2026_11_21_1932, updated_at, canonical… | VM/Betrieb; Koordination/Agenten; Funde/Evidenz | Hub+Master |

### 5.2 `docs/reports/` (108 Dateien: 107 git-getrackt, 1 git-ignoriert)

| Pfad | Größe | Datum (`git log -1` / mtime) | Status | Titel / Erste Überschrift | Themencluster | Hub/Master |
|---|---:|---|---|---|---|---|
| `docs/reports/_f6_standalone/target/.rustc_info.json` | 1.4 KB | ign:2026-11-16 | ign | JSON keys: rustc_fingerprint, outputs, successes | Sonstiges | nein |
| `docs/reports/adapters-and-controller-wiring-2026-11-17.json` | 7.0 KB | 2026-11-17 | trk | report_id: HYDROGEN-ADAPTERS-AND-CONTROLLER-WIRING-2026-11-17 | Movy/Frameworks; UCB/Steuerung | nein |
| `docs/reports/adapters-and-controller-wiring-2026-11-17.md` | 5.5 KB | 2026-11-17 | trk | Adapters & Controller Wiring Report (2026-11-17) | Movy/Frameworks; UCB/Steuerung; Funde/Evidenz | nein |
| `docs/reports/adaptive-movy-and-multitarget-scaleup-2026-11-17.json` | 11.7 KB | 2026-11-17 | trk | report_id: adaptive-movy-and-multitarget-scaleup-2026-11-17 | Movy/Frameworks; UCB/Steuerung | nein |
| `docs/reports/adaptive-movy-and-multitarget-scaleup-2026-11-17.md` | 10.0 KB | 2026-11-17 | trk | Adaptive Movy Control, Controller Target Rotation & Multi-Protocol Scale-Up R… | UCB/Steuerung; Movy/Frameworks | nein |
| `docs/reports/all-8-frameworks-multi-protocol-execution-and-treetracer-pocs-2026-11-15.json` | 27.6 KB | 2026-11-17 | trk | JSON keys: metadata, framework_1_movy_static_analysis, framework_2_movy_call_… | Movy/Frameworks | Hub+Master |
| `docs/reports/antigravity-latest-handoff.json` | 39.4 KB | 2026-11-17 | trk | JSON keys: schema_version, handoff_id, supersedes, generated_at, full_loop_ac… | Koordination/Agenten; Movy/Frameworks; VM/Betri… | nein |
| `docs/reports/antigravity-vm-execution-handoff-2026-11-17.json` | 8.6 KB | 2026-11-17 | trk | JSON keys: schema_version, created_at, accepted_at, status, lead_coordinator,… | Koordination/Agenten; Movy/Frameworks; VM/Betri… | nein |
| `docs/reports/architecture-platform-review-2026-11-16-codex.json` | 30.6 KB | 2026-11-17 | trk | JSON keys: schema_version, at, kind, revision, working_tree, sources | VM/Betrieb; Koordination/Agenten; Movy/Framewor… | nein |
| `docs/reports/argon-lead-ast-treetracer-movescanner-skry-intelligence-2026-11-15.json` | 19.6 KB | 2026-11-17 | trk | title: Architectural Synthesis & Verification Report: AST/Revela, Skry Datalo… | Movy/Frameworks; Graph/Kùzu/CPG | Hub+Master |
| `docs/reports/audit-data-map-sui-audit-and-jetson-2026-11-15.json` | 24.6 KB | 2026-11-17 | trk | JSON keys: audit_metadata, executive_summary, section_1_control_planes_forens… | UCB/Steuerung; VM/Betrieb; Funde/Evidenz | Hub+Master |
| `docs/reports/audit-docs-06-to-15-deep-gaps-2026-11-15.json` | 51.9 KB | 2026-11-17 | trk | JSON keys: metadata, root_cause_75_pattern_cap_and_combinatorics_disconnect, … | Funde/Evidenz; Domänenwissen | Hub+Master |
| `docs/reports/audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json` | 5.6 KB | 2026-11-17 | trk | JSON keys: report_metadata, fatma_backup_20261114, shadow_scp_ro | Funde/Evidenz; VM/Betrieb | Hub+Master |
| `docs/reports/audit-real-pocs-validation-pipeline-2026-11-15.json` | 18.0 KB | 2026-11-17 | trk | JSON keys: audit_metadata, section_1_forensic_origin_06_11_and_binary_audit, … | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | Hub+Master |
| `docs/reports/background-execution-2026-11-17.json` | 18.2 KB | 2026-11-17 | trk | JSON keys: schema_version, task, owner, session_id, prior_session, authorized… | Koordination/Agenten; Movy/Frameworks; UCB/Steu… | nein |
| `docs/reports/bigquery-cypherlake-spanner-reverse-etl-2026-11-17.json` | 18.4 KB | 2026-11-17 | trk | report_id: bigquery-cypherlake-spanner-reverse-etl-2026-11-17 | Gedächtnis Sophia/Cognee/Neo4j; VM/Betrieb | nein |
| `docs/reports/bigquery-cypherlake-spanner-reverse-etl-2026-11-17.md` | 13.5 KB | 2026-11-17 | trk | Project SHADOW — BigQuery CypherLake, Cloud Spanner (`ShadowUnifiedGraph`) & … | VM/Betrieb; Gedächtnis Sophia/Cognee/Neo4j; Fun… | nein |
| `docs/reports/carbon-vm-full-12cpu-94gbram-cluster-activation-2026-11-15.json` | 7.4 KB | 2026-11-17 | trk | report_id: carbon-vm-full-12cpu-94gbram-cluster-activation-2026-11-15 | VM/Betrieb; Movy/Frameworks; UCB/Steuerung | nein |
| `docs/reports/carbon-vm-movescanner-skry-treetracer-adaptive-2026-11-15.json` | 12.0 KB | 2026-11-17 | trk | report_id: carbon-vm-movescanner-skry-treetracer-adaptive-2026-11-15 | Movy/Frameworks | nein |
| `docs/reports/cloud-spanner-devops-observability-debug-2026-11-15.json` | 16.3 KB | 2026-11-17 | trk | JSON keys: timestamp, project_id, auditor, audit_version, doctrine, cloud_spa… | Funde/Evidenz; VM/Betrieb | Hub+Master |
| `docs/reports/codex-current-state-review-2026-11-17.json` | 7.7 KB | 2026-11-17 | trk | purpose: Review latest Antigravity progress and actual remote evidence before… | Koordination/Agenten; VM/Betrieb; Movy/Framewor… | nein |
| `docs/reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json` | 267.6 KB | 2026-11-17 | trk | report_title: Project SHADOW Deduplicated Unfixed Verified Findings & PoC Har… | Funde/Evidenz; Movy/Frameworks; Domänenwissen | Hub+Master |
| `docs/reports/downloads-desktop-postnov10-and-codex-diff-2026-11-15.json` | 32.2 KB | 2026-11-17 | trk | JSON keys: report_metadata, executive_summary, section_1_downloads_deep_extra… | Koordination/Agenten; Funde/Evidenz | Hub+Master |
| `docs/reports/external-frameworks-real-builds-2026-11-17.json` | 7.2 KB | 2026-11-17 | trk | report_id: external-frameworks-real-builds-2026-11-17 | Movy/Frameworks; UCB/Steuerung; Graph/Kùzu/CPG | nein |
| `docs/reports/external-frameworks-real-builds-2026-11-17.md` | 5.8 KB | 2026-11-17 | trk | External Frameworks Real Builds & Honest Verification Report (2026-11-17) | Movy/Frameworks | nein |
| `docs/reports/fatma-bigquery-copy-2026-11-14.json` | 224.8 KB | 2026-11-17 | trk | JSON keys: report_type, executed_on, source_project, destination_project, des… | Funde/Evidenz; Gedächtnis Sophia/Cognee/Neo4j | nein |
| `docs/reports/fatma-gcs-copy-2026-11-14.json` | 2.9 KB | 2026-11-17 | trk | JSON keys: schema_version, summary, bucket_mappings, receipts | VM/Betrieb; Funde/Evidenz | nein |
| `docs/reports/fatma-spanner-copy-2026-11-14.json` | 1.6 KB | 2026-11-17 | trk | JSON keys: source_project, target_project, uri, bytes, source_sha256, target_… | VM/Betrieb | nein |
| `docs/reports/fatma-vm-data-copy-2026-11-14.json` | 2.8 KB | 2026-11-17 | trk | JSON keys: schema_version, date, status, source, target, safety | VM/Betrieb | nein |
| `docs/reports/framework-monitoring-2026-11-13.json` | 53.7 KB | 2026-11-13 | trk | JSON keys: schema_version, sampled_at_unix, interval_seconds, endpoints, coun… | Domänenwissen; Movy/Frameworks; VM/Betrieb | nein |
| `docs/reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json` | 33.9 KB | 2026-11-19 | **MOD** | report_id: full-system-architecture-gap-and-recovery-map-2026-11-19 | VM/Betrieb; Movy/Frameworks | nein |
| `docs/reports/graph-continuity-audit-2026-11-13.json` | 9.9 KB | 2026-11-13 | trk | title: BigQuery graph continuity audit | Gedächtnis Sophia/Cognee/Neo4j; Funde/Evidenz | nein |
| `docs/reports/historical-controller-framework-map-2026-11-13.json` | 11.5 KB | 2026-11-13 | trk | scope: Read-only historical control-path audit of 2026-10-29/30 Git, the extr… | UCB/Steuerung; Funde/Evidenz; Movy/Frameworks | Hub |
| `docs/reports/hydrogen-bq-cyber-sources-devops-index-and-novelty-2026-11-15.json` | 31.5 KB | 2026-11-17 | trk | report_id: HYDROGEN-BQ-CYBER-SOURCES-DEVOPS-INDEX-NOVELTY-2026-11-15 | Funde/Evidenz; UCB/Steuerung | nein |
| `docs/reports/hydrogen-kuzu-neo4j-smt-corpus-seed-injection-and-math-loop-2026-11-15.json` | 15.1 KB | 2026-11-17 | trk | report_id: HYDROGEN-KUZU-NEO4J-SMT-CORPUS-SEED-INJECTION-AND-MATH-LOOP-2026-1… | Movy/Frameworks; Domänenwissen; Funde/Evidenz | nein |
| `docs/reports/jetson-recovery-inventory-2026-11-13.json` | 2.4 KB | 2026-11-13 | trk | JSON keys: read_only_remote, raw_files, files | VM/Betrieb; UCB/Steuerung | Hub |
| `docs/reports/kuzu-multihop-373k-neo4j-jetson-audit-2026-11-17.json` | 14.7 KB | 2026-11-17 | trk | report_id: kuzu-multihop-373k-neo4j-jetson-audit-2026-11-17 | VM/Betrieb; Funde/Evidenz; Graph/Kùzu/CPG | nein |
| `docs/reports/kuzu-multihop-373k-neo4j-jetson-audit-2026-11-17.md` | 8.3 KB | 2026-11-17 | trk | Kùzu Multi-Hop, 373.740-Suchraum, Neo4j PC/VM, Jetson & 5 Knowledge Stores Au… | VM/Betrieb; Graph/Kùzu/CPG; Funde/Evidenz | nein |
| `docs/reports/kuzu-rust-backend-audit-2026-11-13.json` | 5.7 KB | 2026-11-13 | trk | scope: Read-only bounded audit of Rust graph/context crates and Python Kuzu/S… | Gedächtnis Sophia/Cognee/Neo4j; Funde/Evidenz; … | nein |
| `docs/reports/live-canary-2026-11-13.json` | 1.5 KB | 2026-11-13 | trk | JSON keys: version, functions, summary, lcov | VM/Betrieb | nein |
| `docs/reports/live-canary-2026-11-13/README.md` | 1.6 KB | 2026-11-13 | trk | Reale VM-Ausführung: Movy Canary, 13. November 2026 | VM/Betrieb; Movy/Frameworks | Hub+Master |
| `docs/reports/live-canary-2026-11-13/mapped-report.json` | 1.5 KB | 2026-11-13 | trk | JSON keys: version, functions, summary, lcov | VM/Betrieb | nein |
| `docs/reports/live-canary-2026-11-13/report.json` | 1.5 KB | 2026-11-13 | trk | JSON keys: version, functions, summary, lcov | VM/Betrieb | nein |
| `docs/reports/live-diagnostics-cpu-ram-processes-graphs-2026-11-15.json` | 11.1 KB | 2026-11-17 | trk | JSON keys: audit_meta, cloud_vm_shadow_control, five_node_knowledge_and_graph… | VM/Betrieb | Hub |
| `docs/reports/live-framework-batch-2026-11-13/README.md` | 3.0 KB | 2026-11-13 | trk | Tatsächliche Framework-Ausführung auf shadow-control | Movy/Frameworks; VM/Betrieb | nein |
| `docs/reports/live-framework-batch-2026-11-13/kuzu-roundtrip-formats.json` | 1.4 KB | 2026-11-13 | trk | JSON keys: source_sqlite, source_export_sha256, kuzu_store, native_function_n… | Graph/Kùzu/CPG; Movy/Frameworks | nein |
| `docs/reports/live-framework-batch-2026-11-13/schema-counts.json` | 28.6 KB | 2026-11-13 | trk | JSON keys: database, mode, bytes, tables | Koordination/Agenten; Movy/Frameworks | nein |
| `docs/reports/live-framework-batch-2026-11-13/summary.json` | 1.6 KB | 2026-11-13 | trk | JSON keys: run_id, sampled_at_unix, campaigns, prover, limits | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/reports/live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json` | 17.3 KB | 2026-11-17 | trk | JSON keys: metadata, section_1_kuzu_db_forensics, section_2_neo4j_vm_vs_ubunt… | VM/Betrieb; Graph/Kùzu/CPG; Gedächtnis Sophia/C… | Hub+Master |
| `docs/reports/local-git-vm-completeness-2026-11-17.json` | 17.6 KB | 2026-11-17 | trk | report_id: local-git-vm-completeness-2026-11-17 | VM/Betrieb; Movy/Frameworks; UCB/Steuerung | nein |
| `docs/reports/local-git-vm-completeness-2026-11-17.md` | 5.5 KB | 2026-11-17 | trk | S1 Vollständigkeitsmatrix: Lokal vs. GitHub vs. Cloud-VM (`shadow-control`) | VM/Betrieb; Movy/Frameworks; Funde/Evidenz | nein |
| `docs/reports/master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json` | 9.5 KB | 2026-11-17 | trk | report_id: master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15 | VM/Betrieb; Koordination/Agenten; Movy/Framewor… | Hub+Master |
| `docs/reports/migration-to-proton-2026-11-13.json` | 7.6 KB | 2026-11-13 | trk | JSON keys: schema_version, updated_at, direction_confirmed_by_user, preservat… | VM/Betrieb; Gedächtnis Sophia/Cognee/Neo4j; Fun… | Master |
| `docs/reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json` | 160.5 KB | 2026-11-17 | trk | report_id: movy-capability-chain-and-framework-routing-audit-2026-11-15 | Movy/Frameworks; Funde/Evidenz | Hub |
| `docs/reports/movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json` | 12.7 KB | 2026-11-17 | trk | report_id: movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15 | Movy/Frameworks; Funde/Evidenz | Hub+Master |
| `docs/reports/openclaw-devops-github-binding-2026-11-17.json` | 4.2 KB | 2026-11-17 | trk | JSON keys: schema, date, task, status, identity, github_source | VM/Betrieb; Koordination/Agenten | nein |
| `docs/reports/openclaw-foundry-model-catalog-2026-11-17.json` | 3.3 KB | 2026-11-17 | trk | JSON keys: schema_version, at_utc, profile, backup, source_file, azure_resour… | VM/Betrieb; Koordination/Agenten; UCB/Steuerung | nein |
| `docs/reports/openclaw-four-format-independent-review-2026-11-17.json` | 7.3 KB | 2026-11-17 | trk | JSON keys: schema_version, review_date, reviewer, canonical_root, method, con… | Koordination/Agenten; Funde/Evidenz; VM/Betrieb | nein |
| `docs/reports/openclaw-vm-python-backends-2026-11-17.json` | 27.1 KB | 2026-11-17 | trk | scope: Re-run the four Paket3 backend-dependent (kuzu/z3) failures in the exi… | Koordination/Agenten; VM/Betrieb; Movy/Framewor… | nein |
| `docs/reports/ops-agent-offline-chain-and-fork-verification-2026-11-17.json` | 28.1 KB | 2026-11-17 | trk | JSON keys: $schema, task_id, owner, coordinator, peers, revision | Koordination/Agenten; VM/Betrieb; Funde/Evidenz | nein |
| `docs/reports/ops-watchdog-l0-l9-graphql-flag-fix-and-22-protocols-2026-11-15.json` | 27.1 KB | 2026-11-17 | trk | JSON keys: timestamp, phase, fixes_applied, verification_results, targets_aud… | Domänenwissen; Funde/Evidenz; VM/Betrieb | nein |
| `docs/reports/ops-watchdog-live-vm-error-and-ipc-audit-2026-11-15.json` | 11.9 KB | 2026-11-17 | trk | JSON keys: audit_metadata, executive_summary, section_1_sui_rpc_shim_and_para… | VM/Betrieb | nein |
| `docs/reports/paket-a-b2-movy-toolchain-and-8frameworks-2026-11-17.json` | 26.0 KB | 2026-11-17 | trk | report_id: PAKET-A1-A2-B2-MOVY-TOOLCHAIN-AND-8FRAMEWORKS | Movy/Frameworks; VM/Betrieb | nein |
| `docs/reports/paket-a-b2-movy-toolchain-and-8frameworks-2026-11-17.md` | 12.3 KB | 2026-11-17 | trk | Paket A1, A2 & B2 Verifikationsbericht: Movy Sovereign Core, `ethnum` Clean B… | Movy/Frameworks | nein |
| `docs/reports/paket-d-ops-reference-and-dr-acceptance-2026-11-17.json` | 38.7 KB | 2026-11-17 | trk | report_id: paket-d-ops-reference-and-dr-acceptance-2026-11-17 | VM/Betrieb; UCB/Steuerung | nein |
| `docs/reports/paket-d-ops-reference-and-dr-acceptance-2026-11-17.md` | 22.2 KB | 2026-11-17 | trk | Paket D (D1 & D3) — Live-Ops-Diagnose, Cloud Logging/Monitoring E2E Fix & Ref… | VM/Betrieb | nein |
| `docs/reports/paket-e-ci-codespaces-devops-2026-11-17.json` | 26.1 KB | 2026-11-17 | trk | report_id: paket-e-ci-codespaces-devops-2026-11-17 | Movy/Frameworks; UCB/Steuerung | nein |
| `docs/reports/paket-e-ci-codespaces-devops-2026-11-17.md` | 14.9 KB | 2026-11-17 | trk | Paket E: Unabhängige CI-, DevOps-, Codespaces- & Closed-Loop-Auditierung (202… | Funde/Evidenz; VM/Betrieb; UCB/Steuerung | nein |
| `docs/reports/paket1-hydrogen-storage-checkpoint-writer-manifest-2026-11-16.json` | 21.2 KB | 2026-11-17 | trk | JSON keys: $schema, task_id, owner, revision, status, changed_paths | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/reports/paket1-hydrogen-storage-checkpoint-writer-manifest-2026-11-16.md` | 15.3 KB | 2026-11-17 | trk | Paket 1: Hydrogen Speicher-, Checkpoint- & Single-Writer-Manifest | Movy/Frameworks; Funde/Evidenz; Koordination/Ag… | nein |
| `docs/reports/paket2-hydrogen-causal-integration-and-selection-shift-2026-11-17.json` | 18.9 KB | 2026-11-17 | trk | report_id: paket2-hydrogen-causal-integration-and-selection-shift-2026-11-17 | Movy/Frameworks; UCB/Steuerung; Funde/Evidenz | nein |
| `docs/reports/paket2-hydrogen-causal-integration-and-selection-shift-2026-11-17.md` | 12.1 KB | 2026-11-17 | trk | Paket 2 (`B1`, `C1`–`C3`, `D2`): Kausalintegration, MCP/Feedback-Fix & Kontro… | Movy/Frameworks; VM/Betrieb; Funde/Evidenz | nein |
| `docs/reports/paket2-integration-2026-11-17.json` | 8.0 KB | 2026-11-17 | trk | JSON keys: schema_version, report, lane, owner, own_session, requester_session | Movy/Frameworks; UCB/Steuerung | nein |
| `docs/reports/paket3-flash-metric-semantics-and-ci-fixture-verification-2026-11-16.json` | 11.9 KB | 2026-11-17 | trk | JSON keys: task_id, owner, previous_owner, coordinator, revision, vm_upstream… | Movy/Frameworks; Funde/Evidenz; Koordination/Ag… | nein |
| `docs/reports/paket3-flash-metric-semantics-and-ci-fixture-verification-2026-11-16.md` | 8.1 KB | 2026-11-17 | trk | Paket 3 Bericht: Unifizierte Movy-Messsemantik, VM/CI-Referenzlauf & Plattfor… | Movy/Frameworks; VM/Betrieb; Funde/Evidenz | nein |
| `docs/reports/paket3-verification-2026-11-17.json` | 15.6 KB | 2026-11-17 | trk | JSON keys: schema_version, report, lane, owner_takeover_of, generated_at_utc,… | UCB/Steuerung; Funde/Evidenz; VM/Betrieb | nein |
| `docs/reports/phase1-jetson-rescue-2026-11-15.json` | 13.3 KB | 2026-11-17 | trk | JSON keys: report_type, timestamp_utc, status, summary, jetson_orphan_process… | UCB/Steuerung; Funde/Evidenz; VM/Betrieb | Hub+Master |
| `docs/reports/phase1-vm-storage-kuzu-obs-2026-11-15.json` | 8.9 KB | 2026-11-17 | trk | JSON keys: timestamp, kuzu_cpg_engine_py_sha256, kuzu_db_path, kuzu_db_bytes,… | Graph/Kùzu/CPG; VM/Betrieb | nein |
| `docs/reports/phase2-movy-sovereign-patches-and-snapshots-2026-11-15.json` | 9.5 KB | 2026-11-17 | trk | JSON keys: timestamp, movy_roots_found, patches_status, movy_binary, snapshot… | Movy/Frameworks | nein |
| `docs/reports/phase3a-rust-tonic-grpc-dynamic-invariants-2026-11-15.json` | 5.1 KB | 2026-11-17 | trk | JSON keys: timestamp, phase, status, zero_belobog_enforced, zero_mock_enforce… | Domänenwissen; Movy/Frameworks; UCB/Steuerung | nein |
| `docs/reports/phase3b-vm-rust-build-and-test-2026-11-15.json` | 7.0 KB | 2026-11-17 | trk | JSON keys: timestamp, rust_controller_test_exit_code, rust_controller_test_ta… | VM/Betrieb | nein |
| `docs/reports/phase6-vm-8framework-closed-loop-2026-11-15.json` | 10.6 KB | 2026-11-17 | trk | JSON keys: phase, status, execution_timestamp_utc, vm_target, task_1_code_syn… | Movy/Frameworks; VM/Betrieb; UCB/Steuerung | Hub |
| `docs/reports/phase7-8-storage-ring-tvf-openclaw-2026-11-15.json` | 12.7 KB | 2026-11-17 | trk | report_title: Project SHADOW — Phase 7 & 8 Verification Report | Funde/Evidenz; Domänenwissen; Koordination/Agen… | Hub |
| `docs/reports/project-location-audit-2026-11-13.json` | 5.1 KB | 2026-11-13 | trk | purpose: read-only location and alternative-destination audit; no new remote … | Funde/Evidenz; VM/Betrieb | Master |
| `docs/reports/proton-framework-monitoring-2026-11-13.json` | 53.8 KB | 2026-11-13 | trk | JSON keys: schema_version, sampled_at_unix, interval_seconds, endpoints, coun… | Domänenwissen; Movy/Frameworks; VM/Betrieb | nein |
| `docs/reports/proton-runtime-options-2026-11-13.json` | 9.1 KB | 2026-11-13 | trk | purpose: Read-only Proton runtime restore inventory | VM/Betrieb | nein |
| `docs/reports/pyth-hermes-keys-movy-cache-and-protocol-addresses-2026-11-15.json` | 8.1 KB | 2026-11-17 | trk | JSON keys: report_metadata, pyth_hermes_live_probe, env_and_secret_configurat… | Funde/Evidenz; VM/Betrieb; Movy/Frameworks | nein |
| `docs/reports/recovery-edge-readonly-inventory.json` | 2.3 KB | 2026-11-13 | trk | JSON array (len=2) | VM/Betrieb | nein |
| `docs/reports/recovery-edge-shadow-files.json` | 1.1 KB | 2026-11-13 | trk | JSON array (len=2) | UCB/Steuerung; Gedächtnis Sophia/Cognee/Neo4j | nein |
| `docs/reports/recovery-edge-tcp-probes.json` | 533 B | 2026-11-13 | trk | JSON array (len=4) | VM/Betrieb | nein |
| `docs/reports/recovery-jetson-controller-live.json` | 3.9 KB | 2026-11-13 | trk | JSON array (len=1) | UCB/Steuerung | nein |
| `docs/reports/recovery-source-comparison-2026-11-13.json` | 2.6 KB | 2026-11-13 | trk | JSON keys: method, sources_read, files | UCB/Steuerung | Hub+Master |
| `docs/reports/soll-ist-nachweis-audit-matrix-2026-11-15.json` | 43.0 KB | 2026-11-17 | trk | JSON keys: metadata, paket_a_architecture_and_infrastructure, paket_b_mathema… | Funde/Evidenz; Koordination/Agenten; Movy/Frame… | Hub |
| `docs/reports/source-target-runtime-delta-2026-11-13.json` | 8.1 KB | 2026-11-13 | trk | purpose: Read-only final-delta comparison between the currently designated au… | VM/Betrieb | nein |
| `docs/reports/status-token-2026-11-13.json` | 5.1 KB | 2026-11-13 | trk | JSON keys: schema_version, date, report, measurement, status, causes | Funde/Evidenz; Koordination/Agenten | nein |
| `docs/reports/storage-import-audit-2026-11-13.json` | 9.6 KB | 2026-11-13 | trk | JSON keys: schema_version, checked_at, source_project, target_project, target… | Funde/Evidenz; VM/Betrieb; Movy/Frameworks | Master |
| `docs/reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json` | 41.1 KB | 2026-11-17 | trk | report_id: storage-jetson-vm-buckets-historical-forensics-2026-11-15 | VM/Betrieb | Hub |
| `docs/reports/target-framework-entrypoints-2026-11-13.json` | 6.1 KB | 2026-11-13 | trk | JSON keys: schema_version, audit_date, target, architecture_reference, instal… | Movy/Frameworks; VM/Betrieb; Funde/Evidenz | nein |
| `docs/reports/ubuntu_pc_sample_ids.json` | 42.3 KB | 2026-11-17 | trk | JSON keys: dp, combos, triplets | Domänenwissen | nein |
| `docs/reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json` | 7.9 KB | 2026-11-17 | trk | report_id: v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2… | UCB/Steuerung; Movy/Frameworks; VM/Betrieb | Hub+Master |
| `docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json` | 356.3 KB | 2026-11-17 | trk | JSON keys: version, timestamp_utc, vm, project, zone, binaries_usr_local_bin | Movy/Frameworks; VM/Betrieb; Funde/Evidenz | Hub+Master |
| `docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json` | 383.6 KB | 2026-11-17 | trk | JSON keys: version, timestamp_utc, host, sections | Funde/Evidenz; Movy/Frameworks; VM/Betrieb | Hub+Master |
| `docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json` | 11.9 KB | 2026-11-17 | trk | JSON keys: report_version, generated_at, plan_version, vm_host, vault_and_scr… | VM/Betrieb; UCB/Steuerung; Movy/Frameworks | Master |
| `docs/reports/v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-2026-11-16.json` | 7.9 KB | 2026-11-17 | trk | report_id: v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-20… | Movy/Frameworks | nein |
| `docs/reports/vm-full-storage-bq-and-crate-execution-2026-11-15.json` | 9.5 KB | 2026-11-17 | trk | JSON keys: timestamp, project_id, vm_name, zone, author, doctrine_compliance | VM/Betrieb; Graph/Kùzu/CPG | Hub+Master |
| `docs/reports/vm-memory-monitor-audit-2026-11-13.json` | 4.8 KB | 2026-11-13 | trk | JSON keys: schema_version, audit_date, live_vm, scope, sophia_sqlite, services | VM/Betrieb; Funde/Evidenz; Gedächtnis Sophia/Co… | nein |
| `docs/reports/vm-parallax-and-live-loop-2026-11-14.json` | 17.3 KB | 2026-11-17 | trk | report_id: vm-parallax-and-live-loop-2026-11-14 | Movy/Frameworks; VM/Betrieb | Hub |
| `docs/reports/vm-recovery-2026-11-13.json` | 2.4 KB | 2026-11-17 | trk | JSON keys: date, project, storage_account, vm, zone, recovery | VM/Betrieb; Movy/Frameworks | Master |

### 5.3 Weitere getrackte Unterordner (`devops/`, `history/`, `recovery-evidence/`: 15 Dateien)

| Pfad | Größe | Datum (`git log -1` / mtime) | Status | Titel / Erste Überschrift | Themencluster | Hub/Master |
|---|---:|---|---|---|---|---|
| `docs/devops/import-manifest.json` | 843 B | 2026-11-17 | trk | JSON keys: schema_version, source_commit, source_state, history_policy, files… | Sonstiges | Master |
| `docs/history/2026-11-13-before-reconciliation/00-NAVIGATION-HUB.md` | 41.1 KB | 2026-11-13 | trk | 00-NAVIGATION-HUB: Zentraler Einstiegspunkt für Project SHADOW | Koordination/Agenten; Funde/Evidenz; Movy/Frame… | Hub |
| `docs/history/2026-11-13-before-reconciliation/WORKTREE_INDEX.json` | 39.5 KB | 2026-11-13 | trk | JSON keys: $schema, project, version, timestamp, canonical_root, cloud_contex… | Movy/Frameworks; Domänenwissen; Gedächtnis Soph… | nein |
| `docs/history/2026-11-18-retired-context/system-context.json` | 16.3 KB | 2026-11-18 | trk | JSON keys: read_order, full_master_auto_load, migration_owner, coordination_o… | Koordination/Agenten; VM/Betrieb | nein |
| `docs/recovery-evidence/README.md` | 1.0 KB | 2026-11-14 | trk | Gemeinsame Wiederherstellungsquellen auf GitHub | Funde/Evidenz; VM/Betrieb; Koordination/Agenten | Hub |
| `docs/recovery-evidence/cutover-2026-11-13/bq-cutover.json` | 202.7 KB | 2026-11-14 | trk | JSON keys: source, destination, replica_datasets, tables, views, routines | Funde/Evidenz; VM/Betrieb | nein |
| `docs/recovery-evidence/cutover-2026-11-13/compute-copy-summary.json` | 362 B | 2026-11-14 | trk | JSON keys: source, target, tasks, verified_ready_immutable_source_id, errors,… | Funde/Evidenz; VM/Betrieb | nein |
| `docs/recovery-evidence/cutover-2026-11-13/gcs-metadata-archive-receipt.json` | 496 B | 2026-11-14 | trk | JSON keys: local_file, uri, generation, size, sha256, readback_sha256 | VM/Betrieb; Funde/Evidenz | nein |
| `docs/recovery-evidence/cutover-2026-11-13/gcs-soft-deleted-preserved.json` | 3.8 KB | 2026-11-14 | trk | JSON keys: summary, objects | VM/Betrieb; Gedächtnis Sophia/Cognee/Neo4j; Fun… | nein |
| `docs/recovery-evidence/cutover-2026-11-13/spanner-restore-journal.json` | 9.8 KB | 2026-11-14 | trk | JSON keys: source_project, target_project, target_instance, source_manifest_s… | Funde/Evidenz; VM/Betrieb | nein |
| `docs/recovery-evidence/jetson-originals/readable_backup/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md` | 23.0 KB | 2026-11-14 | trk | 08 — Vereinigtes Master-Graph-Modell, Framework-Logik-Transparenz, Anti-False… | Domänenwissen; Funde/Evidenz; VM/Betrieb | nein |
| `docs/recovery-evidence/jetson-originals/readable_backup/14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md` | 30.3 KB | 2026-11-14 | trk | 14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md | Movy/Frameworks; VM/Betrieb | nein |
| `docs/recovery-evidence/jetson-originals/readable_backup/21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md` | 8.7 KB | 2026-11-14 | trk | 21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md | VM/Betrieb; Funde/Evidenz; Gedächtnis Sophia/Co… | nein |
| `docs/recovery-evidence/jetson-originals/readable_backup/PROVENANCE_GAPS.md` | 867 B | 2026-11-14 | trk | Provenance Gaps | Funde/Evidenz; VM/Betrieb | nein |
| `docs/recovery-evidence/manifest.json` | 4.6 KB | 2026-11-14 | trk | purpose: Grok and shared editors can inspect preserved historical source and … | VM/Betrieb; Funde/Evidenz | nein |

### 5.4 Git-ignorierte lokale Unterordner (`gcloud_inventory_20261114/`, `heavy_worker_recon_20261114/`: 40 Dateien)

| Pfad | Größe | Datum (`git log -1` / mtime) | Status | Titel / Erste Überschrift | Themencluster | Hub/Master |
|---|---:|---|---|---|---|---|
| `docs/gcloud_inventory_20261114/GMX_ACCOUNT.md` | 5.1 KB | ign:2026-11-14 | ign | Token | Movy/Frameworks; VM/Betrieb; Funde/Evidenz | nein |
| `docs/gcloud_inventory_20261114/INVENTORY.md` | 1.6 KB | ign:2026-11-14 | ign | Aktion | VM/Betrieb; Gedächtnis Sophia/Cognee/Neo4j; Gra… | nein |
| `docs/gcloud_inventory_20261114/inventory.json` | 8.8 KB | ign:2026-11-14 | ign | JSON keys: generated, accounts, actions, compute, spanner, bigtable | Funde/Evidenz; VM/Betrieb | nein |
| `docs/heavy_worker_recon_20261114/asi_logs/subagents/60d9c177-177d-4395-9683-6b764905b00f.json` | 209 B | ign:2026-11-14 | ign | JSON keys: conversationId, subagentDescriptor, state, spawnStepIndex | Koordination/Agenten | nein |
| `docs/heavy_worker_recon_20261114/asi_logs/subagents/9fddc9f5-9afc-4b09-bdf7-111190644f61.json` | 203 B | ign:2026-11-14 | ign | JSON keys: conversationId, subagentDescriptor, state, spawnStepIndex | Gedächtnis Sophia/Cognee/Neo4j | nein |
| `docs/heavy_worker_recon_20261114/asi_logs/subagents/f94f67ea-0aa5-41e2-a828-caa6e36d7f45.json` | 213 B | ign:2026-11-14 | ign | JSON keys: conversationId, subagentDescriptor, state, spawnStepIndex | Gedächtnis Sophia/Cognee/Neo4j | nein |
| `docs/heavy_worker_recon_20261114/backups_20261030/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md` | 27.7 KB | ign:2026-11-14 | ign | 11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md | Funde/Evidenz; Movy/Frameworks; VM/Betrieb | nein |
| `docs/heavy_worker_recon_20261114/backups_20261030/advanced_domain_catalog.json` | 480.6 KB | ign:2026-11-14 | ign | JSON keys: catalog_version, schema_revision, total_patterns, authorities, sup… | Movy/Frameworks; Domänenwissen; Funde/Evidenz | nein |
| `docs/heavy_worker_recon_20261114/backups_20261030/multi_framework_verification_report.json` | 16.4 KB | ign:2026-11-14 | ign | JSON keys: timestamp, vm_host, environment, step2_sui_prover, step3_revela, s… | Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/backups_20261030/synthesized_cross_protocol_defect_missions.json` | 34.9 KB | ign:2026-11-14 | ign | JSON keys: schema_version, timestamp_utc, system_context, domain_catalog_audi… | Domänenwissen; Funde/Evidenz; Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/brain/33_EXHAUSTIVE_286_AUTONOMOUS_FINDINGS_CATALOG.md` | 258.9 KB | ign:2026-11-14 | ign | 33_EXHAUSTIVE_286_AUTONOMOUS_FINDINGS_CATALOG.md | Domänenwissen; Movy/Frameworks; Funde/Evidenz | nein |
| `docs/heavy_worker_recon_20261114/brain/34_ADVERSARIAL_FALSIFICATION_AND_ANTI_FP_VERDICT_MATRIX.md` | 20.3 KB | ign:2026-11-14 | ign | 34. Adversarial Skeptic & Falsification Report: Definitive Anti-FP Verdict Ma… | Funde/Evidenz; Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/brain/ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md` | 37.8 KB | ign:2026-11-14 | ign | 20. Kanonischer Katalog aller 32 verifizierten Befunde & Zero-Days | Domänenwissen; Movy/Frameworks; Funde/Evidenz | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_473_VERIFIED_PRODUCTION_FINDINGS_CATALOG.md` | 330.8 KB | ign:2026-11-14 | ign | MASTER-KATALOG: 473 VERIFIZIERTE HIGH- & CRITICAL-PRODUKTIONSBEFUNDE | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_7_FRAMEWORKS_DEEP_RESEARCH_AND_REAL_VERIFICATION_REPORT.md` | 12.9 KB | ign:2026-11-14 | ign | Master-Synthese: 7-Framework Deep Research, End-to-End Pipeline & Reale Clust… | Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_7_FRAMEWORKS_EMPIRICAL_AUDIT_AND_VM3_PARALLEL_REVEAL_REPORT.md` | 8.4 KB | ign:2026-11-14 | ign | Project SHADOW: Comprehensive Hardware, Telemetry & Multi-Framework Audit Rep… | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_7_FRAMEWORKS_RAM_FORK_STATE_AND_ALL_112_FINDINGS_REPORT.md` | 11.7 KB | ign:2026-11-14 | ign | MASTER-BERICHT: 7-FRAMEWORK SPEICHER-ARCHITEKTUR, SUI-FORK STATE-CLOSURE & 11… | Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_ANTI_MOCK_AND_MULTI_FRAMEWORK_DEEP_RESEARCH_SPECIFICATION.md` | 25.6 KB | ign:2026-11-14 | ign | MASTER DEEP RESEARCH & ARCHITECTURAL SPECIFICATION: ZERO-MOCK ANTI-SYNTHETIC … | Movy/Frameworks; Gedächtnis Sophia/Cognee/Neo4j… | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_ARCHITECTURE_MIGRATION_AND_ERROR_CORRECTION_PLAN.md` | 5.4 KB | ign:2026-11-14 | ign | MASTER_ARCHITECTURE_MIGRATION_AND_ERROR_CORRECTION_PLAN | Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_ASI_SWARM_AND_RUST_CONTROLLER_ARCHITECTURE.md` | 4.8 KB | ign:2026-11-14 | ign | MASTER_ASI_SWARM_AND_RUST_CONTROLLER_ARCHITECTURE | Koordination/Agenten; Movy/Frameworks; UCB/Steu… | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_COMPREHENSIVE_ALL_REAL_ZERO_DAYS_AND_PROVER_CATALOG.md` | 14.1 KB | ign:2026-11-14 | ign | 32. Master Comprehensive All Real Zero-Days & Formal Prover Catalog | Movy/Frameworks; Funde/Evidenz | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_DOMAIN_KNOWLEDGE_INGESTION_AND_CALIBRATION_REPORT.md` | 12.2 KB | ign:2026-11-14 | ign | Master-Systembericht: Ingestion der 7 Domänen-Wissensquellen & Ground-Truth K… | Funde/Evidenz; Domänenwissen; UCB/Steuerung | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_EMPIRICAL_FINDINGS_THROUGHPUT_AND_MATH_MODELS_REPORT.md` | 16.1 KB | ign:2026-11-14 | ign | MASTER EMPIRICAL AUDIT: CLUSTER DURCHSATZ, NEUE REALE FUNDE & VERIFIKATION AL… | Movy/Frameworks; Funde/Evidenz; Domänenwissen | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_MULTI_NODE_EMPIRICAL_AUDIT_AND_FORK_REPLAY_REPORT.md` | 12.8 KB | ign:2026-11-14 | ign | Project SHADOW: Master Multi-Node Empirical Audit & Native Fork Replay Report | Movy/Frameworks; Funde/Evidenz; VM/Betrieb | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_MULTI_TIER_EXECUTION_AND_VERIFICATION_REPORT.md` | 13.5 KB | ign:2026-11-14 | ign | MASTER MULTI-TIER EXECUTION & ZERO-DAY VERIFICATION REPORT | Funde/Evidenz; Domänenwissen; Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_MULTI_TIER_FUZZING_AND_GRAPH_RESTORATION_REPORT.md` | 5.5 KB | ign:2026-11-14 | ign | Project SHADOW: Multi-Tier Execution, Fuzzing & Memory Calibration Report | Movy/Frameworks; VM/Betrieb; Funde/Evidenz | nein |
| `docs/heavy_worker_recon_20261114/brain/MASTER_MULTI_TIER_ZERO_DAYS_AND_BOUNTY_VALUATION_LEDGER.md` | 9.4 KB | ign:2026-11-14 | ign | Master Multi-Tier Zero-Days & Bounty Valuation Ledger | Domänenwissen; Funde/Evidenz | nein |
| `docs/heavy_worker_recon_20261114/brain/SHADOW_MULTI_TIER_PIPELINE_AND_CROSS_FRAMEWORK_VERIFICATION_REPORT.md` | 10.0 KB | ign:2026-11-14 | ign | SHADOW Multi-Tier Pipeline & Cross-Framework Verification Report | Movy/Frameworks; Funde/Evidenz; Gedächtnis Soph… | nein |
| `docs/heavy_worker_recon_20261114/brain/SHADOW_SYSTEM_RESTORATION_AND_FULL_DIAGNOSIS_REPORT.md` | 8.6 KB | ign:2026-11-14 | ign | Project SHADOW: Vollständiger Restaurierungs- & Cluster-Diagnosebericht (v5.0) | Movy/Frameworks; VM/Betrieb | nein |
| `docs/heavy_worker_recon_20261114/brain/unified_graph_storage_and_antifp_architecture.md` | 9.4 KB | ign:2026-11-14 | ign | Master-Synthese & Live-Audit: Vereinigtes Graph-Modell, Anti-False-Positive F… | Funde/Evidenz; Movy/Frameworks; Koordination/Ag… | nein |
| `docs/heavy_worker_recon_20261114/kb/BACKUP_MANIFEST.json` | 15.2 KB | ign:2026-11-14 | ign | JSON keys: timestamp_utc, backup_root, local_files, remote_vm_files | Koordination/Agenten; UCB/Steuerung | nein |
| `docs/heavy_worker_recon_20261114/kb/SHADOW_MEMORY_ANCHOR.md` | 2.5 KB | ign:2026-11-14 | ign | SHADOW_MEMORY_ANCHOR (SHADOW_MEMORY_ANCHOR.json) | Koordination/Agenten | nein |
| `docs/heavy_worker_recon_20261114/kb/read.json` | 1.2 KB | ign:2026-11-14 | ign | JSON keys: 1069b62c-1f46-41cc-8649-1c1450c50df4, 16702fdb-c228-4ea6-8c9d-c623… | Sonstiges | nein |
| `docs/heavy_worker_recon_20261114/v2_knowledge/foundry_belobog_movy_provers_and_vm_cache_synthesis.md` | 25.3 KB | ign:2026-11-14 | ign | 1. Belobog vs. Movy: komplementäre Rollen im 7-Framework-Mesh | Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/v2_knowledge/openclaw_foundry_skeptical_audit_synthesis.md` | 23.1 KB | ign:2026-11-14 | ign | Project SHADOW — Skeptical Verification und Optimierungssynthese | Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/v2_knowledge/openclaw_gateway_belobog_movy_provers_and_vm_cache_synthesis.md` | 3.6 KB | ign:2026-11-14 | ign | OpenClaw Gateway (`ws://127.0.0.1:18789` / `gpt-5.6-sol-2026-07-09`) Co-Archi… | Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/v2_knowledge/openclaw_shadow_lead_math_dedup_and_gate_synthesis.md` | 5.2 KB | ign:2026-11-14 | ign | OpenClaw Persistent Session (`shadow-lead` / `gpt-5.6-sol-2026-07-09`) Co-Arc… | Movy/Frameworks | nein |
| `docs/heavy_worker_recon_20261114/vm_configs/belobog_worker1_config.json` | 4.7 KB | ign:2026-11-15 | ign | name: instance-20261031-113732 | Koordination/Agenten | nein |
| `docs/heavy_worker_recon_20261114/vm_configs/heavy_worker_config.json` | 14.4 KB | ign:2026-11-15 | ign | name: shadow-heavy-worker-spot | VM/Betrieb | nein |
| `docs/heavy_worker_recon_20261114/vm_configs/prover_worker_config.json` | 13.2 KB | ign:2026-11-15 | ign | name: shadow-prover-worker-spot | Movy/Frameworks | nein |
