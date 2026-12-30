# PKG-162 R1–R3: Sink / Retry / Outbox Closure (2026-12-29)

Task: PKG162-R123-SINK-RETRY-OUTBOX-CLOSURE. Exklusiver Claim:
`edge_memory/sync_unified_multi_graph.py` (neu: `b1cfd3f2de7433dcbbecf5a13276f0d2851601ece4f6238bff7ea6eba730a5ae`),
neu `tests/test_pkg162_r123_sink_retry_outbox.py`
(`ba7ea5b4b2b714bc5de827ec07b96746ab47d59c811db84ce46b948fe62713ea`) und dieser Report.
Kein Cargo, kein Service, keine Prod-DB, kein Commit/Deploy. E2=0, E3=0.

## R1 — Sink-Promotion nur mit vollgebundener autoritativer Gate-Row
`_authoritative_evidence_tier_readback` bindet den Readback jetzt an JEDE
Finding-Identität, die der Feed trägt (job_id/run_id, package_digest,
checkpoint — jeweils gegen die REALen Queue-Spalten via PRAGMA table_info,
kein Schema-CHECK-Präsumpt) und verifiziert die tatsächliche
Witness/Patched-Control-Evidenz Feld für Feld (dual-family
witness_families_mask, non_vacuous_verified, patched_control_executed +
'ZERO_LOSS_PASS', bayes >= 0.9346, secondary_tool; E3 zusätzlich
verifier_signoff und net_delta_usd > 100). Coordinator-Gegenprobe geschlossen:
eine alte, unverwandte VERIFIED_E2-Row für dasselbe Target-Triple autorisiert
NICHTS mehr (»no gate row bound to this finding identity«); ohne belegten
Reader bleibt der Record ehrlich E1, der Raw-Claim separiert erhalten.
Negativtests: unrelated-old-job, weak-evidence (single-family/no patched
control), E3-claim bei nur-E2-Row; Positivtests nur mit vollständig gebundener
Vertrags-Fixture (inkl. E3 mit Signoff + >100 USD).

## R2 — Gapless-Prefix-Cursor
Der Drain-Cursor avanciert nur über eine LÜCKENLOSE erledigte Präfix. Bei
row1=GRAPH_COMMIT_FAILED, row2=PROCESSED bleibt der Cursor VOR row1 stehen;
row2 wird als `SKIPPED_BEHIND_RETRYABLE_GAP` gemeldet (nicht still verworfen)
und nach Heilung von row1 in FIFO-Ordnung nachgezogen. Negativtest pinnt
exakt den Coordinator-Gegenfall (row1 fail → cursor 0; Heilung → 4/4
PROCESSED, Cursor avanciert).

## R3 — Outbox: Pagination, Version/ACK, Caps, Durability
- **Recovery-Pagination:** neue `_pkg161_durable_outbox_scan` (striktes
  Offset-Keyset, garantiierter Fortschritt, volle Envelopes); der Replay liest
  damit den GESAMTEN Log inkl. Record 4097+ und enthält einen
  Progress-Guard (gleiche Seite zweimal ⇒ RuntimeError). Die frühere
  Schleife über die At-least-once-Bedingung lieferte dieselben 512 Zeilen
  immer wieder (Coordinator-Probe, 513 Rows) — geschlossen. Regressionstest
  erkennt Wiederholung SOFORT (bounded 16 Calls + strikter Fortschritt pro
  Seite), kein OOM/Hang.
- **Live-Redelivery vs. Recovery getrennt:** `_pkg161_durable_outbox_read`
  (offset > cursor OR un-acked-newer-version) ist ein EINMALIGER, begrenzter
  Konsum-Rundenauf; Fortschritt kommt ausschließlich aus ACKs, nie aus
  Cursor-Looping (dokumentiert).
- **Version/ACK:** `acked_version`-Spalte; Coalesce bumppt version und
  resettet ack+acked_version. Ein ACK gebunden an die gelesene Version
  bestätigt nur diese; ein alter ACK (v1) auf eine verschobene Row (v2) wird
  abgelehnt (`STALE_VERSION_ACK_REJECTED`/`VERSION_MISMATCH_ACK_REJECTED`);
  ein UN-versionsloser ACK auf eine coalesce-verschobene Row wird ebenfalls
  verweigert (nur version-1-Rows dürfen un-versioniert geackt werden). Der
  Produktions-Caller (Finalize) übergibt die Intent-Version aus der Phase.
  Reader mit (offset, un-acked-version)-Semantik sieht Coalesce-v2 am ALTEN
  Offset; geackte v1-Rows werden nicht redundant erneut geliefert.
- **Caps inkl. Coalesce:** Byte/Row-Caps gelten VOR Annahme für ALLE Klassen
  — Never-Drop über Cap ist jetzt `BACKPRESSURE` (retryfähig, jittered
  retry_after_ms), kein unbegrenztes Append und kein DLQ-Tarnen;
  Coalesce-Updates prüfen die Byte-Cap ebenso (übergroßer Control-Payload ⇒
  BACKPRESSURE, stale Event bleibt retrybar). Nichts wird gelöscht.
- **Durability:** Outbox-Append/ACK-Verbindungen setzen
  `PRAGMA synchronous=FULL` — ein committeter SSD-Intent ist
  Power-Loss-dauerhaft BEVOR Effect/ACK; ehrliche RPO: Uncommittetes darf
  verloren gehen und wird retried (at-least-once). /dev/shm bleibt
  rebuildbarer Cache (NORMAL).

## Echte Exitcodes
- R123-Suite isoliert: **15 passed, PYTEST_RC=0** (110 s).
- Vollregression 15 Suiten (persistentes Log `_pkg162_r123_full.log`, echter
  Subprocess-RC): **120 passed, 3 skipped, 3 failed, PYTEST_RC=1** — die 3
  Fehler liegen in `test_swarm_and_architecture_memory_sync.py`
  (capsule/wiki/cosmos-Tests erwarten `dev.azure.com/basarersin3/shadow`,
  während die geteilte Capsule-Datei aktuell die LEGACY-URL
  `dev.azure.com/basarers/shadow` trägt). Ursache: Fremd-Delta eines
  parallelen Writers in der geteilten Capsule/Konfiguration NACH dem
  dawn-bison-Lauf (dort liefen dieselben Tests grün) — außerhalb meines
  Claims, nicht durch meine Änderungen verursacht, von mir nicht berührt.
- Vorlauf (同一 Claim-Kern): Outbox-/Observation-/Triage-/Contract-/
  Lanes-/Ranker-/pkg157-/pkg132-/pkg85-/pkg148b-Suiten grün.

## Offen / ehrlich
- Geteilte Capsule trägt Legacy-DevOps-URL (Owner-Track muss
  `AZURE_DEVOPS_URL`-Feld auf basarersin3 korrigieren) — von mir gemeldet,
  nicht gefixt (Claim-Grenze).
- Ranker produktiv OFF; kein Commit/Push; E2=0, E3=0,
  full_loop_accepted=false; F-27/F-28 eingehalten.
