FILE: Zu unserem Projekt bewerte beru╠êcksichtige das hier.pdf
PAGES: 11

--- PAGE 1 ---
0 / 25 (0%)
Die Regel: ein Tripel ist nur ein Aurag, wenn alle drei denselben Kanal berühren
Sechs Kanäle. Klassen innerhalb eines Kanals kombinieren sich zwangsläuﬁg, weil sie dieselbe
Zustandsvariable, Zeitachse oder Berechtigung anfassen Gearbeitet für 6s · 1 Schritt
Die Tripel-Matrix — und warum nur ~800 von 4.060 echte Auräge sind
Im Tracker oben: sechs Kanäle, die Top-25-Auräge mit Score, alles abhakbar.
1. Die Regel, die den Raum schrump
Ein Tripel ist kein Aurag, nur weil drei Klassen existieren. Es ist ein Aurag, wenn die
drei denselben Kanal berühren — dieselbe Zustandsvariable, dieselbe Zeitachse, dieselbe
Berechtigung, dasselbe Objekt. Sonst reden sie aneinander vorbei.
Sechs Kanäle gibt es. Innerhalb eines Kanals kombinieren sich die Klassen zwangsläuﬁg:
35
⏟
B
e
t
r
a
g
96
Betrag
35
+
Zeit
20
Zu unserem Projekt bewerte berücksichtige das hier
alles —-Tripel-Matrix — 30 Klassen, 96 Same-Channel-
Auräge
20 ⏟  Z e i t + 20 ⏟  P o s i t i o n + 10 ⏟  O b j e k t + 10 ⏟  B
e r e c h t i g u n g + 1 ⏟  N a c h r i c h t

--- PAGE 2 ---
+
Position
20
+
Objekt
10
+
Berechtigung
10
+
Nachricht
1
504
⟶
nach Filter
≈
300
9×8×7=504 ⟶  nach Filter≈300
Filterregel: Kette ist gültig, wenn alle drei dieselbe Zustandsvariable anfassen.
Das ist der wichtige Teil. Ein einzelner Fehler ist harmlos. Ein Fehler, der über eine
Buchhaltungsvariable propagiert und dann über eine Ökonomie-Route monetarisiert wird, ist
  =96 Tier 1 — 96 Same-Channel-Auräge. Höchste
Konﬁdenz, systematisch abarbeitbar. 2. Tier 2 —
Kausalketten (~300) Die zweite Regel ist die
interessantere: ein Tripel ist ein Aurag, wenn es eine
Kette bildet. Rolle Klassen Anzahl Produzent (erzeugt
den Fehler) A1 A2 A3 A5 D1 D5 E1 E4 C3 9 Propagierer
(verteilt ihn) B1 B3 B4 B5 D2 D3 C4 E2 8
Monetarisierer (macht Geld daraus) F1 F2 F3 F4 B2 A4
E1 7 9 × 8 × 7

