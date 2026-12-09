# Stage 13 / Slot 13C – ABI-, SQLite- und SCA-Gegenprüfung (28.11.2026)

**Prüfstand:** `feat/movy-01-06-integration`, lokaler HEAD `6f45d4a2`, Arbeitsbaum mit offenen Änderungen. Quellcode und datierte VM-Belege gelesen; OSV und npm-Registry in diesem Lauf direkt abgefragt. Kein neuer Fork-Aufruf, kein Mainnet-Zugriff, kein Gastzugriff, keine DB geöffnet, keine Installation und kein Testlauf. Ein Plan ist kein Laufzeitbeleg.

## 1. ABI am Checkpoint 341905794: Befunde, keine bestätigten Aufrufsignaturen

Stage 12 meldet für den lokalen Fork **0/6 erfolgreiche Kandidaten** und **0/6 E3**. `GetObject` belegt die dort berichtete Objektauflösung, nicht die exportierte Funktionssignatur. Der Stage-13-Plan nennt einen explizit übergebenen `TxContext` als Ursache. Die allgemeine Sui-Regel stimmt: Ein zulässiger abschließender `&TxContext`/`&mut TxContext` wird von der Laufzeit bereitgestellt und ist **kein explizites PTB-Argument**. `ArityMismatch` allein identifiziert aber nicht das überzählige oder fehlende Argument.

| Protokoll | Was der datierte Beleg tatsächlich trägt |
|---|---|
| Pyth | Preisobjekt gelesen, drei Aufrufe mit `ArityMismatch`. Kein Nachweis der vollständigen ABI, der Bindung aller drei Aufrufe an das gelesene Paket oder einer erfolgreichen Preisaktualisierung. |
| Supra | `Dependent package not found on-chain`: Die Paket-/Abhängigkeitsauflösung des konkreten Versuchs schlug fehl. Das beweist weder eine Signatur noch für sich allein, **welche** Paket-ID fehlte. Eine als `package_digest` bezeichnete Zeichenfolge ist kein Nachweis einer veröffentlichten Paketobjekt-ID. |
| Switchboard | `FunctionNotFound` für den versuchten Aufruf. Name, konkrete Paketversion und Aufrufbarkeit sind nicht unabhängig belegt; eine bestimmte Sichtbarkeit oder ein Upgrade als Ursache folgt nicht aus dem Fehler. |
| Scallop `x_oracle` | Ein Scallop-Paketobjekt wurde gefunden. Die sechs Ergebniszeilen enthalten keinen gesonderten erfolgreichen `x_oracle`-Aufruf und keinen normalisierten ABI-Beleg für dieses Modul. |
| Cetus | Fehlgeschlagen ist laut Tabelle `repay_flash_loan`, **nicht** eines der erfragten Symbole `flash_swap`/`repay_flash_swap`. Daraus folgt weder deren Abwesenheit noch eine bestätigte Signatur. |

**Abnahmegrenze:** Für jedes Symbol fehlt im ausgewerteten Lauf ein Beleg mit Checkpoint, Paketobjekt-ID **und** -version/-digest sowie Modul und dort deklarierter Signatur. Ein aktueller Quellbaum ersetzt diesen historischen Nachweis nicht. Keine zielbezogene PTB-Konstruktion oder Replay-Rezeptur. Quellen: `docs/reports/2026-11-28-neon-stage12-e2-parallax-verification.md:23–57`; `docs/plans/stages/STAGE-13-PKG-60-61-sonar-debug-abi-ptb-4node-oc-full.md:14–19`.

## 2. `asi_arch_memory.db`: Schreibpfad gefunden, konkrete systemd-Ursache offen

