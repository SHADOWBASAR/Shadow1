# Paketidentität und deterministischer Offline-Import – Entwurf v1

**Geltungsbereich:** ausschließlich ein lokal kuratierter Atlas bereits veröffentlichter Dokumentationskorrekturen. Dies ist eine technische Spezifikation, keine Implementierung oder Behauptung über weitere Quellen. `atlas.py` liest heute ein JSON-Dokument mit exakt `nodes`/`edges`; Knoten haben `id`, `kind`, `label`, Kanten `src`, `rel`, `dst`, `source`, `known_at`. Zulässige Kanten sind `addresses` (change → issue), `touches` (change → component), `shipped_in` (change → release). Diese Abfrageoberfläche bleibt zunächst unverändert. `known_at` ist das konservative Datum der Quellenprüfung, nicht Publikations-/Merge-/Releasezeit. Ein isolierter Knoten hat keine datierte Beobachtung; `--as-of` blendet ihn aus. Verknüpfungen oder Auslieferungen werden niemals aus gemeinsamen Komponenten abgeleitet.

## 1. Identität ohne falsche Gleichsetzung

Eine **Paketidentität** bezeichnet eine redaktionell gepflegte *Dokumentationssammlung* innerhalb einer benannten Herausgeber-/Repository-Grenze, nicht ein ausführbares Move-Paket und nicht eine on-chain-Adresse. Der Vertrag trennt:

- `package_key`: stabile, vom Kurator vergebene ASCII-ID (`[a-z][a-z0-9-]{0,63}`), nur im Offline-Katalog eindeutig; nie aus Anzeigenamen oder Pfaden erraten.
- `publisher_repo`: HTTPS-URL eines kanonischen öffentlichen Quell-Repositories, ohne Credentials, Fragment oder Query. URL dient der menschlichen Nachprüfung, nicht dem Live-Abruf. Normalisierung erfolgt **nicht** durch Umdeutung von Hosts, Groß-/Kleinschreibung oder Redirects; Änderungen sind explizite Katalogmigrationen.
- `doc_root`: relativer POSIX-Pfad zu Dokumentation, ohne führenden Slash, `.`/`..`, Backslash, NUL oder leere Segmente; der Wurzelwert `""` ist nur als bewusst erlaubte Repo-Wurzel zu verwenden. Vergleich bytegenau nach JSON-Unescaping und Unicode-NFC-Prüfung; nicht automatisch casefolden. Ein Umzug erhält nur dann denselben `package_key`, wenn der Kurator die Kontinuität belegt.
- `revision_ref`: optionaler *belegter* vollständiger Commit-SHA oder explizite unveränderliche Veröffentlichungs-ID. PR-Nummer, Branchname, Kalenderdatum und lokaler Datei-Hash sind keine Veröffentlichungsrevision. Fehlt ein Nachweis, `null` statt Schätzung.
- `component_key`: lokale ID einer Dokumentationskomponente; referenziert genau einen `package_key` und einen relativen `doc_path`. Die stabile Schlüsselzuweisung ist eine redaktionelle Entscheidung; identische Dateinamen über Repos sind keine Identität.

Bei Kollision von `package_key`/`component_key` mit abweichendem Inhalt wird der Import abgewiesen, nicht zusammengeführt. Gleiche Dokumentationspfade in zwei Paketgrenzen bleiben getrennt. Ein `change` (PR-Korrektur), ein `issue` (redaktionelle Problemzusammenfassung), eine `release` (nur mit eigenem Auslieferungsbeleg) und ein `component` behalten ihre bisherigen Bedeutungen. Diese Identität erlaubt keine Rückschlüsse auf Move-Module, Bytecode, Vertragssicherheit oder ein Deployment.

**Rein erfundene Paketmetadaten als Schemaillustration (keine Quelle/kein Importbeleg):**

