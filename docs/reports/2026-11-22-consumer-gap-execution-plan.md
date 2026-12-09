# Ausführungsplan: PKG-21 — Consumer-Fail-Closed-Fixes (aus der PKG-20-Blindprüfung)

## 0. Zweck und Quellen

Dieser Plan behebt **genau die vier lokal belegten Gegenbeispiele** aus dem PKG-20-Blindreview (`docs/reports/pkg20-blind-verification-20261122.md`, Läufe `52fb940c` / `81bfa90a`). Grundlage sind Master §49.12 (`#ms-20261121-evidence-rules`), Master §49.16/§49.17 (`E1`/`E2`/`E3`, `F-33..F-40`) und der Wiederherstellungsvertrag `implementation_plan.md#restoration-evidence-contract`. Kein neuer Parallelplan.

**Ausgangsrevision:** `846546c` (lokal), PKG-20D auf `shadow-control` noch offen (`@pkg-vm` alleiniger Build-Owner, Board `#269`/`#270`).

## 1. Evidenzregel für diesen Plan (bindend)

- `E1` = Kandidat/Hint, `E2` = bestätigt durch 2 unabhängige Zeugen (Bayes `>=0.9346`, Patched-Control), `E3` = Mainnet-PARALLAX `>$100` + Patched `<=0`.
- **E3 bleibt `0`, `full_loop_accepted=false`, bis ein unabhängiger Zeuge und ein Patched-Control vorliegen.** Diese Werte werden **nicht** durch Konfiguration „aktiviert“; sie entstehen aus dem Nachweis. Ein Heraufsetzen ohne Beleg wäre eine Fälschung der Abnahme und ist ausgeschlossen.
- Ein „Loop=true“-Status ist nur zulässig, wenn die Kette Quelle -> Recall -> Auswahl -> Framework-Aufruf -> Ergebnis -> Writer -> Readback -> Reload -> Folgeentscheidung **für denselben bekannten Referenzfall** belegt ist.

## 2. Vier Fix-Pakete (je 1 Writer, 1 Test, 1 Rückweg)

### PKG-21A — Kùzu „leer“ vs. „nicht verfügbar“

- **Capability:** `lookup_index_strict_fail_closed` muss einen fehlenden/unvollständigen Index als `IndexUnavailableFailClosed` melden, nie als `FreshIndex` mit leerer Liste.
- **Dateien:** `rust_controller/src/kuzu_cache.rs`, `rust_controller/src/main.rs` (`:1707–1713`, Übernahme nur von `.hints` verliert die Unterscheidung).
- **Gegenbeispiel (rot):** Projektion nach erfolgreichem Lookup entfernt -> heute `FreshIndex`, `hints=[]`.
- **Fix:** Outcome-Typ unverkürzt bis zum Konsumenten propagieren; Konsument darf bei `IndexUnavailableFailClosed` keine leere Erfolgshypothese bilden.
- **Test:** Neuer Negativfixture `index_omitted_after_lookup` erwartet `IndexUnavailableFailClosed`; Positivfixture voller Index bleibt `FreshIndex`.

### PKG-21B — Index/Summary-Kohärenz

- **Capability:** Der Indexleser prüft auch den `corpus_sha256` der **Summary**, nicht nur Statusdatei und Indexbytes.
- **Dateien:** `rust_controller/src/kuzu_cache.rs` (`:237–244,266–271,286–311,347–361`).
- **Gegenbeispiel (rot):** Nur die Summary gegen anderen Digest getauscht -> alter Hint weiter als `CachedL2` genutzt.
- **Fix:** Digest-Gleichheit Index <-> Summary erzwingen; bei Abweichung Index verwerfen und `IndexUnavailableFailClosed` melden.
- **Test:** `summary_digest_mismatch` erwartet Ablehnung; `summary_digest_match` bleibt positiv.

### PKG-21C — Hydration-Receipt-Digest binden

