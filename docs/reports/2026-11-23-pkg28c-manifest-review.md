# PKG-28C: Verifikationswissen-Manifest und Reader – Prüfgrenze

2026-11-23 · Commits `4efe773` (12 Record-Größen/Hashes), `94fe326` (read-only Loader/Test)

- Tatsächlicher Korpus: zwölf JSON-Records, alle `review.status=pending` und `approved_for_cloud=false`. Keine Record-/Review-Änderung. `STORE_MANIFEST.json` bindet jeden Dateinamen, Byteumfang und SHA-256.
- Lokal: `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_verified_knowledge_store_reader_20261123.py tests\test_verifikationswissen_manifest_20261123.py` → **6 passed, Exit 0**. Unabhängiger Evidence Reviewer wiederholte dieselben beiden Dateien → **6 passed, Exit 0**; Tamper-/falsche-Hash-/falsche-Count-Proben auf privaten Kopien fail-closed.
- Tatsächliche Wirkung des Readers: `records_admitted=[]`, 12 zurückgehalten, `reward=0.0`. Keine Graph-/SQLite-/Cloud-Schreibaktion.
- Reviewer-Gegenbeispiel: Wer **Record und Manifest gemeinsam ändert**, `review` und Quellenberechtigung im JSON als `approved/verified` markiert und die Datei neu hasht, erhält einen E1-Prior. Der lokale SHA ist **keine authentifizierte menschliche Freigabe** und kein Vertrauensanker für Cloud/Produktionsentscheidungen. Das Beispiel wurde ausschließlich in Scratch erzeugt. Der Reader ist nicht an `shadow_movy_l0_l9_engine.py` angebunden; dieser liest gegenwärtig Manifeste und JSON-Dateien ohne Hash-Admisson.
- **Abnahmegrenze:** Byte-Integrität und Withhold für den unveränderten lokalen Pending-Korpus belegt; Freigabe-Provenienz, Produktions-Consumer, VM-Readback, geänderte Folgeauswahl und E2/E3 **offen**. `full_loop_accepted=false`.

Nächster zulässiger Integrationsschritt: ein separat bestätigter, versionsgebundener Review-/Permission-Vertrag als unabhängige Vertrauenswurzel; danach disjunkter Claim auf den bereits dirty Orchestrator-Loader, Tests mit veränderten Store-Bytes und Vergleich der nächsten Entscheidung. Kein bloßes Setzen von `approved_for_cloud=true`.