```json
{
  "package_key": "paper-lantern-handbook",
  "publisher_repo": "https://example.org/fiction/paper-lantern",
  "doc_root": "guide",
  "revision_ref": null,
  "component_key": "paper-lantern-handbook-glossary",
  "doc_path": "guide/glossary.md"
}
```

Alle Namen und URLs dieses Beispiels sind fiktiv. `doc_path` ist relativ zur Repo-Wurzel und muss bei nichtleerem `doc_root` darunter liegen; `component_key` bindet die Komponente, nicht das Git-Objekt. Die heutige CLI akzeptiert dieses Objekt **nicht**; es gehört ausschließlich zum vorgeschlagenen Importmanifest.

## 2. Import-Datenvertrag v1 (Vorschlag, getrennt vom bestehenden Atlas-JSON)

Das kuratierte Importmanifest enthält exakt `schema_version`, `packages`, `components`, `nodes`, `edges` und `provenance`:

- `schema_version`: Integer `1`; unbekannte Version und zusätzliche Top-Level-Felder → Fehler.
- `packages`: Objekte exakt `{package_key,publisher_repo,doc_root,revision_ref}`; eindeutige Schlüssel. Keine automatische Paket-Discovery.
- `components`: Objekte exakt `{component_key,package_key,doc_path,node_id}`; `node_id` referenziert einen `component`-Knoten und darf nicht mehrfach gebunden sein; Paket muss existieren. Komponenten ohne Zuordnung werden für neue Manifeste abgewiesen.
- `nodes`: genau die bestehenden `{id,kind,label}`; globale `id`-Eindeutigkeit, keine synthetischen Belege durch Import. Fiktive Paketmetadaten dürfen nie als echte Korrektur ausgegeben werden.
- `edges`: genau die bestehenden `{src,rel,dst,source,known_at}` mit bestehenden Endpunkt-/Datum-/HTTPS-Regeln. Jede Korrektur muss durch den Kurator als bereits öffentlich und Dokumentationsänderung bestätigt sein; der Validator kann den Aussagegehalt einer URL **nicht** beweisen. `shipped_in` verlangt eigenständigen expliziten Releasebeleg; Merge/PR allein genügt nicht.
- `provenance`: exakt `{curation_note,reviewed_at}`; nichtleerer menschlicher Prüfvermerk und valides ISO-Datum `YYYY-MM-DD`, ohne Belegersatzfunktion. Für zeitliche Abfragen zählt weiterhin ausschließlich das jeweilige `edge.known_at`.

Schema-Invarianten: Kanten-Endpunkte existieren; Typen entsprechen der jeweiligen Relation. Doppelte Kanten mit identischem Tupel `(src,rel,dst,source,known_at)` werden abgewiesen; verschiedene Quellen/Daten bleiben eigenständige Belege. `source` darf keine URL mit Zugangsdaten enthalten. Zusätzliche URLs in Paketmetadaten sind keine Kantenbelege. Die Normalform bewahrt IDs und Inhalte, serialisiert aber Pakete nach `package_key`, Komponenten nach `component_key`, Knoten nach `id`, Kanten nach `(src,rel,dst,known_at,source)` und Objektfelder in fester Reihenfolge; UTF-8, LF, keine BOM, `ensure_ascii=false`, kompakte JSON-Trennzeichen und genau ein abschließendes LF. Keine locale-, Uhrzeit-, Dateisystem- oder Netzabhängigkeit. JSON mit doppelten Schlüsseln, NaN/Infinity, ungültigem UTF-8 oder Unicode-Nicht-NFC in Identitätsfeldern wird abgewiesen. Grenzen für Datei-/Elementgröße müssen vor Allokation konfiguriert und als feste Version-1-Konstanten getestet werden; Überschreitung führt zu Fehler statt Trunkierung.

