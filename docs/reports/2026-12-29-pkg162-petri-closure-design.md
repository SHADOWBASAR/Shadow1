# PKG-162 Modul A — Petri-Closure Design- & Testvertrag

**Stand:** 2026-12-29 (00:55) · **Claim:** Coordinator erteilt am 29.12. ausdrücklich NUR Design+Testvertrag in disjunkten Plan-/Testdateien. **Keine Produktiv-Writes, keine Aktivierung vor Gate-B grün.** Produktiver Modul-A-Claim wird nach Gate-B erteilt.
**Rollen (Dreier-Verbund):** Coordinator entscheidet · GLM-5.3/framework-engineer baut · Astra reviewed.
**Grenzen:** F-27 (28 Crates + pub mod monitor; Modul in bestehende Strukturen, 0 neue Crates), F-28, 0 Mainnet, N5 hat Vorrang vor Algebra, E2=0/E3=0/full_loop_accepted=false.

## 1. Ziel & Dual-Use
Lineare Ressourcen-Algebra über dem MoveTypeGraph: Move-Objekte ohne drop/copy sind streng linear — jede public(package)-Entry-Funktion ist ein Petri-Transition mit Typ-Effekten. Daraus zwei Nutzungen:
- **Konstruktive Angriffspfade:** Ganzzahlige Lösungen u >= 0 mit C·u >= e_target (geschütztes Asset/Cap OHNE Admin-Input) liefern sofort einen PTB-Vorschlag (welche öffentlichen Funktionen, wie oft).
- **Hot-Potato-Präfilter:** C_h·u = 0 (Hot-Potato-Balance) verwirft ungültige PTB-Kandidaten deterministisch in < 1 ms, BEVOR Movy/PARALLAX Rechenzeit verbrauchen — höhere Trefferquote gültiger PTBs.

## 2. Datenquellen (nur bestehende)
- Skry `--dump-facts` (deterministische Regeln): Funktions-Signaturen mit Typ-Ein-/Ausgaben, Capability-Anforderungen.
- movy-analysis `type-graph` + `call-graph` + `export-repo-info` (10 Subcommands, VM1-Rolle).
- Optional Knowdit-Fakten (quellgebunden) für semantische Anreicherung — NICHT als alleinige Quelle.

## 3. Inzidenzmatrix C (Vertrag)
- Zeilen = Objekt-/Cap-Typen T, Spalten = public Entry-Funktionen F. C[t,f] = Summe der Typ-Deltas (+1 erzeugt/zurückgegeben, -1 verbraucht/zerstört) von f.
- `required_caps(f)`: Capability-Typen, die der Aufrufer halten muss (Caps werden NICHT konsumiert — nicht in C, sondern als Aufruf-Beschränkung).
- `hot_potato_types`: Typ-Menge H (global über alle Funktionen, die ihn deklarieren) mit Pflicht-Balance C_h·u = 0 je PTB.
- `entry_public(f)`: Nur öffentliche Entry-Funktionen sind für Angreifer-Pfade nutzbar.
- **Fail-closed:** Unbekannte/falsche Signatur-Schemata (fehlende Felder, falsche Typen, delta=0) erzeugen ValueError — kein Raten, kein Fake-Verdict, keine erfundenen Kanten.

## 4. Attack-Pfad-Solver (Referenz: tests/test_pkg162_petri_closure_contract.py)
Minimale ganzzahlige Lösungen u (Bound max_u, deterministische Suche aufsteigend nach Summe) mit:
- `net = C·u`; `net[target] >= 1` (Extraktion),
- Hot-Potato: `net[h] = 0` für alle h in H,
- `net[t] >= 0` für alle übrigen t (Angreifer kann nichts aus dem Nichts bereitstellen),
- Cap-Beschränkung: u[f] > 0 nur wenn `required_caps(f) ⊆ attacker_caps` (KEIN Admin-Cap im Standardsatz).
Produktion (nach Gate-B): Rust-Modul `petri_closure` im bestehenden rust_controller (0 neue Crates), exakte Enumeration bei kleinen öffentlichen Funktionsmengen + LP-Relaxation als Schranke; identische Vertragssemantik.

## 5. Hot-Potato-Präfilter (Vertrag)
Für jeden PTB-Kandidaten (calls = {fn: n}): gütlig NUR wenn alle Hot-Potato-Typen balanciert sind. Verdict `invalid_hot_potato_balance` (mit Typ+Differenz) oder `valid` — niemals still PASS. Verdrahtung (produktiv, nach Gate-B): vm_execution_bridge PTB-Synthese (Verwerfung vor Ausführung) + validation_gate (Vorfilter vor Queue-Enqueue).

