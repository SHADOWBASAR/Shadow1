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

## 9. Astra-Finalreview v2-Korrektur -> Petri-Closure v3 (Coordinator 29.12., verbindlich)

Der Finalreview befand die v2-Referenz als UNSOUND. Beide Befunde sind korrekt und in v3 behoben:
1. **Multiplizitaets-Buchung (v2-Bug):** `is_firable_sequence` pruefte die Vorbedingung nur fuer EINEN Aufruf, buchte aber die gesamte Multiplizitaet — ein Aufruf-n-mal wurde faelschlich als feuerbar bestaetigt. v3 (`fire_sequence_v3`) expandiert die Multimenge in EINZELNE Feuerschritte: jeder Schritt prueft seine vollstaendige PRE-Multimenge gegen die AKTUELLE Markierung und bucht nur seinen eigenen POST. Gegenbeispiel-Test: 1 Coin + 2 Burn-Aufrufe -> v3 lehnt ab (erster Burn feuert, zweiter blockiert), waehrend ein Swap, der seine Coin zurueckgibt, mit EINER Coin dreimal feuern darf.
2. **Phantom-Cap (v2-Bug):** `effective_attacker_caps` gewaehrte theoretisch erzeugbare Caps VORAB in die Ausstattung — ohne dass der erzeugende Schritt tatsaechlich feuerte. v3: Caps existieren nur als Markierungselemente; ein Cap zaehlt erst NACH dem realen Feuerschritt des Erzeugers; `required_caps` sind praesenz-gepruefte PRE-Bedingungen (nie konsumiert). Gegenbeispiel-Test: init_cap verbraucht eine Fee, die der Angreifer nie haelt -> AdminCap bleibt Phantom -> Guarded-Withdraw unfeuerbar.
3. **CoinValue != ObjectCount:** Das Typmodell zaehlt ausschliesslich OBJEKTINSTANZEN. Wert-/Betragssemantik (ein Coin-Objekt mit Wert X) gehoert NIEMALS in das Petri-Modell, sondern ausschliesslich in den oekonomischen Replay-Gate (Gate C/D). Test versichert: Petri-Pfade tragen nur Instanzenzaehler, nie value/amount.
4. **Vollqualifizierte Typen/IDs:** Produktionsbindungen erfordern package-qualifizierte Typnamen (`0xPkg::module::Type`) plus Package-Digest/Checkpoint (Abschnitt 8.6); gleiche Kurznamen aus verschiedenen Paketen sind DISTINCT (Test).
5. **Bounds/UNKNOWN statt NO_SOLUTION:** Wird die Suche durch ein Budget abgebrochen, lautet das Verdikt EXPLIZIT `UNKNOWN_SEARCH_BUDGET_EXHAUSTED` — niemals `NO_SOLUTION`. `BOUNDED_NO_SOLUTION` bleibt ausschliesslich die bound-relative Aussage nach vollstaendiger Enumeration innerhalb `max_u`.
6. **Produktions-Solver: schrittindizierte QF_LIA statt 4^n-Enumeration:** Variablen x_(f,t) in {0,1} (feuere f zum Schritt t), Markierungen m_(type,t); Uebergangsgleichungen m_(t+1) = m_t + SUM x*POST - SUM x*PRE, Aktivierung m_t >= PRE*x, Cap-Praesenz, Ziel in irgendeinem t <= k; Loesung via Triple-SMT (Z3/cvc5) als QF_LIA. DIESES ENCODING IST NUR DESIGN — kein Produktiv-Claim, keine Aktivierung vor Gate-B (unveraendert); die greedy-v3-Referenz ist bewusst einfach und KEIN Beweisersatz.
Gegenbeispiel-Tests in der Testdatei: 1-Coin-2-Burn, Swap-Refire, Phantom-Cap (Fee-gebremst), Real-Cap-Sequenz, unerreichbarer Zyklus, Timeout->UNKNOWN, qualifizierte Typen, Instanzenzaehler-ohne-Wert. Kein Commit/Deploy; kein Produktiv-Claim.

## 10. Modul B: isolierter echter Z3-QF_LIA-Referenzsolver (Coordinator-Dispatch pkg162-petri-qflia-reservoir, 29.12.)

Ergaenzung zu §9.6: das dortige QF_LIA-Encoding ist jetzt als ISOLIERTE REFERENZ in der Testdatei implementiert und gegen echtes Z3 ausgefuehrt (kein Produktivmodul, kein Commit/Deploy, keine Aktivierung vor Gate-B):

