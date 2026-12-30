# PKG-161 Stufe E — T1..T12- und Endabnahme-Matrix

**Quelle:** Unabhaengiger read-only Evidence-Review, Masterplan 2026-12-28 22:18 CET, Worktree de3307f6 + PKG159/160 Dirty-Diffs. Keine VM-/Datei-/Cloud-Mutation. E2=0, E3=0, full_loop_accepted=false.

## Aktuelles Urteil: NO-GO
- Timer-Rotation ist weiterhin real verdrahtet (SHADOW_WORKER_ROTATION_SECS=14400 und --time-limit), widerspricht Warm-RAM.
- model_specs_quarantine-Filter ist Code-E1, noch kein Live-Nachweis.
- Persistente Reward-Zustaende fehlen; visit_counts sind keine Rewards.
- Prometheus-Exporter enthaelt Altpfade und starre Ziellisten.
- Native VM2-Builds, produktive 10/10-Subcommands, 30-45+GiB Warm-RAM, LAW-Zeile und 5 Monitoring-Sichten sind offen.

## T1..T12 PASS-Kriterien
1. **T1 CI/Guard:** GitHub/Azure DevOps/Sonar gruen, 28/28 Crates + monitor, Guard ok:true. Aktuell 53/53 SSOT, Branch-CI offen.
2. **T2 Movy/Dual-VM:** movy 0.0.4, 10/10 VM1-Subcommands ohne exit2, object-mapping nur test, VM2=0 Movy, RSS>=30GiB, keine Timer-Kills. Native/produktive Ausfuehrung offen.
3. **T3 Ladybug/Arrow:** >10000 Zeilen, hints>0, CFG/DATA/TAINT/Upgrade/W11 read-only und generationsgleich. Produktive Tiefe offen.
4. **T4 Domänenwissen:** 5/5 Stores, beide Kausalkantentypen >0, Quell-Digests passen. Aktuell 2/5.
5. **T5 Maps/Cube:** quality_atlas_4maps.json + evidence_cube.json status ok, 0 fallback, Maps/Elites nicht leer.
6. **T6 statische Engines:** skry_edges>0, ms_f>0, echte V1V2 Diffs, 600s 0 ToolError/Timeout. MoveScanner/produktive Fehlerfreiheit offen.
7. **T7 Prover/Triple-SMT:** grounded_only, triple_smt_enabled, bitwuzla_races>0, nur target_bound, 0 Prover-Spawns in model_specs_quarantine. Live-Lauf offen.
8. **T8 Mathematik/Jetson:** 5/5 Guards, identischer snapshot_sha256+Checkpoint, 0 GENERATION_MISMATCH_SKIPPED. Live-Blend offen.
9. **T9 C2UCB/Thompson:** 0 Arm-Kollisionen, pulls/rewards>0 persistent ueber Controller-Neustart, Event-Wirkung ohne Movy-Timer-Rotation. Reward-State offen.
10. **T10 PARALLAX:** warm :9002, distinct_from_unpatched=true, 0 GUARDRAIL_BLOCKED, WAL-Wakeup ohne 3-Minuten-Timer. Patched Control offen.
11. **T11 Multi-DB:** Neo4j/DuckPGQ/Helix/Sophia/Cognee/PUMA monoton/generationswachsend, 0 Fehler/Reset. Produktive Konsistenz offen.
12. **T12 Monitoring/OTLP:** 0 NaN, 5/5 Sichten, echter deployed GitCommit, LAW-Zeile mit HeartbeatAge/DataAge/ApplyLag. HTTP204 allein ist kein PASS.

## Vier Zeugen fuer denselben Kandidaten/Digest/Checkpoint
1. Gate A + TreeTracer: echte .mv Bytecode-Bindung, nichtleere .tree.json mit konkreter Guard-Verletzung und Controller/SMT-Inversion.
2. Triple-SMT/Prover: geerdeter SAT-Witness/nicht-vakuoes Gegenbeispiel, Z3+cvc5+Bitwuzla real, nur target_bound, .bcs durch 8/8 Admission-Stufen und von VM1 konsumiert; Gate B posterior>=0.9346.
3. Move #[test]: property_spec Artefakt 3, VM1 movy sui test --trace --object-mapping --machine-output report.json; Property tatsaechlich evaluiert, nicht nur kompiliert.
4. PARALLAX Gate C: :9002 Netto-Profit>100 USD, :9006<=0 USD, distinct_patched_state=true, keine Transportfehler; :9005 fuer Cross-Protocol-PTB.

## HackenProof und 600-s-Soak
- HackenProof Testnet-PoC mit Testnet-Digest/Checkpoint, Sender-Netto-Delta, Patch-Kontrolle und Provenienz; 0 Mainnet-TX. Aktuell offen.
- 600s auf exakt derselben Revision: Start-/End-PIDs der Movy-Flotte identisch, kein Timer-/Restart-Kill, RSS>=30GiB, VM1 alle Movy-Rollen, VM2 durchgehend 0 Movy, 0 Quarantäne-Prover-Spawns, 0 unkontrollierte Timeouts/exit2/NaN/Generation-Mismatch.
- Observations, verifizierte Rewards und Movy-Control-Consumption muessen zunehmen; Rewards bleiben nach Controller-Neustart erhalten. Alle 5 Monitoring-Sichten trennen missing/offline von gemessener Null.
- Abschliessend LAW-KQL-Zeilen mit deployed Commit und plausiblen Alters-/Lag-Werten. HTTP204 ohne LAW-Zeile = FAIL.

**GO nur bei 12/12 PASS + 4/4 Zeugen + HackenProof-Testnet-PoC + 600-s-Soak + revisionsgleiche Writer->Reader->Effect-Belege.**