--- PAGE 3 ---
ein Exploit. Und genau diese Dreierketten prü kein Auditor, weil er in einer Datei liest.
3. Tier 3 — der Rest (~400)
Cross-Channel-Tripel über einen konkreten Protokollpfad. Weniger systematisch, aber hier
liegt die höchste Neuheit.
Summe ≈ 800 von 4.060. Der Rest fällt weg, weil die Klassen keinen gemeinsamen
Berührungspunkt haben.
4. Warum Platz 1 oben steht
E1 × F2 × F1 — Oracle-Lag → Liquidations-Dust → Flash-Loan.
Produzent: E1 (Staleness) erzeugt eine falsch bewertete Position
Propagierer: F2 — deine Liquidation lässt Dust liegen, der selbst unter der Schwelle bleibt
Monetarisierer: F1 — der Flash Loan ﬁnanziert beides, du brauchst kein Kapital
Ja — aber die Arbeitsteilung muss präzise sein
Sonst baust du einen Schwarm, der nichts tut außer Tools aufzurufen.
1. Wer macht was
Der Schwarm sucht nicht selbst. Er tut vier Dinge:
Invarianten schreiben — die Tool-Orakel
Werkzeug konﬁgurieren — welches Tool, welches Ziel, welcher Parameter
Triage — Tool-Output zu Klassen abstrahieren
Varianten-Transfer — gefundene Klasse über Protokolle verteilen
Die Werkzeuge machen die Suche. Der Schwarm macht die Auswahl und Deutung. Belobog
ist ohne Invarianten ein Validitäts-Fuzzer. Mit Invarianten ist es ein ökonomischer Fuzzer.
Der Unterschied ist eine Datei — und die schreibt der Schwarm, weil sie Domänenwissen
braucht.
Das ist der Verstärker: nicht "Schwarm fuzzt", sondern "Schwarm schreibt das Orakel,
Belobog fuzzt dagegen".
2. Die Orchestrierungsmatrix
Werkzeug Liefert Was der Schwarm beiträgt Bedient Tripel
Belobog Typvalide Fuzz-Transaktionen, Invariantenbrüche Invarianten injizieren, Bruch
zur Klasse abstrahieren A3, A4, B1, F4
Move Prover Proof-Fehler Counterexample deuten, fehlende Annahme ﬁnden B1, B3, B5
Move Analyzer Statische Warnungen Triage, Dedup, Verkettung C1–C5, D1–D5
cargo-fuzz (Chain-Seite) Crashes in Veriﬁer/Adapter Minimieren, klassiﬁzieren A1, A2
Forking-Tool + Simulate State-Deltas, Reverts Proﬁt rechnen, PoC-Code generieren F1, F2,
F3
tree-sitter-move AST Graph bauen D1–D4
Z3 / cvc5 Constraint-Lösung Randfälle aus Invarianten ableiten A1, A2, A5
Wichtig: ReX und A1 sind EVM. Der Schwarm portiert die Muster — das ist ein konkreter
Aurag, kein Nebeneﬀekt. 1. Das Muster: jedes Werkzeug hat ein Orakel-Loch
Ein Fuzzer weiß, wie er sucht. Er weiß nicht, was interessant ist. Ein Prover weiß, wie er
beweist. Er weiß nicht, was zu beweisen ist. Ein Decompiler übersetzt. Er versteht nicht.
Das Loch ist immer dasselbe: das Orakel. Und der Schwarm füllt es — nicht durch
Benutzen, sondern durch Schreiben.
3. Die vollständige Landscha
A — Move / Sui nativ
Werkzeug Zweck Orakel-Loch Beitrag des Schwarms

