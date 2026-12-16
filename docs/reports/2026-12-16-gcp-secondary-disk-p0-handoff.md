# P0-Handoff: GCP Secondary Root voll (16.12.2026)

**Adressat:** exklusiver Partner-Writer `gcp2-v24-rollout`, Board `75874a49` Claim **#356**. **Status:** Git-lesbarer Handoff, **kein** offizieller Empfang/ACK durch den Adressaten belegt. Letzter lesend geprüfter Board-Eintrag #357; #354–#356 nicht übergeben. Basis des Berichts: lokaler Shadow1-HEAD `1381b714da7916f0c819acecc43bfaeda682c873`. Gastcheckout beim vorherigen Readback `290d4f057411f11803c1e88b485d8aef36b93019`; keine Gleichsetzung von lokalem HEAD und Gastprozess.

## Reale Beobachtung, nicht Handlung

`shadow-gcp-worker`, Projekt `groovy-camera-517513-i1`, Zone `europe-west3-b`, UTC **15:08:18–15:09:30**. IAP-SSH jeweils Exit **0**; lesende `df`, `du`, `find` und Journale mit explizitem Projekt/Zone. Root-Dateisystem: **124678225920 Byte gesamt, 124661448704 Byte belegt, 0 Byte verfügbar, 100 %**. Größter belegter Pfad: `/srv/shadow/prod/data/data/memory/kuzu_db` **102627377152 Byte (95,58 GiB)**; `kuzu_db.wal` 3051520 Byte. `movy_runs` nur 2395090944 Byte (2,23 GiB). `/srv/shadow/prod/data/data` ist laut `namei` ein reales Verzeichnis, kein Symlink. **Keine redundante oder löschbare Datenbank bewiesen.** Elternverzeichnisse aus `du` überlappen und dürfen nicht addiert werden.

Vorangehender Live-Fehler (UTC 14:44–14:45): Formal-Worker Restartzähler 454→457, Exit 1 mit `OSError [Errno 28] No space left on device` für `/srv/shadow/prod/data/movy_runs/solver_racing_metrics.json.tmp.1005877`; Bridge Exit 1/`Errno 28` unter `cetus_clmm/output_latest/queue`. `sudo -n journalctl` Exit 0; Warnung `system.journal is truncated, ignoring file` begrenzt die Journal-Evidenz. Controller und Orchestrator waren beim Readback aktiv; daraus folgt kein gesundes Formal-/Bridge-Ergebnis.

Begrenzte weitere Größen: `/var/log/syslog` 2448433152 Byte; `/srv/shadow/build_prover` 2027089920 Byte; `/var/cache/apt` 455827456 Byte. `journalctl --disk-usage` meldete 976,2 MB, nicht identisch mit `du` auf Journalpfade. Dateien/Korpora/DB/WAL/Evidenz **nicht** als Cleanup deklarieren. Primary hatte zuletzt 72 GiB frei, weniger als die 95,58-GiB-DB.

## Zuständiger nächster Schritt

1. **#356-Owner** bestätigt Empfang und prüft live Volumeidentität, Größe, Mount/Filesystem, Kosten und laufende Writer. Keine Wiederholung des bereits abgeschlossenen Größeninventars ohne Zustandsänderung.
2. Bevorzugt nach gesonderter Autorisierung: datenverlustfreie **In-place-Root-Volume-Erweiterung** samt Filesystem-Growth, `df`-/Mount-/Write-Readback und anschließendem Formal-/Bridge-Fehlercheck. Keine ungesicherte DB-Kopie/Verschiebung.
3. Jede alternative Auslagerung erfordert konsistenten Backup-/Snapshot-, Prüfsummen- und Restore-Nachweis sowie Single-Writer-Handoff. Keine DB-/Corpus-/Evidenzlöschung, kein Journal-Truncation/Vacuum und kein wirkungsloser Service-Restart.

**Ausgeführt:** nur lesende SSH-/Filesystem-/Journaldiagnose durch `shadow-gcp-operator`. **Nicht ausgeführt:** Resize, Löschung, DB-Migration, Build, Deploy, Dienststopp/-start, Credential-/ACL-Änderung. `E2`/`E3` nicht hochgestuft; `full_loop_accepted=false`. Dies ist kein Gast-Akzeptanzreceipt und kein direkter Partnerboard-Eintrag.