`rust_controller/src/main.rs:1835,7777–7861`: `apply_live_recombination_step` ruft im Nicht-Dry-Run den IPC-Datei-Writer auf; `.ok()` verwirft dessen Fehler. Die Funktion öffnet selbst **keine** Sophia-SQLite-Verbindung. Bei `--data-dir` ohne explizites `--sophia-db` wird der DB-Pfad hingegen aus `data_dir/memory/asi_arch_memory.db` gebildet (`main.rs:8302–8310`). Ein tatsächlicher Writer reicht `self.config.sophia_db_path` an `SophiaEpisodicMemory.record_episode` weiter (`rust_controller/src/storage_router.rs:1451–1486`). Die Python-Verbindung öffnet die Datei regulär und fordert WAL an (`edge_memory/sophia_episodic_memory.py:108–112`). Damit sind sowohl die DB-Datei als auch das Verzeichnis für Journal-/WAL-Begleitdateien relevant.

**Kein Nachweis für „Dateieigentümer falsch“.** Der Stage-13-Plan nennt Schreibrechte als Reparaturziel, liefert aber weder die effektive Dienstidentität noch Dateirechte, Mount-Optionen oder systemd-Schreibfreigaben. Der absichtliche `mode=ro`-Zugriff in Stage 12 betrifft eine **andere DB**, `shadow_ipc_bus.sqlite3`. Historische Read-only-Proben und Azure-Zähler sind kein aktueller Fehlernachweis für den GCP-Dienst. Für die Ursachenentscheidung fehlen aus **demselben Fehlerzeitfenster**: Journal mit Unit/PID und SQLite-Fehlercode, tatsächlich aufgelöster DB-Pfad, effektive UID/GID, `stat`/`namei` für Datei und Elternpfad sowie Mount- und systemd-Namespace-Sicht (`ProtectSystem`, `ReadOnlyPaths`, `ReadWritePaths`). Damit erst lassen sich falscher Pfad, Unix-Rechte, schreibgeschützter Mount und Dienst-Sandbox unterscheiden. Keine Rechteänderung empfohlen, bevor diese Zuordnung steht.

## 3. SonarQube SCA: echter Versionsmatch, kein Nachweis ausgeführten Schadcodes