- **Capability:** `GrpcHydrationReceipt` ist nur gültig, wenn `hydration_digest_sha256` aus **genau** `checkpoint`, `rpc_url` und sortierten `(object_id, version, object_digest)`-Einträgen neu berechnet wurde.
- **Dateien:** `external_frameworks/movy/crates/movy/src/sui/prepare.rs` (`:248–263`), `rust_controller/src/storage_router.rs` (`:4446–4473`).
- **Gegenbeispiel (rot):** Checkpoint umetikettiert, Digest unverändert -> `matched=true`, `digest_valid=true`.
- **Fix:** Digest vor Gültigkeitsentscheidung aus den tatsächlichen Receipt-Feldern neu berechnen und vergleichen.
- **Test:** `receipt_relabel` erwartet `digest_valid=false`; unverändertes Receipt bleibt gültig.

### PKG-21D — Pyth „kein Preis“ != „nutzbar“

- **Capability:** `is_price_usable()` darf ohne tatsächlichen VAA/Feed/Preis nicht `true` liefern, auch nicht über einen Checkpoint-Fallback.
- **Dateien:** `rust_controller/src/storage_router.rs` (`:4239–4246,4286–4318,4357–4366`), Konsument `rust_controller/src/main.rs` (`:1454,1466–1470,1512`).
- **Gegenbeispiel (rot):** Nur Status `HERMES_VERIFIED_VAA` + `vaa_verified=true`, kein VAA/Preis -> `is_price_usable()=true`.
- **Fix:** Verfügbarkeit an tatsächlich vorhandene Signatur/Feed-IDs/Preis binden; fehlende Telemetrie explizit als `unavailable` führen.
- **Test:** `pyth_no_data` und `pyth_401` erwartet `is_price_usable()=false`; vollständiger VAA bleibt positiv.

## 3. Ablauf (Definition-of-Done je Paket)

1. Bestehende Claims und Dirty-Pfade prüfen; ein Writer pro Datei.
2. Roten Negativfixture zuerst schreiben; er muss auf `846546c` scheitern.
3. Minimalen Fix, danach Positiv- **und** Negativfixture grün.
4. Lokale Offline-Suite (Rust `--offline`, Python Repo-venv) ausführen, Log mit Exitcode ablegen.
5. Unabhängige Prüfung durch `shadow-evidence-reviewer` (fremde Fixtures, nicht die des Autors).
6. Erst danach selektiver Commit; VM-Sync ausschließlich durch `@pkg-vm` nach PKG-20D.

## 4. Abnahmekriterien

- Alle vier Negativfixtures sind vor dem Fix rot und danach grün; kein Gate wird abgeschwächt.
- `28/28` lokale Crates + `pub mod monitor;` unverändert; keine neuen Crates, keine DB-/Graph-Resets, keine Mainnet-TX.
- `full_loop_accepted=false` und `E3=0` bleiben, bis ein unabhängiger Zeuge + Patched-Control dieselbe Referenzkette belegen.
- Ergebnis mit Revision, Kommando, Exitcode und Restlücke in `docs/00-AGENT-COMMUNICATION.md` und `docs/progress.json`.

## 5. Prompt-Vorlage für die Unteragenten

```text
Rolle: <shadow-framework-engineer | shadow-knowledge-engineer>.
Paket: <PKG-21A/B/C/D>, genau die genannten Dateien, ein Writer pro Datei.
Pflichtlektüre: docs/reports/2026-11-22-consumer-gap-execution-plan.md, Master §49.12, implementation_plan.md#restoration-evidence-contract.
Vorgehen: (1) roten Negativfixture schreiben, der auf 846546c scheitert; (2) minimalen Fix; (3) Positiv+Negativ grün; (4) Offline-Suite + Log/Exitcode; (5) unabhängige Prüfung anfordern.
Verboten: neue Crates, Gate-Abschwächung, DB-/Graph-Resets, Mainnet-TX, VM-Schreibzugriff, Commit.
Ausgabe: Datei:Zeile, Kommando, Exitcode, Restlücke, Rückweg.
```