## 6. Testvertrag (6 Fälle, Referenz ist Teil des Tests)
1. Ungesicherte withdraw-artige Funktion (Asset +1, keine Cap) → Angriffspfad {withdraw:1} existiert.
2. Gleiche Funktion mit AdminCap-Pflicht, attacker_caps leer → KEIN Pfad.
3. Flash-Borrow (Coin +1, Receipt∈H +1) ohne Repay → Präfilter invalid.
4. Borrow+Repay (Coin -1, Receipt -1) → Präfilter valid.
5. **Hot-Potato-Evasion (der echte Bug-Fall):** Repay verbraucht NUR Receipt, nicht Coin → Typ-Balance hält, aber Coin-Extraktion möglich → Angriffspfad {borrow:1, repay:1} wird gefunden.
6. Unbekanntes/fehlerhaftes Signatur-Schema → ValueError, kein Verdict (fail-closed).

## 7. Abnahme (produktive Phase, nach Gate-B grün)
Writer→Reader→Effect-Receipts auf derselben Revision; Aktivierung nur nach Gate-B-Zweitzeugen (N5-Vorrang); jede Angriffspfad-Ausgabe ist E1-Kandidat, NIEMALS direktes E2/E3. Astra reviewed dieses Design (Review-Runde nach Lieferung).

**Beleg:** Referenz-Implementierung + alle 6 Fälle: `tests/test_pkg162_petri_closure_contract.py` (selbstständig lauffähig, isolierte Fixtures, 0 Produktiv-Zugriffe).

## 8. Astra-Finalreview-Korrekturen (Coordinator-Triage 29.12., verbindlich)

Die Abschnitte 3-5 beschreiben die AGGREGIERTEN Bedingungen (notwendige Bedingungen auf Markierungs-Ebene). Der Finalreview korrigiert/ergänzt verbindlich:

1. **P-Invarianten statt Bilanz-Resonanz:** Oekonomische Conservation ist eine P-Invariante `y^T·C = 0` (gewichtete Typ-Kombination, invariant unter JEDEM Feuern), NICHT die T-Invariante `C·x = 0` (nur wiederholbare Zyklen). Externe Fluesse (Deposits/Withdrawals ausserhalb des Protokolls) muessen als eigene Spalten/Uebergaege in C modelliert werden, sonst bricht die Invariante scheinbar. Referenz: `conserved_combinations()`.
2. **Pre/Post/Firing-Sequenz statt Bilanz=Erreichbarkeit:** Aggregiertes `net >= 0` ist KEINE Feuerbarkeit. Eine Multimenge u ist nur feuerbar, wenn EINE Reihenfolge existiert, in der jeder verbrauchte Typ durch die Anfangs-Ausstattung oder fruehere Produktionen gedeckt ist (Gegenbeispiel: unfinanzierter Swap verbraucht Coin VOR der Produktion — Aggregate sagt ja, Sequenz sagt nein). Referenz: `is_firable_sequence()` + `attack_paths_v2()` (nur v2-Loesungen sind feuerbar bewiesen).
3. **Cap-Erzeugung/Verbrauch/Objektidentitaet:** Caps, die oeffentliche Entry-Funktionen ERZEUGEN koennen, erweitern die effektive Angreifer-Cap-Menge (`effective_attacker_caps()`) — naive required_caps-Pruefung ohne Cap-Herkunft ist unsicher. Objektidentitaet (Shared vs. Owned, Instanz-Bindung) ist typlevel UNBEWIESEN und bleibt eine separate Gate-Anforderung.
4. **Bounds/BOUNDED_NO_SOLUTION:** Der Solver liefert ein EXPLIZITES `BOUNDED_NO_SOLUTION`-Verdict mit Suchraum-Groesse, wenn innerhalb `max_u` keine Loesung existiert — leere Liste + erschöpfter Bound ist KEIN Nichtexistenzbeweis und wird nie als solcher ausgegeben (fail-closed, keine Still-Verschwiegenheit).
5. **Hot-Potato BALANCE_PASS_ONLY:** Hot-Potato-Balance `C_h·u = 0` ist notwendig, NICHT hinreichend — sie beweist NICHT, dass der Receipt an die richtige Protokoll-Instanz/Identitaet zurueckgegeben wird. Verdict-Semantik: BALANCE_PASS_ONLY; Instanz-/Objektidentitaet bleibt Gate-Aufgabe.
6. **Move-Visibility/Generics/Digests/Checkpoint:** Nur `public`/entry-Funktionen sind Angreifer-Pfade (`public(package)`-Adapterpfade muessen explizit aufgeloest werden); generische Funktionen werden je Monomorphisierung als eigene Spalten modelliert; JEDE Signaturmenge bindet Package-Digest + Checkpoint (Stale-Signaturen = keine Gueltigkeit ueber Versionsgrenzen).

**Erweiterte Belege:** Die Gegenbeispiel-Tests (unfinanzierter Swap, Cap-Erzeugung, BOUNDED_NO_SOLUTION, P-Invariante mit/ohne externe Fluesse, BALANCE_PASS_ONLY) liegen in derselben Testdatei. KEINE Produktivverdrahtung vor Gate-B gruen (unveraendert).