- `external_frameworks/sui-lending-protocol/package.json:14–21` deklariert **das npm-Paket** `fs@0.0.1-security` als direkte Abhängigkeit, nicht nur das eingebaute Node-Modul. `pnpm-lock.yaml:27–29,979–981` fixiert Version und SHA-512 (`dev: false`).
- **Live-Gegenprobe:** [OSV MAL-2025-21003](https://api.osv.dev/v1/vulns/MAL-2025-21003) betrifft npm `fs`; der publizierte Bereich beginnt bei `0` ohne ausgewiesene Endversion. [npm-Metadaten](https://registry.npmjs.org/fs/0.0.1-security) beschreiben die Version als Sicherheitsplatzhalter. Den **572 Byte** großen Registry-Tarball ausschließlich im RAM gelesen: SHA-512 `3XY9e1pP0CVEUCdj5BmfIZxRBTSDycnbqhIOGec9QYtmVH2fbLpj86CFWkrNOkt/Fvty4KZG5lTglL9j/gJ87w==` stimmt mit dem Lockfile überein. Enthalten: nur `package/package.json` und `package/README.md`; keine Abhängigkeiten, kein Installations-Hook, nur ein `test`-Skript. Nichts daraus ausgeführt.
- **Disposition:** Inventartreffer bestätigt. Für **genau dieses Artefakt** kein ausführbares Modul oder Installations-Hook gefunden; eine Installation im ausgelieferten Image ist damit weder bewiesen noch ausgeschlossen. Kein pauschales „False Positive“. `sonar-project.properties:3–6` enthält eine Quellcode-Ausnahme für das Fremdprojekt; eine eigene `sonar.sca.exclusions`-Regel wurde dort nicht gefunden. Der in Stage 13 genannte PR-Blocker wurde nicht live im Sonar-Dashboard nachgeprüft.
- **Empfehlung:** Für das tatsächlich ausgelieferte Image SBOM/Installationspfad prüfen. Falls nur die Node-Standardbibliothek benötigt wird, unnötige npm-Abhängigkeit upstream entfernen und Lockfile kontrolliert aktualisieren. Falls ausschließlich Referenzmaterial: Entscheidung eng an Pfad, Version und Integrität binden; keine globale Unterdrückung der Advisory.

## 4. Live-Gastbefund GCP shadow-control (OpenClaw shadow-gcp-operator)

**Durchführung:** 28.11.2026, kurze `gcloud compute ssh --tunnel-through-iap`-Leseaufrufe auf `shadow-control` (`shadow-511912`, `europe-west3-a`) als `ext_silaeren2018_protonmail_com`; Kontrollhostname `shadow-control.europe-west3-a.c.shadow-511912.internal`, Kontrollzeit 14:50:27 UTC. Zusätzlich **kein `journalctl`**: Für dieses Konto erscheinen `-- No entries --` mit dem Hinweis fehlender `adm`/`systemd-journal`-Gruppe. Das Unit-Journal ist daher nicht belegt; die tatsächliche Fehlermeldung stammt aus `StandardOutput/StandardError=append:/mnt/disks/shadow-data/shadow-rust-controller.log`.

**Service-Sandbox (`systemctl cat` + `systemctl show`):** `User=User`, `Group=` leer, `WorkingDirectory=/mnt/disks/shadow-data/Shadow1`, `ReadWritePaths=` leer, `ProtectSystem=no`, `ProtectHome=no`, `MainPID=2026903` unter UID `User`, `NRestarts=0`, Spitze `MemoryMax=12G`. Es lag also **kein** `ReadOnlyPaths`/`ProtectSystem` vor, das Schreiben grundsätzlich sperrt.

**Beobachteter Fehler (Log, nicht Journal):**

```
[BanditPersistence] Failed to persist strategy_bandit_state: ... asi_arch_memory.db: attempt to write a readonly database |
[SOPHIA-SQLITE] Write errors: ... attempt to write a readonly database
[COGNEE-SQLITE] write errors: ... attempt to write a readonly database
```

Betroffen waren **zwei** vom laufenden Dienst genutzte DB-Dateien (Kontrolltext unverändert): `/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db` und `/mnt/disks/shadow-data/Shadow1_release/data/memory/asi_arch_memory.db`. Beide Dateien lagen als `root:root 644`; die begleitenden `-shm`/`-wal` waren `User:User`.

**Sichere Rechtekorrektur (0 Datenänderung):** Auf ausdrücklichen Auftrag `chown User:User` und `chmod u+rw` auf **beide** DB-Dateien; nur Metadaten. Kontroll-`stat` danach durchgehend `User:User`. Ergebnis:

| Datei | vorher | nachher |
|---|---|---|
| `Shadow1/data/memory/asi_arch_memory.db` | `root:root 644` | `User:User 644` |
| `Shadow1_release/data/memory/asi_arch_memory.db` | `root:root 644` | `User:User 644` |

**Verifikation:** `PRAGMA quick_check` ergab `ok` nur für die DB im Verzeichnis Shadow1. Das prüft die Struktur, nicht Bytegleichheit oder Schreibfähigkeit. Ein nicht angeforderter manueller Neustart wurde zunächst verweigert und anschließend mit `sudo -n` ausgeführt: PID 2026903 → 2708331, Dienst aktiv. `NRestarts=0` widerlegt den manuellen Neustart nicht.

**Grenzen:** Der Dateiscan war auf Tiefe 4 und lesbare Pfade begrenzt; keine vollständige Disk-Inventur. Auch `Shadow1/data` wurde als root:root 775 beobachtet, aber nicht verändert. Backups und WAL/SHM blieben unangetastet. 14 Readonly-Treffer in den letzten 400 Logzeilen sind zeitlich nicht eindeutig dem Neustart zugeordnet. Die Episodenmeldung allein bestätigt keine Schreibwiederherstellung nach dem Neustart. BigQuery meldete separat PERMISSION_DENIED. Kein DB-Reset, keine Löschung, kein expliziter SQL-Schreibtest.