1. **Schrittindizierte Encodierung:** Variablen x_(f,t) in {0,1} (Transition f feuert in Schritt t) mit SUM_f x_(f,t) <= 1 — MAXIMAL EIN Transitionsschritt pro Schritt; Markierungen M_(p,t) als NICHTNEGATIVE Ganzzahlen (Instanzenzaehler, CoinValue-Semantik bleibt Gate C/D, §9.3); Uebergangsgleichung M_(p,t+1) = M_(p,t) + SUM_f x_(f,t)*(POST_f(p) - PRE_f(p)) mit VOLLSTAENDIGEN PRE/POST-Multimengen aus dem Signatur-Schema; Aktivierung x_(f,t) -> M_(p,t) >= PRE_f(p); CAP-PRAESENZ x_(f,t) -> M_(c,t) >= 1 (Caps werden nie konsumiert, kein Phantom-Cap-Vorab-Grant); mindestens ein echter Feuerschritt (kein Leerlauf-SAT); optionale max_firings-Obergrenze (Gegenstueck zu v3 max_u) fuer minimale konkrete Angriffspfad-Vorschlaege; Hot-Potato-Schlussbedingung M_(h,steps) = 0 (Receipts am Ende geschlossen; Instanzidentitaet bleibt Gate-Aufgabe, §8.5). Vollqualifizierte Typnamen sind gewoehnliche Strings und damit DISTINCT (Test 0xa/0xb).
2. **Verdicts:** SOLUTION_FOUND mit KONKRETER Sequenz (Feuerreihenfolge je Schritt) plus Endmarkierung; BOUNDED_NO_SOLUTION nur bound-relativ nach Z3-unsat innerhalb 'steps' (Schritt-Bound-Test: Kette T0->T3 mit steps=2 UNSAT, steps=3 SAT); UNKNOWN_TIMEOUT_OR_BUDGET bei Z3-unknown/Timeout — NIE NO_SOLUTION (Timeout-Test: hartes, fuer jeden Schritt UNSAT-Netz mit 1-ms-Budget -> UNKNOWN; mit echtem Budget -> ehrliches BOUNDED_NO_SOLUTION). Fail-closed: ungueltige Schemata/Parameter -> ValueError, z3 fehlt -> RuntimeError, kein Verdict.
3. **Ehrlicher Z3-Guard:** Z3_AVAILABLE wird per echtem Import geprueft; bei fehlendem z3 werden ALLE z3-Tests SKIP markiert (pytest.mark.skipif) und der Referenzlauf ist auf VM2 nachzuweisen (azureuser@135.222.208.253, shadow-vm2): 'pytest tests/test_pkg162_petri_closure_contract.py -k z3_qflia'. NIE ein Fake-Verdict ohne echten Solver.
4. **Gegenbeispiel-/Vertragstests gegen Z3:** unguarded withdraw (konkrete Sequenz), Phantom-Cap ohne/mit Fee (Cap erst nach echtem Feuerschritt), 1 Coin + 2 Burns (target_min=2 -> bound-relativ UNSAT; target_min=1 -> Sequenz [burn]), Cap-Praesenz nie konsumiert (3 Swaps mit 1 TradeCap, Cap bleibt in Endmarkierung), Hot-Potato-Evasion gefunden + balancierte Variante geschlossen, unerreichbarer Zyklus, Timeout->UNKNOWN, vollqualifizierte Typen, Cross-Validierung der Z3-Sequenz durch fire_sequence_v3-Replay (gleiche Endmarkierung), Schritt-Bound-Relativitaet, fail-closed-Inputs.

## 11. Modul B: P-Invarianten y^T C <= 0 (getrennt) + Reservoir-Gegenbuchung externer Fluesse

Ergaenzung zu §8.1 (dort exakte Erhaltung y^T C = 0): GETRENNT davon liefert p_invariants_le() Gewichtungen y >= 0, y != 0 mit y^T C <= 0 komponentenweise ueber ALLE Spalten (interne Transitionen PLUS explizit modellierte externe Fluesse als eigene Spalten):

1. **Semantik:** y^T C <= 0 erlaubt MONOTONEN VERLUST (y^T M kann unter jedem Feuern nur sinken oder halten) und verbietet UNTERLEGTE ERZEUGUNG (y^T M kann nie steigen). Exakte Erhaltung (y^T C = 0) bleibt ausschliesslich conserved_combinations vorbehalten — beide Referenzen sind getrennt getestet (Erhaltung qualifiziert unter <= 0 UND = 0).
2. **Reservoir-Platz/-Zeile mit Gegenbuchung:** Externe Fluesse werden als eigene Spalte mit GEGENBUCHUNG modelliert (z. B. external::deposit: Reservoir -1, Asset +1). Dann bleibt die Invariante {Asset:1, Share:1, Reservoir:1} erhalten: externe Einzahlungen buchen gegen den Reservoir-Bestand. Ein NACKTER externer Zufluss ohne Gegenbuchung (Asset +1 ohne Reservoir-Eintrag) bricht JEDE Asset-Invariante — genau die unerlaubte Erzeugung. Tests: Erhaltung (mint/redeem), erlaubter Verlust (burn), unterlegte Erzeugung ohne Invariante (faucet -> []), Reservoir-Gegenbuchung haelt / nackte Spalte bricht.
3. **Bounds ehrlich:** bounded exact search (max_types/max_weight, Default 6/2) — darueber hinaus wird [] geliefert und ist KEIN Nichtexistenzbeweis. Fail-closed auch fuer externe Spalten-Schemata (ValueError).

**Beleg Modul B:** alle 36 Tests (20 v3/bestehende + 16 neue) lokal gruen gegen echtes Z3 (z3 5.5.0, Windows-Host-venv): 'python -m pytest tests/test_pkg162_petri_closure_contract.py' -> 36 passed in 2.66s. **VM2-Referenzlauf (29.12., §10.3):** shadow-vm2 (azureuser@135.222.208.253), '/srv/shadow/venvs/shadow/bin/python -m pytest test_pkg162_petri_closure_contract.py' -> 36 passed in 0.49s (z3 5.5.0) — der ehrliche Guard ist damit auf beiden Umgebungen gegen echtes Z3 belegt; SKIP-Pfad gilt weiterhin fuer Umgebungen OHNE z3 (nie ein Fake-Verdict). E2=0/E3=0/full_loop_accepted=false, kein Commit/Deploy/Produktivcode (unveraendert).