**Importablauf:** (1) eine explizit ausgewählte lokale UTF-8-Datei lesen, nie URLs auflösen; (2) strikt parsen und alle Invarianten/kuratierte Freigabe prüfen; (3) deterministisch normalisieren und SHA-256 über die *kanonischen Bytes* bilden; (4) bestehendes Atlas-Projektionsformat `{nodes,edges}` im Speicher erzeugen; (5) vorhandenen `atlas.validate` und eine Probe mit `atlas.select` ausführen; (6) erst nach Vergleich von Digest, Knotenzahl/Kantenzahl und erwarteter Diff-Zusammenfassung einen atomaren Snapshot-Wechsel innerhalb eines dedizierten lokalen Forschungsverzeichnisses durchführen. Daten- und DB-Bestände des übrigen Projekts bleiben unberührt. Erfolgsausgabe nennt Schema, Input-Digest, Output-Digest, Counts und abgelehnte/akzeptierte Revision; Logs ohne geheime URL-Parameter. Ein identischer Import ist bytegleich/idempotent. Abweichende Revisionen erfordern explizite kuratorische Freigabe; nie stilles Upsert, Union oder Löschen.

Der bisherige `public_cases.json`-Bestand bleibt Quelle für die bestehende CLI. Das neue Manifest soll außerhalb der Laufzeitabfrage stehen; Projektion ersetzt nicht automatisch die kuratierte Datei. Eine rein lokale Probe schreibt lediglich in ein temporäres Verzeichnis. Kein Netz, keine automatische Suche, kein Scanner, keine Dekompilierung, keine sicherheitsbezogene Zielermittlung.

## 3. Sprache/Schicht und nachzuweisende Rust-Schwelle

Python-Standardbibliothek genügt für den kleinen, redaktionell geprüften Bestand: `json` mit Duplicate-Key-Hook und strikter Zahlbehandlung, `unicodedata`, `hashlib`, `pathlib`, `tempfile`, `os.replace` und die vorhandenen `atlas.validate/select`. Pfadprüfungen auf Strings, nicht durch Öffnen der referenzierten Repo-Pfade; Importdatei und Ausgabeverzeichnis dürfen keine unkontrollierte Symlink-Auflösung erlauben. Vor produktivem Austausch: temporäre Datei im selben Dateisystem, flush/fsync, atomarer Replace, Verzeichnis-fsync wo unterstützt; bei fehlender Garantie Fehler oder dokumentierter eingeschränkter Windows-Durability-Status, keine Behauptung transaktionaler Sicherheit. Ein exklusiver lokaler Import-Lock oder ein compare-and-swap des vorherigen Digests verhindert verlorene Updates; fehlgeschlagener Compare lässt alten Snapshot intakt.

**Kein Rust-/Move-Code, keine neue Crate.** Rust wird nur erwogen, falls ein reproduzierbarer Benchmark auf realistisch großem, *harmlosen* kuratierten Fixture bei identischem Ergebnis und derselben Hardware eine dokumentierte Anforderung (z. B. Importzeit-/Speicherbudget) verfehlt, Profiling den Parser/Normalizer als Flaschenhals bestätigt und ein bestehender Rust-Aufrufpfad ohne neue Crate nachweislich Nutzen bringt. Vergleich: 30 Warm-Runs je Implementierung, p50/p95-Walltime, Peak-RSS, Inputgröße und identische Digest-/Fehlerfälle; Messwerte nicht vorwegnehmen. Ohne diese Evidenz bleibt Python Eigentümer der Importlogik. Move hat hier keine Rolle: Dokumentationspaketidentität ist keine Move-Typ- oder Paketidentität.

## 4. Migration und Rollback

