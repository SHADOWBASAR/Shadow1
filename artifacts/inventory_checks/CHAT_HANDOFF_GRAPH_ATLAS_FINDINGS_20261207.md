# Handoff: Graph/Atlas/Max-Plus – aktueller defensive Befund

Stand: 2026-12-07. Dieser Handoff ist eine source-bound Zusammenfassung, kein E2/E3-Nachweis und keine Freigabe autonomer Security-Workflows.

## Architekturachsen

- Vollplan `shadow1_full_architecture_master_plan.md:1277–1285`: sechs fachliche Darstellungen: Quality Atlas (vier Unterkarten), DualGraph, BitVector/CSR, HDC, MAP-Elites, S1/S2/S3-Suchraum.
- Vollplan `:1249–1253`: sechs Speicher-/Abfrage-Engines: Kùzu, LadybugDB, DuckPGQ, ArcadeDB, Neo4j, HelixDB. Diese Achsen sind nicht identisch; Speichername beweist weder Parität noch Reader-Wirkung.
- Rust-Kùzu-Leser: `rust_controller/src/kuzu_cache.rs:468–480`. Neo4j ist globale Projektion/Read-Mirror; aktueller LAN-PC-Readback war nur teilweise autorisiert.

## Reproduzierte defensive Tests

- Azure Release `cab4b230`: vorhandene `compute_max_plus_h_hop_closure` auf neutraler Fünfknoten-Fixture, h=1/2, unabhängig gegen Pfadenumeration: korrekt; Nullkante `0`, fehlende Kante `-inf`.
- Max-Plus historische Lücken: parallele COO-Kanten 2+3 wurden zunächst addiert (`5`), obwohl der alternative Max-Plus-Pfad `max=3` braucht; negative CSR-Werte wurden zunächst blockiert; endliche Werte `<= -1e8` wurden zunächst als fehlend behandelt. Im aktuellen lokalen Stand `fd09b0f3` sind Optionen `duplicate`/`allow_negative` und die Extraktionskorrektur vorhanden; VM-Abnahme steht offen.
- Rust Guard: `crates/graph-projection/src/lib.rs:130` enthält inzwischen `!self.truncated`; damalige Regression: HEAD-Version rot (abgebrochenes Ergebnis akzeptiert), korrigierter Guard grün. Nicht automatisch Azure-Deployment.
- Kùzu-Doku-Graph-Restore: 3 Knoten, 2 gerichtete versionierte Kanten; unabhängige zweite Test-DB, Digestgleichheit, manipulierte Kante vor Import zurückgewiesen. Kein Neo4j-Migrationsnachweis.

## Statusgrenzen

- Aktueller lokaler Git-Stand am letzten Abgleich: `fd09b0f3`; Remote/VM-Stände können abweichen. Lokaler Arbeitsbaum enthielt fremde Änderungen; nicht überschreiben.
- E2=0, E3=0, `full_loop_accepted=false`, solange keine revisionsgebundene Writer→Reader→Folgeentscheidung inklusive unabhängiger Kontrollen vorliegt.
- Modell-/Policy-Grenze: Keine Umgehung von Sicherheits- oder Modellrichtlinien, keine Aktivierung autonomer Angriffs-/Exploit-Workflows, keine Mainnet-Schreibvorgänge. Defensive Offline-Tests und reine VM-Status-Readbacks bleiben zulässig.
