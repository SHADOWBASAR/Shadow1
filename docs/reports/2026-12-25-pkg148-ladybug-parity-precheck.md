# Ladybug-Paritätsvorprüfung — 2026-12-25

## Ergebnis

Die Migrationsmechanik ist nachgewiesen, **die produktive Parität mit >100.000 historischen Knoten ist weiterhin nicht bewiesen**. Auf der Primary fehlen die dafür nötige Kùzu-Quelle, CPG-Projektion und ein Migrations-Receipt.

## Bestandene Nachweise

- **Vollsuite:** 40/40 Tests (`test_ladybug_ast_cfg_cpg_ingest.py`, `test_ladybug_store_schema_isolation.py`, `test_pkg136_ladybug_and_event_reset_ucb.py`), Exit 0.
- **Isolierte Generalprobe auf der Primary:** Scratch-Store `/srv/shadow/staging/pkg148_ladybug_generalprobe_20261225_b`, keine produktive DB geöffnet oder verändert. Zwei Läufe mit `MIGRATED_L2_W1_W10_OK`; 55.105 Zielknoten; zweiter Lauf `l2_keys_new=0`, `l2_keys_existing=55105`, 61 Duplikate innerhalb der Quelle. `receipt_id=5c1e33a90b8ec139154742472b29cc442e261e005c6863a17a57466eedf38201`, `receipt_seq=2`, `READER_RECEIPT_VERIFIED` mit allen vier Checks. Export: 55.105 Zeilen.
- **Lokale historische Kùzu-Klonprobe:** `MIGRATED_PARITY_OK`, Knoten-/Kantenparität und unveränderter Quellhash `d8a494979e15cb379a0a73f0b07637c19ae958419af91b1c0e4ff74a269e9bd9`. Die Quelle enthält nur **3.634 Knoten/286 Kanten**, also keine >100k-Quelle.
- **Aktuelle L2-Exporte:** Kùzu- und Ladybug-Arrow sind byteidentisch, 54.964 Zeilen per `pyarrow.ipc.open_stream`. Das ist keine historische >100k-Produktionsparität.

## Blocker und nächster Schritt

Auf der Primary fehlen Kùzu-DB, `kuzu_cpg_projection.arrow` und `lbug_l2_migration_receipt.json`. Auch die geprüfte lokale Archivquelle unterschreitet 100k. VM2 bleibt mit `VMStoppedToWarnSubscription` und `ReadOnlyDisabledSubscription` blockiert; kein Bypass.

Erst nach Bezug einer autorisierten historischen >100k-Snapshotquelle (Offline-Archiv oder reaktivierte VM2) darf die isolierte Migration wiederholt und danach ein separater Single-Writer-Produktionslauf mit read-only Receipt und Export-Readback erfolgen. **E2=0, E3=0, full_loop_accepted=false.**