1. Bestehende `public_cases.json` unverändert sichern, SHA-256 und aktuelle `atlas.select(..., as_of=...)`-Ergebnisse für feste Stichtage protokollieren; keine Graph-/Korpus-/DB-Migration.
2. Kurator erstellt Manifest v1 nur aus einzeln geprüften öffentlichen Dokumentationskorrekturen; weist Paket- und Komponentenschlüssel bewusst zu. Für ungeklärte Paketgrenzen oder Veröffentlichungsrevisionen keine stillen Werte ergänzen (`revision_ref:null`, ggf. Eintrag zurückstellen). Fehlende Releasebelege erzeugen **keine** `shipped_in`-Kante.
3. Dry-run validiert, normalisiert und vergleicht die Projektion mit dem bisherigen Atlas. Gleichheit ist Voraussetzung für eine reine Formatmigration; jede inhaltliche Erweiterung benötigt gesonderten Review der konkreten Quelle und Diff. `--as-of`-Ergebnisse dürfen nicht durch Importzeitpunkt rückdatiert werden.
4. Erst nach Freigabe atomarer Austausch eines ausschließlich dem Atlas gehörenden Snapshot-Pointers mit vorherigem Digest als Compare-Bedingung; altes Artefakt und seine Prüfsumme unveränderlich behalten. Kein Eingriff in aktive Speicher/Services.
5. Bei Parse-, Validierungs-, Digest-, Vergleichs- oder Austauschfehler: kein Teilimport. Bei regressiver neuer Revision: Pointer auf die geprüfte Vorgängerversion zurückstellen und deren Digest/Abfragen erneut prüfen; neue Version zur Diagnose behalten, keine destructive Bereinigung. Sollte Atomizität auf der Plattform nicht belegbar sein, Deployment blockieren und nur Dry-run verwenden.

## 5. Akzeptanztests (vor einer Implementierungsfreigabe)

| Test | Erwartung |
|---|---|
| Zwei Permutationen der Paket-/Komponenten-/Knoten-/Kantenreihenfolge | Kanonische Bytes und SHA-256 gleich; zweimaliger Import verändert nichts. |
| Paketgrenze: gleicher `doc_path` in zwei fiktiven Repos | Zwei getrennte Identitäten; keine automatische Zusammenführung. |
| Gleicher `package_key` mit anderem Repository; doppeltes `component_key`/`node_id`; fehlender Paketverweis | Eindeutige Diagnose; kein Snapshot-Wechsel. |
| `doc_path` mit `../`, Backslash, absolutem Pfad oder außerhalb `doc_root`; ungültige URL/Revision; nicht-NFC-ID | Ablehnung ohne Dateizugriff auf referenzierte Pfade. |
| Unbekannte Schema-Version, Extrafeld, doppelter JSON-Key, NaN, beschädigtes UTF-8, Grenzwertüberschreitung | Fail-closed; keine Teilausgabe und alter Snapshot bleibt lesbar. |
| Kante mit fehlendem Endpunkt, falschem Typ, ungültigem Datum, nicht-HTTPS-Beleg oder dupliziertem Tupel | Ablehnung vor Commit. |
| Nur `addresses`/`touches`, aber kein unabhängiger Releasebeleg | Keine `shipped_in`-Kante und keine implizite Auslieferung. |
| Beleg nach Stichtag bei `--as-of`; isolierter Knoten | Späte Kante vor Traversierung entfernt, isolierter und noch unbelegter Knoten unsichtbar; kein künstliches `known_at` aus `reviewed_at`. |
| Fehler nach temp write oder konkurrierender Digest-Wechsel | Vorversion und ihr Digest unverändert; Temp-Artefakt gezielt außerhalb des Bestands aufräumen. |
| Migration des bestehenden Bestands ohne neuen Inhalt | Projektion hat dieselben Knoten/Kanten und dieselben ausgewählten `--about`/`--as-of`-Antworten wie der Baseline-Digest. |
| Rückstellung des Snapshot-Pointers | Bytegleiche frühere Abfrageergebnisse; keine Datenbank- oder Servicewirkung. |

Vorhandene Baseline unabhängig davon ausführen: `python -B -m unittest discover -s research/quality_atlas -p test_atlas.py -v`. Die Tabelle spezifiziert **zukünftige** Tests; ihre Ausführung oder Implementierung wird hier nicht behauptet.