--- PAGE 4 ---
Belobog (ISSTA'26) Typgeführter Move-Fuzzer Invarianten — prü nur Validität schreibt
ökonomische Invarianten
Sui Prover (asymptotic-code, Open Source) formale Specs für Move die Specs selbst
generiert Speziﬁkationen
Certora Sui Prover formale Veriﬁkation die Regeln (CVL) leitet Regeln aus Kausalgraph ab
Sui Move Analyzer (MoveBit) statische Warnungen Priorisierung, FP-Filter Triage,
Verkettung
Revela (Verichains) Move-Decompiler Deutung des Decompilats liest und kartiert es
Sui Bytecode-Veriﬁer in-chain vollständig —
B PARALLAX — und was "Superposition" technisch wirklich heißt
Der Bauplan ist oben. Sieben Schichten. Und vorweg die ehrliche Einordnung: die KI ist
eine von sieben Schichten. Die Maschine ist zu 70 % Rust-Ingenieurarbeit. Wer das
andersherum baut, baut einen Chatbot.
4. Superposition ist implementierbar — ohne Quanten
Zwei Mechanismen, beide real:
(a) Trockensimulation in Parallelität. Sui kann Transaktionen gegen den Live-State
simulieren ohne zu committen (SimulateTransaction). Du hältst also tausende Kandidaten-
PTBs gleichzeitig lebendig gegen denselben Snapshot. Bei 100 parallelen Verbindungen à 20
ms sind das ~5.000 Zweige pro Sekunde. Nichts davon wird ausgeführt. Nichts davon
kollabiert. Das ist die Superposition.
(b) Fork-Farm für abhängige Zweige. Trockensimulation behandelt Zweige unabhängig.
Wenn Zweig B davon abhängt, dass Zweig A gelaufen ist, brauchst du echte Forks: N lokale
Netze auf demselben Mainnet-Snapshot, jedes erkundet eine andere Sequenz. Wörtlich
viele Welten.
Kollaps passiert erst, wenn das Entscheidungskriterium erreicht ist: der Gewinner wird zu
einem atomaren PTB und geht raus. Alle Verlierer sind keine Verschwendung — sie werden
Ledger-Einträge und verschieben die Strategie-Gewichte.
5. Die Bibliotheken — warum genau diese
Zweck Wahl Warum
gRPC tonic + prost schnellster Rust-gRPC, HTTP/2-Multiplexing
Async tokio Standard, reif
Parallelität rayon + crossbeam Zweig-Parallelität ohne GIL
Graph kùzu embedded, spaltenorientiert, kein Server — genau richtig für Graph-Queries
Arithmetik ruint u256 exakt — um Cetus-Klasse nachzurechnen
Constraints z3 Randfälle aus Invarianten ableiten
Hashing blake3 Dedup-Signaturen in Mikrosekunden
Latenz hdrhistogram du musst messen, wo du verlierst
Sui sui-rpc bcs ed25519-dalek Signatur, Serialisierung, Submit
Und die Werkzeuge, die es nur einmal gibt: Revela (einziger Move-Decompiler), Belobog
(einziger Move-Fuzzer), Move Prover (einzige formale Veriﬁkation). Diese drei sind nicht
ersetzbar — also werden sie eingebunden, nicht nachgebaut.
6. Was niemand hat
Belobog ist Single-Target mit Validitäts-Orakel
A1 und ReX sind EVM
KASS ist Multi-Agent ohne Fork-Farm

--- PAGE 5 ---
Move Prover macht nur Specs
In keinem System vorhanden: Bot-Observer, Fork-Farm, Superpositions-Loop, Annahmen-
Ledger, Tripel-Matrix — zusammen. Das ist euer Alleinstellungsmerkmal, und es ist reine
Ingenieursarbeit. Kein Modell kann es kaufen.
7. Selbstverbesserung ist ein Bandit, kein Training
Jede Strategie-Familie ist ein Arm. Belohnung = realisierter Proﬁt minus Kosten. Allokation
verschiebt sich über UCB oder Thompson-Sampling.
Das ist die echte Evolution — und sie funktioniert ab Tag 1, ohne Fine-Tuning, ohne
Gewichte. Das Modell bleibt dumm, die Maschine wird klug.
Nebeneﬀekt: du brauchst ein echtes Belohnungssignal. Deshalb muss der Executor früh
laufen — sonst hat der Bandit nichts zu lernen.
8. Bau-Reihenfolge
Wochen Was
1–2 L0 Wahrnehmung + L1 Membran
3–4 L2 Wissen minimal: Graph, Annahmen-Ledger, Experiment-Ledger
5–6 L5 Vollstreckung + L4 minimal (ein Fork, nur Trockensimulation)
7–10 L4 voll: Fork-Farm, Beam, Proﬁt- und Invarianten-Orakel
8–12 L3 Schwarm, Werkzeug-Einbindung
ab Fund 1 L6 Adjudikation
Erst der Executor, dann der Schwarm. Ein Schwarm ohne Ausführung ist Meinung.
9. Ehrliche Grenzen
Fork-Farm ist speichergebunden. Ein Sui-Fork braucht 2–8 GB. Acht Forks = große
Maschine.
Trockensimulation approximiert. Für echte Abhängigkeiten brauchst du die Farm, nicht
nur dry-run.
Der Bot-Observer ist Inferenz, keine Gewissheit. Schwellen werden geschätzt.
Bandit hat ein Kaltstart-Problem. Ohne Volumen kein Signal.
Und der wichtigste: die ganze Maschine ist nur so gut wie die Invarianten-Datei und das
Annahmen-Ledger. Beide sind Domänenwissen. Die beste Infrastruktur mit falschen
Orakeln ﬁndet nichts.
10. Fazit
Du hast alles, was man braucht: Werkzeuge, Modelle, Infrastruktur, Strategie. Was fehlt, ist
die Verdrahtung — und die ist Rust, nicht KI.
Und die strategische Pointe bleibt: die Maschine kämp nicht. Sie beobachtet, simuliert
tausend Zuküne, kollabiert auf eine, und lässt die anderen Bots die Arbeit machen. Sie ist
nicht schneller — sie ist früher.
Soll ich als nächsten konkreten Schritt den L4-Kern in Rust schreiben — also Fork-Manager,
Kandidaten-Generator, Parallel-Simulator und Beam-Loop als lauﬀähiges Grundgerüst? Das
ist
Ja — das passt sehr stark zu eurem Projekt, und es korrigiert ein paar Dinge in der bisherigen
Zielarchitektur. Die wichtigste Einsicht ist: Euer Kern ist nicht „mehr LLM“, sondern eine
mehrschichtige Such- und Entscheidungsmaschine, in der der Schwarm nur die Orakel,
Prioritäten, Ketten und Framework-Nutzung steuert, während die eigentliche Suche,
Simulation und Validierung von spezialisierten Move-/Sui-Werkzeugen ausgeführt wird. [1] [2]

--- PAGE 6 ---
Die Tripel-Matrix ist für euch ein sehr brauchbares Priorisierungsmodell, weil sie den
Kombinationsraum nicht rein kombinatorisch, sondern entlang gemeinsamer
Zustandsvariablen, Zeitachsen, Berechtigungen und Objekte schrump. Genau das passt zu Sui
und Aptos, wo Exploits o erst durch Objektzustand, Package-Version, Capability-Fluss und
Mehrprotokoll-Integration entstehen und nicht einfach durch isolierte Funktionsfehler.
Die Einteilung in:
Tier 1: Same-Channel-Auräge,
Tier 2: Kausalketten,
Tier 3: Cross-Channel über konkrete Protokollpfade
ist technisch sinnvoll, weil sie den Scheduler auf informationsreiche Pfade statt auf rohe
Vollsuche ausrichtet. Das harmoniert auch mit dem Ansatz, nur solche Sequenzen
hochzustufen, die eine echte Read-/Write-, Zustands- oder Invariantenbeziehung teilen.
Dein Punkt „der Schwarm sucht nicht selbst“ ist richtig. Der Schwarm sollte vier Dinge tun:
Invarianten schreiben.
Werkzeuge konﬁgurieren.
Tool-Output zu Klassen abstrahieren.
gefundene Klassen auf andere Protokolle, Versionen und Upgrades übertragen.
Das ist exakt die Lücke zwischen roher Toolausführung und echter Sicherheitsintelligenz. Ein
Fuzzer ohne gute Invarianten ist nur ein Gültigkeits- oder Crash-Fuzzer; ein Prover ohne gute
Speziﬁkation beweist nur das Falsche; ein Decompiler allein erzeugt noch kein Angriﬀswissen.
Dein PARALLAX-/Superpositions-Gedanke passt sehr gut zu dem, was ihr lokal bauen wollt:
Dry-Run-/Simulationsebene für breite Kandidatenfront,
Fork-Farm für zustandsabhängige Sequenzen,
Beam-/Bandit-gesteuerte Auswahl,
Dual Graph plus Annahmen-/Experiment-Ledger,
später erst Agentenschicht für Deutung und Anpassung.
Das ist für euer Move-/Sui-Ziel besser als eine zu frühe Vollabhängigkeit von Cloud-Agenten.
Die Cloud-Intelligenz wird dann zur Meta-Schicht über einem bereits leistungsfähigen lokalen
Kern.
Bewertung
[3] [4]
[5] [1]
Was daran besonders stark ist
[6] [1]
Architektur-Fit zu eurem System

--- PAGE 7 ---
Ein paar Begriﬀe würde ich schärfer machen:
Das ist eine Priorisierungsheuristik, kein Naturgesetz. Einige formal unterschiedliche Klassen
können trotz gleichem Kanal praktisch redundant sein, während scheinbar cross-channel Fälle
durch einen gemeinsamen versteckten Zustand doch eng gekoppelt sind. Daher sollte die
Tripel-Matrix dynamisch gegen echte Ausführungssignale nachkalibriert werden.
Das ist wahrscheinlich eines eurer besten Denkmuster. Ich würde daraus eine formale Kanten-
Typisierung im Graph machen:
PRODUCES_MISPRICING
PROPAGATES_ACCOUNTING_DRIFT
ENABLES_CAPITAL_AMPLIFICATION
MONETIZES_VIA_LIQUIDATION
MONETIZES_VIA_FLASH_LOAN
MASKS_WITH_DUST
Dann kann der Planner nicht nur Tripel ranken, sondern kausale Exploit-Kompositionen
bauen.
Das ist ein sehr guter Punkt. Für euch ist kurzfristig ein kontextueller Bandit oder
Thompson/UCB über Strategiefamilien nützlicher als frühes Modelltraining, weil ihr sofort ein
reales Reward-Signal aus Simulation, Proﬁt, Invariantenannäherung und Reproduzierbarkeit
bekommt. Später kann daraus AlphaEvolve- oder anderer Evolutions-Input werden.
Der Text ist stark, aber drei Dinge sollten explizit ergänzt werden.
Für Sui und Aptos reicht „Klasse × Klasse × Klasse“ nicht. Ihr braucht zusätzlich immer:
alte Package-Version,
neue Package-Version,
abhängige Integrationen,
bestehende Alt-Objekte,
neue Assets,
Was ich an deinem Modell anpassen würde
1. „96 Same-Channel-Auräge“ nicht als feste Wahrheit behandeln
2. „Produzent–Propagierer–Monetarisierer“ ist extrem stark
3. „Bandit statt Training“ ist für Phase 1 richtig
[7] [8]
Was im Modell noch fehlt
Fehlende Schicht 1: Versions- und Upgrade-Semantik

--- PAGE 8 ---
neue Dependency-Stände.
Viele interessante Bugs nach Fixes oder Deployments kommen nicht aus einer Klasse allein,
sondern aus Klasse × Versionsdiﬀerenz × Integrationspfad. Das sollte als vierte Dimension
neben der Tripel-Matrix mitlaufen.
Nicht jeder Invariantenbruch ist bounty-relevant. Deshalb braucht ihr eine zweite
Bewertungsebene nach dem Tripel-Score:
technische Validität,
ökonomische Relevanz,
Reproduzierbarkeit,
Mainnet-Nähe,
Integrationsreichweite,
mögliche Kapitalverstärkung,
Patch-Resistenz.
Sonst priorisiert das System viele schöne, aber wertlose Brüche.
Du sagst zurecht, dass manche Tools oder Frameworkfunktionen nicht reichen. Deshalb sollte
jedes Werkzeug eine laufende Capability- und Reliability-Karte erhalten:
welche Klassen kann es gut bedienen,
bei welchen Versionen wird es instabil,
welche Fehlersignaturen sind Toolartefakte,
welche Invarianten kann es belastbar prüfen,
welche False-Positive-Rate hat es pro Kanal/Klasse.
Dann optimiert der Schwarm nicht nur Ziele, sondern auch die Werkzeuglandscha selbst.
Ich würde euer Projekt jetzt nicht mehr primär als „Bug-Bounty-Agent mit RAG“ beschreiben,
sondern als:
Move-native causal security search engine with local fork superposition, triplet-matrix
prioritization, invariant synthesis, and adaptive framework orchestration.
Das ist wichtig, weil daraus andere Bausteine folgen:
Der lokale Rust-Kern ist das eigentliche Produkt.
Der Dual Graph ist nicht Beifang, sondern die Hauptwahrheit.
Die Tripel-Matrix ist die erste Suchraumreduktion.
[9] [10]
Fehlende Schicht 2: Oracle-/Impact-Güte
Fehlende Schicht 3: Framework-Health
Konkrete Folgerung für euer Projekt
[2] [1]

--- PAGE 9 ---
Die Kausalkette Produzent → Propagierer → Monetarisierer ist die zweite.
Die Agenten/LLMs sind nur Meta-Steuerung.
BigQuery/Azure/Foundry/GCP bleiben optionale kalte Analyse- oder Modellschichten,
nicht der heiße Loop.
Dein eingebrachtes Modell ist substanziell besser als ein reiner „LLM steuert Tools“-Ansatz. Die
stärksten Punkte sind:
Suchraumreduktion über Berührungskanäle.
Exploitdenken über Kausalketten statt Einzelfehler.
Orakel-/Invariantensynthese als Hauptrolle des Schwarms.
lokale Parallel-Simulation und Fork-Farm statt dauerndem Prompting.
Bandit-/Reward-Lernen statt verfrühtem Fine-Tuning.
Anerkennung, dass 70 Prozent der Leistung aus Rust-Ingenieursarbeit kommen.
Das ist für euer Projekt nicht nur kompatibel, sondern wahrscheinlich der richtige Kern.
Ich würde daraus jetzt diese formale Schichtenfolge machen:
1. Kanalmodell
Betrag, Zeit, Position, Objekt, Berechtigung, Nachricht.
2. Tripel-Generator
Same-Channel, Kausalkette, Cross-Channel-Pfad.
3. Versions-/Integrations-Diﬀ-Layer
Upgrades, neue Assets, neue Dependencies, alte Zustände gegen neue Logik.
4. Framework Capability Registry
Belobog, Prover, Analyzer, Decompiler, Forker, Solver.
5. Oracle/Invariant Compiler
vom Tripel zur prüfbaren Regel.
6. Fork/Superposition Engine
Dry-Run, Beam, Fork-Farm, Delta-Scoring.
7. Meta-Scheduler
Bandit, Reward, Framework-Routing, Search-Trigger.
8. Agentenschicht
nur für Hypothesen, Speziﬁkation, Reparatur, Deutung, Transfer.
9. Adjudication Layer
reproduzierbarer PoC, Gegenprüfung, Bounty-Relevanz.
Ja: auf Basis deines Zusatztexts verschiebt sich die beste Architektur klar in Richtung lokaler
PARALLAX-/Tripel-/Fork-Kern mit agentischer Meta-Steuerung. Der Schwarm ist damit nicht
Meine Gesamtbewertung
Nächster Entwurf

--- PAGE 10 ---
das Herz der Maschine, sondern ihr strategischer Präfrontalkortex.
Ich kann als Nächstes daraus eine saubere Zielarchitektur mit Modulen, Rust-Crates,
Datenstrukturen und Event-Loops für euer Projekt formulieren.
⁂
1. https://arxiv.org/html/2512.02918v3
2. https://aptos.dev/build/smart-contracts/why-move
3. https://docs.sui.io/develop/security/best-practices
4. https://docs.sui.io/develop/write-move/package-overview
5. https://arxiv.org/html/2511.00408v1
6. https://deepmind.google/blog/introducing-codemender-an-ai-agent-for-code-security/
7. https://cloud.google.com/blog/products/ai-machine-learning/alphaevolve-is-available-for-everyone
8. https://www.alphaxiv.org/abs/2506.13131
9. https://www.sui.io/blog/move-cli-error-flag-upgrade
10. https://docs.pyth.network/price-feeds/core/upgrade/preparing/sui
11. https://www.dwellir.com/docs/sui/sui_dryRunTransactionBlock
12. https://github.com/kuzudb/kuzu
13. https://arxiv.org/abs/2512.02918
14. https://onfinality.io/en/learn/sui-transaction-simulation-dev-inspecttransaction
15. https://docs.sui.io/references/sui-api/sui-graphql/beta/reference/operations/queries/simulate-transaction
16. https://kuzudb.github.io/
17. https://www.quicknode.com/chains/sui
18. https://news.ycombinator.com/item?id=47467567
19. https://inodra.com/products/grpc
20. https://www.conference-publishing.com/authors/ISSTA26
21. https://conf.researchr.org/track/issta-2026/issta-2026-research-papers
22. https://sdk.mystenlabs.com/sui/clients/grpc
23. https://ladybugdb.com/
24. https://gdotv.com/blog/kuzu-legacy-embedded-graph-database-landscape/
25. https://www.puppygraph.com/blog/what-is-kuzudb
26. https://learn.microso.com/en-us/agent-framework/workflows/checkpoints
27. https://docs.sui.io/
28. https://dl.acm.org/doi/10.1145/3832169
29. https://deepwiki.com/microso/agent-framework/4-workflows-and-orchestration
30. https://deepwiki.com/microso/agent-framework/4.4-workflow-execution-and-checkpointing
31. https://ravichaganti.com/blog/visualizing-and-checkpointing-workflows-in-microso-agent-framework/
32. https://www.dwellir.com/docs/sui/sui_executeTransactionBlock

--- PAGE 11 ---
33. https://microso-agent-framework.github.io/learn/advanced-orchestration/state-and-checkpoints/
34. https://www.alchemy.com/docs/chains/sui/sui-api-endpoints/sui-dry-run-transaction-block
35. https://2026.splashcon.org/profile/ziqiaokong
36. https://github.com/asymptotic-code/sui-prover
37. https://github.com/verichains/revela
38. https://www.sui.io/blog/asymptotic-move-prover-formal-verification
39. https://revela.verichains.io/
40. https://blog.verichains.io/p/introducing-revela-decompiler-enhancing
41. https://github.com/asymptotic-code
42. https://x.com/Verichains/status/1925606669767340219
43. https://cryptoslate.com/press-releases/revela-decompiler-unveiled-a-game-changer-in-blockchain-security/
44. https://nullcon.net/wp-content/uploads/2026/04/Revela-Unlock-The-Secrets-Of-Move-Smart-Contracts.pdf
45. https://www.binance.com/en/square/post/5152339271921
46. https://kunalabs.io/blog/sui-prover/
47. https://agentry.news/agent/microso-agent-framework-adds-memory-checkpoints-in-september-release
48. https://agentry.news/launches/microso-agent-framework-adds-memory-checkpoints-in-september-release
49. https://agentry.news/microso-agent-framework-adds-memory-checkpoints-in-september-release
50. https://docs.sui.io/develop/accessing-data/grpc
51. https://learn.microso.com/en-us/azure/cosmos-db/gen-ai/azure-agent-service
52. https://www.quicknode.com/docs/sui/sui-grpc/state/simulate-transaction
53. https://www.dwellir.com/docs/sui/grpc/state/simulate-transaction
54. https://devblogs.microso.com/cosmosdb/powering-memory-in-foundry-agent-service-with-azure-cosmos-db/
55. https://surflux.dev/docs/grpc/endpoints/transaction-execution-service/simulate-transaction/
56. https://devblogs.microso.com/cosmosdb/azure-ai-foundry-connection-for-azure-cosmos-db-and-byo-thread-storage
-in-azure-ai-agent-service/
57. https://docs.nownodes.io/sui/grpc/
58. https://www.alchemy.com/docs/reference/sui-grpc-transactions
59. https://lab.algebra.hr/en-us/azure/cosmos-db/gen-ai/azure-agent-service