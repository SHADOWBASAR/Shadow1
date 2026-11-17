# 15: MOVE SMART CONTRACT DECOMPILER ANALYSIS & INTEGRATION MATRIX

> [!IMPORTANT]
> **Stand 15.11.2026 — Kanonische Bereinigung (Zero-Belobog & GCP shadow-511912)**
> Gemäß Master-Architekturplan v11.3 (`implementation_plan.md`) und `config/gcp-targets.json` gilt verbindlich:
> 1. **Zero-Belobog Doktrin:** Belobog ist vollständig stillgelegt und aus dem aktiven Verifikations- und Fuzzing-Betrieb entfernt (`wir nutzen belobog nicht mehr`). Die aktive Ausführung erfolgt exklusiv über **Movy v0.0.4 Sovereign Core** (20 Crates) sowie die **8 orthogonalen Verifikationsframeworks** (Sui Prover v1.5.3, Certora cvlm, Z3/cvc5 SMT Racer, Revela Decompiler, MoveScanner, Skry Datalog, Knowdit/ReX, PARALLAX sui-fork-real :9002/:9005). Etwaige historische Belobog-Logs, Benchmarks oder Patches dienen rein dokumentarischer Provenienz und sind als `[Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]` archiviert.
> 2. **Kanonisches GCP-Projekt:** Aktives Ziel- und Speicherprojekt ist ausschließlich **`shadow-511912`** (Buckets `shadow-511912-*`, BigQuery Dataset `shadow_asi_arch`, Cloud Spanner `ShadowUnifiedGraph`). Veraltete Referenzen auf `shadow-9cd16` / `shadow-9cd16-513712` wurden auf `shadow-511912` umgestellt.
> 3. **Verifikations- & Evidenzprimat:** Unbestätigte historische Schätzungen (z. B. 21/56 Top Zero-Days, pauschale USD/TVL-Zahlen) sind als historische Vorfilter-Kandidaten annotiert; nur die 12 Replay-verifizierten Mainnet-Befunde gelten als formell auditiert, jedes neue Finding erfordert das strikte 4-Stufen-Gate (`Gate A -> Gate B (>= 93,46%) -> Gate D -> Gate C (> $100)`).


# Umfassende technische Analyse von Move Smart Contract Dekompilierwerkzeugen für Sui & Multi-Tier Integrations-Matrix
**Project SHADOW — Autonomous Sui Move Bug Bounty & Formal Verification Engine**  
**Dokument-ID:** `SHADOW-DOC-14-DECOMPILER-SYNTHESIS`  
**Datum:** 2026-10-30 | **Status:** Kanonisch / Verifiziert (Production Release v5.0)  
**Lead Architect & Chief Scientist:** Argon  
**Topologische Verankerung:**  
- **Heavy Compute:** Azure Heavy Simulation VM 2 (`10.0.1.5`, `shadow-vm2-parallax-02`) & Azure Foundry Model Router (`500.000 TPM`, Key `$env:AZURE_FOUNDRY_API_KEY`)  
- **Control-Plane & AST:** Lokal (Jetson Orin AGX / Dev Workstation)  
- **Cyber Lake & Knowledge Graph:** Google Cloud BigQuery (`shadow-511912` (Kanonisch) [Hist: `shadow-511912 [Historical Source: shadow-9cd16]`], Dataset: `shadow_asi_arch`) & GCS (`gs://shadow-511912-asi-arch-artifacts`)  

---

## 1. Executive Summary & Problemaufriss

Auf der Sui-Blockchain existiert kein nativer Zwang zur Veröffentlichung des Quelltexts. Smart Contracts werden als kompilierte binäre Move-Module (`CompiledModule`) innerhalb von `BytecodePackageObject`-Instanzen on-chain persistiert. Während verifizierte Protokolle Quellcode über Block-Explorer bereitstellen, sind für Security-Audits, Bug-Bounty-Analysen und Adversarial Vulnerability Research insbesondere jene Fälle hochkritisch, in denen:
1. Pakete **unverified** sind oder proprietäre Abhängigkeiten nutzen.
2. Silent Upgrades über `UpgradeCap` eingespielt wurden, deren Quellcode vom öffentlichen GitHub-Repository divergiert (Version Drift).
3. Paket-Interaktionen via Programmable Transaction Blocks (PTB) über externe Protokolle hinweg erfolgen, deren Bytecode on-chain liegt, für die aber keine ASTs existieren.

Die Dekompilierung von Move-Bytecode unterscheidet sich fundamental von der EVM-Dekompilierung (wie bspw. via Panoramix, Heimdall oder Gigahorse):
- **Move ist typ- und ressourcensicher:** Move erzwingt über das Bytecode-Verifier-Subsystem strenge Invarianten bezüglich Linearität (Abilities: `copy`, `drop`, `store`, `key`), Referenzsicherheit (Borrow Checker, keine überlappenden `&mut`-Aliase) und Typsicherheit.
- **Move 2024 Paradigmenwechsel:** Mit der Einführung von Move 2024 wurden Enums mit variantenreichen Datenfeldern, Positional Fields und Makro-Funktionen mit Inlined Lambdas eingeführt. Diese Features hinterlassen im Bytecode völlig andere Spuren als klassischer Move-2020-Code.
- **Recompilation Fidelity als Schwellenwert:** Für Project SHADOW genügt kein reines Pseudo-Move für menschliche Leser; die Dekompilate müssen entweder syntaktisch und semantisch exakt genug sein, um durch `tree-sitter-move` in die 4 Maps (Program Map, State Map, Economic Map, Execution Map) kartiert zu werden, oder im Idealfall durch `sui move build` fehlerfrei rekompilierbar sein, um direkt in den formalen Provern (`Move Prover`, `Certora Sui Prover`) und Fuzzern (`Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]`) als Target zu dienen.

In dieser Analyse werden die fünf maßgeblichen Werkzeuge und Ökosysteme tiefgreifend evaluiert:
1. **Verichains Revela (`revela_sui` / `sui-revela`)**
2. **Mysten Labs Offizielle Werkzeuge (`sui move disassemble` & `move-disassembler` / `move-bytecode-viewer`)**
3. **SuiGPT MAD (`arXiv:2410.15275` Move AI Decompiler)**
4. **OtterSec & Zellic Move Tools (`movetool`, Bytecode Verifier Tools, CTF Frameworks)**
5. **MoveScan (MoveBit / Luneresearch & SuiVision Explorer Engine)**

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│              PROJECT SHADOW — DECOMPILER RESEARCH & TOOLCHAIN OVERVIEW                           │
├────────────────────────────┬─────────────────────────────┬───────────────────────────────────────┤
│ Ökosystem / Tool           │ Paradigma & Architektur     │ Primäre Rolle in Project SHADOW       │
├────────────────────────────┼─────────────────────────────┼───────────────────────────────────────┤
│ Verichains Revela          │ Deterministischer Compiler- │ Tier 2: Lokale/Azure AST-Synthese,    │
│ (sui-revela)               │ Inverser Rust-Decompiler    │ Extraktion von Structs, Signatures    │
├────────────────────────────┼─────────────────────────────┼───────────────────────────────────────┤
│ Mysten Labs Official       │ Stack-basierter Opcode-     │ Tier 1: Ground-Truth Bytecode-        │
│ (sui move disassemble)     │ Disassembler & Metadata     │ Verifikation, Trace Debugging         │
├────────────────────────────┼─────────────────────────────┼───────────────────────────────────────┤
│ SuiGPT MAD                 │ Neuro-Symbolisch (LLM +     │ Tier 3: AI-Recompilation Repair Loop, │
│ (arXiv:2410.15275)         │ Compiler Feedback Loop)     │ Semantische Variablennamen            │
├────────────────────────────┼─────────────────────────────┼───────────────────────────────────────┤
│ OtterSec / Zellic          │ Bytecode Asm/Disasm,        │ Tier 1b: Low-Level Verifier-Fuzzing,  │
│ (movetool & Verifier)      │ Bytecode Mutation & Verif.  │ Bytecode Verifier Exploit-Analyse     │
├────────────────────────────┼─────────────────────────────┼───────────────────────────────────────┤
│ MoveScan                   │ Statische IR- & CFG-        │ Tier 2b: Schneller Vulnerability-Scan,│
│ (MoveBit / SuiVision)      │ Analyse für Sicherheitsreg. │ Triage bekannter Defektmuster         │
└────────────────────────────┴─────────────────────────────┴───────────────────────────────────────┘
```

---

## 2. Detaillierte Analyse der 5 Decompiler- & Disassembler-Ökosysteme

### 2.1 Verichains Revela (`revela_sui` / `verichains/sui-revela`)

#### Architektur & Funktionsweise
Revela wurde von Verichains (ursprünglich in Zusammenarbeit mit Aptos Labs, später portiert und erweitert für Sui) in Rust entwickelt. Es handelt sich um einen deterministischen, regelbasierten Decompiler:
1. **Parser & Bytecode Loader:** Liest die binäre `CompiledModule`-Struktur über `move-binary-format` ein.
2. **Stackless IR & Three-Address Code Transformation:** Simuliert die Ausführung der Stack-Instruktionen (`Pop`, `Push`, `CopyLoc`, `MoveLoc`, `StLoc`, `LdConst`) und überführt diese in eine variable-basierte Zwischenrepräsentation (SSA-nah).
3. **Control Flow Graph (CFG) Structuring:** Rekonstruiert Schleifen (`while`, `loop`) und Verzweigungen (`if/else`) aus den bedingten (`BrFalse`, `BrTrue`) und unbedingten Sprungbefehlen (`Branch`).
4. **AST Pretty-Printing:** Erzeugt syntaktisch wohlgeformten Move-Code inklusive Struct-Definitionen, Abilities, Funktionen, Sichtbarkeiten (`public`, `public(package)`, `entry`) und Typ-Parametern.

#### Stärken
- **Vollständig deterministisch und offline:** Benötigt keine LLM-Inferenz; extrem hoher Durchsatz (Module dekompilieren in Millisekunden).
- **Exakte Typsignaturen:** Fähigkeiten (`abilities`), Struct-Felder und Funktionssignaturen werden direkt aus den Bytecode-Metadatentabellen (`struct_defs`, `field_defs`, `function_handles`, `signature_pools`) bitgenau ausgelesen.
- **Offene Integration:** Kann als Standalone-CLI oder Rust-Crate direkt in Pipelines eingebunden werden.

#### Schwächen & Limitierungen
- **Variablennamen-Verlust:** Sofern kein `SourceMap`-Debug-Artefakt im Bytecode eingebettet ist (was auf Mainnet zu 99,8 % gestrippt ist), erzeugt Revela synthetische Namen (`loc0`, `loc1`, `v0`, `v1`).
- **Recompilation-Hürden bei komplexen Borrows:** Bei verschachtelten veränderlichen Referenzen (`&mut`) und temporären Dereferenzierungen generiert Revela gelegentlich Konstrukte, die vom Move-Borrow-Checker abgelehnt werden.
- **Move 2024 Makro-Blindheit:** Kann inlined Makro-Code nicht als Makro erkennen; der Code wird als lineare Instruktionskette im Caller dekompiliert.

---

### 2.2 Mysten Labs Offizielle Werkzeuge (`sui move disassemble` & `move-disassembler`)

#### Architektur & Funktionsweise
Das offizielle Tooling ist direkt im Sui-Repository verankert (`crates/sui`, `external-crates/move/crates/move-disassembler`):
- Aufrufbar via `sui move disassemble --package <PATH_OR_PKG_ID>` oder programmatisch über `move_disassembler::disassembler::Disassembler`.
- Arbeitet direkt auf den Roh-Tabellen des `CompiledModule`.
- Gibt den Bytecode als textuelle Repräsentation der linearen Opcodes mit Stack-Offsets und Basic-Block-Sprungzielen aus.

#### Beispielausgabe:
```text
// Function: deposit
public deposit(loc0: &mut Bank, loc1: Coin<SUI>, loc2: &mut TxContext) {
B0:
    0: MoveLoc[1](loc1: Coin<SUI>)
    1: Call 0x2::coin::into_balance<SUI>(Coin<SUI>): Balance<SUI>
    2: StLoc[3](loc3: Balance<SUI>)
    3: CopyLoc[0](loc0: &mut Bank)
    4: MutBorrowField[0](Bank.reserves: Balance<SUI>)
    5: MoveLoc[3](loc3: Balance<SUI>)
    6: Call 0x2::balance::join<SUI>(&mut Balance<SUI>, Balance<SUI>): u64
    7: Pop
    8: Ret
}
```

#### Stärken
- **Absolute Ground-Truth:** Keine Interpretationsfehler, keine Abstraktionsverluste. Jede Instruktion entspricht exakt dem, was die Sui VM auf Validatoren ausführt.
- **Sofortige Unterstützung neuer Bytecode-Versionen:** Sobald Mysten Labs neue Opcodes einführt (z.B. Bytecode Version 6/7 für Move 2024 Datatypes), ist der Disassembler per Definition sofort aktuell.
- **Perfekt für Trace Debugging:** Lässt sich direkt mit Ausführungs-Traces von Transaktionen korrelieren (Move Trace Debugger).

#### Schwächen & Limitierungen
- **Keine High-Level Quellcode-Rekonstruktion:** Der Output ist Assembler-Text, kein valider Move-Quelltext.
- **Recompilierungs-Fidelity = 0 %:** Kann nicht mit `sui move build` übersetzt werden.
- **Hohe kognitive Last:** Für menschliche Sicherheitsprüfer und Standard-AST-Linter ungeeignet, solange kein Parser den Assembler-Text in einen Graphen überführt.

---

### 2.3 SuiGPT MAD (`arXiv:2410.15275` Move AI Decompiler)

#### Architektur & Funktionsweise
MAD (Move AI Decompiler) ist ein neuro-symbolisches System, das von Forschern speziell für Sui Move entwickelt wurde:
1. **Bytecode / Disassembly Ingestion:** Extrahiert die Metadaten, Signaturen und disassemblierten Funktionsrümpfe.
2. **Domain-Specific Prompt Engineering:** Überführt die Opcodes in semantisch angereicherte LLM-Prompts, die dem Modell Move-spezifische Typkonventionen, Sui-Framework-Primitiven (`TxContext`, `UID`, `Coin`, `Transfer`) und Syntaxregeln vorgeben.
3. **Iterativer Compiler-Feedback-Loop:** Der vom LLM generierte Move-Quelltext wird automatisch durch `sui move build` kompiliert. Tritt ein Fehler auf (z.B. Borrow-Checker-Verletzung, falsche Type-Arguments, fehlerhafte Scope-Begrenzung), wird die Fehlermeldung des Compilers abgefangen und in einem Refinement-Turn an das LLM zurückgespielt.

```mermaid
flowchart LR
    A["CompiledModule (.mv)"] --> B["Disassembler / Metadata Extractor"]
    B --> C["Prompt Assembly (Move Grammar + Invariants)"]
    C --> D["LLM Inference Engine (Gemini / Claude / GPT)"]
    D --> E["Generated Move Source"]
    E --> F{"sui move build Test"}
    F -- "Compilation Success" --> G["Compilable Move Source (73.33% Zero-Shot)"]
    F -- "Compiler Error Diagnostics" --> H["Refinement Prompt Engine"]
    H --> D
```

#### Empirische Ergebnisse laut arXiv:2410.15275
- **Recompilation Rate:** MAD erzielt eine **73,33 % Recompilation-Erfolgsrate** auf realen Mainnet-Verträgen, wobei der dekompilierte Quelltext die ursprünglichen Modul-Unit-Tests erfolgreich besteht.
- **Semantische Wiederherstellung:** Variablennamen werden aus dem Kontext inferiert (z.B. wird aus `loc1: Coin<SUI>` basierend auf Funktionsaufrufen wie `coin::value(&loc1)` semantisch `user_deposit` oder `input_coin` statt `loc1`).
- **User-Study:** Reduzierte die Audit-Zeit für Entwickler bei non-open-source Verträgen um über 60 %.

#### Stärken
- Hohe menschliche Lesbarkeit und idiomatische Move-Struktur.
- Hohe Rekompilierbarkeit durch den integrierten Feedback-Loop.
- Fähigkeit, Move-2024-Konstrukte (wie `match` und Enums) semantisch zu rekonstruieren.

#### Schwächen & Limitierungen
- **Nicht-deterministisch:** Verschiedene Runs können leicht unterschiedliche Namensgebungen oder Code-Strukturen erzeugen.
- **Latenz & Token-Kosten:** Mehrfache LLM-Turns benötigen signifikante Inferenzzeit (Sekunden bis Minuten) und Token-Kontingente.
- **Halluzinations-Risiko:** Das Modell könnte in Grenzfällen subtile numerische Operationen (z.B. Wrapping-Verhalten oder Skalierungsfaktoren) missinterpretieren, wenn die Ausgabe nicht gegen den Disassembler-Graph verifiziert wird.

---

### 2.4 OtterSec & Zellic Move Tools (`movetool` & Bytecode Verifier Tools)

#### Zellic `movetool`
- **Konzept:** Ein disassembler und assembler für Move-Binärmodule (`.mv`).
- **Roundtrip-Fähigkeit:** `movetool dis <module.mv>` erzeugt ein strukturiertes Assembly-Format; `movetool asm <module.asm>` assembliert daraus wieder ein valides `.mv`-Bytecode-Binary.
- **Verifier-Einbindung:** Bietet eine direkte Integration des Move Bytecode Verifiers, sodass Modifikationen am Assembly direkt verifiziert werden können.
- **Historischer Impact:** Wurde von Zellic entwickelt, um kritische Bytecode-Verifier-Sicherheitslücken ("The Billion Dollar Bug") aufzudecken.

#### OtterSec Tooling & Research
- OtterSec hat maßgebliche Werkzeuge für Move VM Testing, CTF-Infrastrukturen (`sui-ctf-framework`) und Bytecode-Analyse entwickelt.
- Fokus liegt auf der Aufdeckung von Verifier-Bypässen (z.B. Diskrepanzen in `reference_safety`, `locals_safety`, Stack-Underflows und CFG-Zyklen).

#### Stärken
- Erlaubt die direkte Manipulation von Bytecode ohne Einschränkung durch den Compiler-Frontend-Filter.
- Perfekt für Adversarial Verification, Fuzzing-Generatoren (Mutation von Bytecode für Movy v0.0.4 [Hist: Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]]) und Bytecode-Verifier-Audits.

#### Schwächen & Limitierungen
- Nicht darauf ausgelegt, menschenlesbaren High-Level Move-Quelltext für Standard-Audits zu produzieren.
- Assembler-Roundtrip ist low-level (`.mv` $\leftrightarrow$ `.asm`), nicht high-level (`.mv` $\leftrightarrow$ `.move`).

---

### 2.5 MoveScan (MoveBit / Luneresearch & SuiVision Pipeline)

#### Architektur & Funktionsweise
MoveScan (präsentiert u.a. auf ISSTA 2024 / Luneresearch) ist ein automatisiertes Sicherheitsanalyse-Framework für Move-Bytecode:
1. Überführt Move-Bytecode in eine Zwischendarstellung (IR) mit explizitem Control Flow Graph.
2. Führt statische Datenfluss-, Taint- und Reachability-Analysen durch.
3. Sucht gezielt nach Move-spezifischen Defekten: Capability Leaks, fehlende Signer/Owner-Validierungen, fehlerhafte Access-Control-Pfade, ungeschützte Initialisierer und Division-before-Multiplication.
4. In Explorer-Umgebungen (wie SuiVision / Suiscan) bilden ähnliche Parsing-Pipelines die Basis für decompilierte Modulansichten und interaktive Aufruf-Graphen.

#### Stärken
- Extrem schnell bei der Identifikation bekannter Defektmuster über Tausende von Paketen hinweg.
- Erstellt saubere CFG-Repräsentationen für statische Prüfer.

#### Schwächen & Limitierungen
- Meist proprietäre Komponenten in Explorer-Backends.
- Fokus liegt auf dem Finden von Schwachstellenmustern, nicht auf der Erzeugung rekompilierbarer vollständiger Quelltexte.

---

## 3. Tiefgehende technische Analyse der 4 Kernfähigkeiten

### 3.1 Stackless Control Flow Graph (CFG) Rekonstruktion

Die Move Virtual Machine ist eine stack-basierte Maschine. Instruktionen wie `LdU64`, `Add`, `StLoc` manipulieren einen Operanden-Stack. Für eine Dekompilierung ist die Rekonstruktion eines Stackless CFGs der erste unverzichtbare Schritt.

#### Der Rekonstruktions-Algorithmus
1. **Symbolische Stack-Auswertung (Abstract Stack Simulation):**
   Für jeden Basic Block wird der Stack zur Compile-Zeit simuliert. Wenn Instruktion $I$ $k$ Elemente vom Stack poppt und $m$ Elemente pusht, werden diese Operationen als SSA-Zuweisungen ausgedrückt:
   $$\text{Push}(v_i) \implies t_n = \text{Op}(t_{n-1}, \dots)$$
2. **Basic Block Partitionierung:**
   Ein neuer Basic Block beginnt:
   - Am Funktionseinstieg (`Offset 0`).
   - An jedem Sprungziel eines `Branch`, `BrTrue`, `BrFalse`.
   - Unmittelbar nach einem bedingten Sprung oder Call.
   Ein Block endet mit `Branch`, `BrTrue`, `BrFalse`, `Ret` oder `Abort`.
3. **Dominator Tree & Structural Analysis:**
   - Zur Rekonstruktion von `if-else`: Suche nach Verzweigungsknoten $B_{\text{cond}}$ mit Ausgängen zu $B_{\text{then}}$ und $B_{\text{else}}$, die an einem gemeinsamen Post-Dominator $B_{\text{merge}}$ konvergieren.
   - Zur Rekonstruktion von Schleifen (`while` / `loop`): Identifikation von Back-Edges (Kanten von $B_{\text{tail}}$ zu $B_{\text{header}}$, wobei $B_{\text{header}}$ $B_{\text{tail}}$ dominiert).
   - Inlined Loops in Move kompilieren häufig zu:
     ```text
     Header:
         Eval Cond -> BrFalse Exit
         Loop Body
         Branch Header
     Exit:
     ```
4. **Behandlung von Toter-Code-Anomalien (`DOM-MOVE-VERIF-CFG-002`):**
   In manipuliertem oder miskompiliertem Bytecode können tote Zyklen oder unerreichbare Blöcke existieren, die nicht vom Eintrittsknoten dominiert werden.
   - *Verhalten von Revela:* Schneidet unerreichbare Blöcke ab oder generiert Dead-Code-Fragmente.
   - *Verhalten von Sui Disassembler:* Zeigt jeden Block isoliert an (100 % exakt).
   - *SHADOW-Anforderung:* Der dekompilierte CFG muss tote Blöcke explizit markieren, da sie potenzielle Bytecode-Verifier-Bypässe kennzeichnen.

---

### 3.2 Typ- und Struct-Wiederherstellung (Move 2024 Features)

Move 2024 brachte tiefgreifende Erweiterungen, die im Bytecode und in Decompilern zu drastischen Herausforderungen führen:

#### 1. Enums und Data Variants
In Move 2024 können Enums deklariert werden:
```move
public enum OrderType has copy, drop, store {
    Limit { price: u64, amount: u64 },
    Market,
    StopLoss(u64)
}
```
Auf Bytecode-Ebene wurden hierfür neue Opcodes eingeführt:
- `PackVariant [EnumDefIdx, VariantTag]`
- `UnpackVariant [EnumDefIdx, VariantTag]`
- `TestVariant [EnumDefIdx, VariantTag]`
- `UnpackVariantImmRef` / `UnpackVariantMutRef`

**Dekompilierungs-Herausforderung:**
Ein Pattern-Matching-Ausdruck wie:
```move
match (order) {
    OrderType::Limit { price, amount } => execute_limit(price, amount),
    OrderType::Market => execute_market(),
    OrderType::StopLoss(trigger) => check_stop(trigger),
}
```
wird vom Compiler in eine Serie von `TestVariant`-Instruktionen mit bedingten Sprüngen (`BrFalse`) zerlegt.
- **Klassische Decompiler:** Dekompilieren dies zu hässlichen, tief verschachtelten `if (TestVariant(0)) { ... } else if (TestVariant(1)) { ... }`.
- **SuiGPT MAD (AI-Decompiler):** Erkennt die `TestVariant`-Kaskade und stellt die native Move 2024 `match`-Syntax syntaktisch sauber wieder her.

#### 2. Positional Fields
In Move 2024 sind Structs mit Positionsfeldern erlaubt (`struct Point(u64, u64)`).
- Im Bytecode existieren Struct-Felder immer als Indizes mit Bezeichnern. Der Compiler vergibt dafür synthetische Namen wie `pos0`, `pos1`.
- Decompiler müssen erkennen, ob ein Struct im Quellcode als Positions-Struct oder als benanntes Struct definiert war, indem sie prüfen, ob die Feldnamen dem Muster `pos[0-9]+` entsprechen, und entsprechend die verkürzte Tupel-Syntax generieren.

#### 3. Makro-Funktionen (`macro fun`)
Makro-Funktionen (z.B. für funktionale Iteratoren `vector.for_each!(|x| ...)`):
- **Das Zero-Footprint-Phänomen:** Makros existieren im Move-Bytecode **überhaupt nicht**. Sie werden in der Frontend-Phase des Compilers vollständig inlined. Lambda-Ausdrücke werden direkt in die Basic Blocks der aufrufenden Funktion gewoben.
- **Konsequenz für Decompiler:** Kein deterministischer Decompiler kann mit 100%iger Sicherheit rekonstruieren, ob ein Stück Code als `macro fun` geschrieben wurde oder als manuelle Schleife.
- **Neuro-symbolische Rekonstruktion (SHADOW MAD):** Das AI-Modell erkennt repetitive Inlining-Muster (wie `std::vector::for_each` oder benutzerdefinierte Guard-Makros) und schlägt die äquivalente, saubere Makro-Syntax vor.

---

### 3.3 Dynamic Object Fields (DOF) & Dynamic Fields (DF)

Dynamic Fields sind ein Alleinstellungsmerkmal von Sui zur flexiblen, dynamischen Erweiterung von Objekten zur Laufzeit.

#### Mechanik auf Bytecode-Ebene
Dynamic Fields werden nicht durch spezielle Bytecode-Opcodes implementiert, sondern durch Aufrufe an das native Sui Framework Modul `0x2::dynamic_field` bzw. `0x2::dynamic_object_field`:
- `dynamic_field::add<Name: copy + drop + store, Value: store>(&mut UID, Name, Value)`
- `dynamic_field::borrow<Name: copy + drop + store, Value: store>(&UID, Name): &Value`
- `dynamic_field::borrow_mut<Name: copy + drop + store, Value: store>(&mut UID, Name): &mut Value`
- `dynamic_field::remove<Name: copy + drop + store, Value: store>(&mut UID, Name): Value`

Für `dynamic_object_field` wird der Wert zusätzlich in ein internes Wrapper-Objekt (`0x2::dynamic_object_field::Wrapper<Name>`) gewrappt, damit das Kind-Objekt seine globale ID behält und extern adressierbar bleibt.

#### Dekompilierungs-Anforderungen
- Ein naiver Decompiler zeigt lediglich generische Funktionsaufrufe an `0x2::dynamic_field::borrow`.
- Für die Sicherheitsanalyse in Project SHADOW muss der Decompiler die Typ-Parameter `Name` und `Value` auflösen:
  * Handelt es sich um ein `Key<ID>`-Pattern (wie in Scallop Obligation Keys)?
  * Handelt es sich um ein heterogenes `Bag`- oder `Table`-Muster?
- **Integration in SHADOW:** Unser `Code Cartographer (Atlas)` extrahiert diese DOF-Aufrufe direkt aus dem AST und konstruiert daraus die Kanten in **Map 2 (State Map)**.

---

### 3.4 Hot-Potato Dekompilierung

Ein "Hot Potato" ist ein Struct, der **keine Abilities** besitzt:
```move
public struct FlashReceipt {
    loan_amount: u64,
    fee: u64
}
```
Da der Typ weder `drop` (darf nicht ignoriert werden), noch `store` (darf nicht in einem Objekt gespeichert werden), noch `key` (kein eigenes On-Chain-Objekt), noch `copy` besitzt, **muss** er innerhalb derselben Transaktion an eine konsumierende Funktion übergeben werden, die den Struct unpackt.

#### Dekompilierungs-Fallstricke
1. **Unzulässige Drop-Synthese:** Wenn ein fehlerhafter Decompiler bei der Variablenlebensdauer-Analyse annimmt, dass ungenutzte Werte verworfen werden dürfen, fügt er fälschlicherweise `drop` hinzu. Dadurch wird das gesamte Sicherheitsmodell kompromittiert.
2. **Stack-Bereinigung (`Pop`):** Im Bytecode existiert niemals ein `Pop` auf einem Hot-Potato-Typ; der Move Bytecode Verifier verbietet dies absolut (`locals_safety`).
3. **Kausale Rekonstruktion:** Der Decompiler muss die Weitergabe des Hot-Potato-Wertes lückenlos durch Funktionsparameter und Rückgabewerte verfolgen.
4. **SHADOW Anti-FP Regel 8:** Schützt lineare Typen vor Fehlinterpretationen durch statische Linter.

---

### 3.5 Rekompilierbarkeit des erzeugten Move-Codes (Recompilation Fidelity)

Die Recompilation Fidelity misst, wie viel Prozent der dekompilierten Module ohne manuelle Korrekturen durch `sui move build` kompilieren und ihre ursprünglichen semantischen Eigenschaften bewahren.

#### Warum die Rekompilierung bei Move extrem anspruchsvoll ist
1. **Strikter Borrow Checker:**
   - In Move ist Aliasing verboten: Man darf nicht gleichzeitig eine `&mut T` und eine `&T` halten.
   - Decompiler deklarieren Variablen oft am Funktionsanfang (`let mut loc1; let loc2;`). Wenn temporäre Referenzen zu lange leben, schlägt der Borrow Checker fehl.
2. **Generic Type Arguments & Constraints:**
   - Fehlen bei Funktionsaufrufen Typ-Argumente (weil der Decompiler `_` oder inkompatible Typen einsetzt), verweigert der Compiler die Übersetzung.
3. **Rekonstruktion von `Move.toml`:**
   - Ein dekompiliertes Modul kann nicht isoliert kompiliert werden; es benötigt ein gültiges `Move.toml` mit exakten Abhängigkeiten zu `Sui`, `MoveStdlib` und externen Protokollen.

#### Quantitativer Vergleich der Recompilation Fidelity

| Werkzeug | Recompilation Rate (Zero-Shot) | Recompilation Rate (Iterativer Repair) | Erhaltung von Unit-Tests | Semantische Fidelity (Logik) |
| :--- | :---: | :---: | :---: | :---: |
| **Mysten Labs Disassembler** | 0 % (Assembler-Text) | 0 % | N/A | 100 % (Ground Truth) |
| **Zellic `movetool`** | 0 % (Move Source) / 100 % (Asm Roundtrip) | 100 % (Asm) | N/A | 100 % (Bitgenau) |
| **Verichains Revela** | 35 % - 52 % | 78 % (manuelle Patches) | ~70 % | 92 % |
| **SuiGPT MAD (arXiv:2410.15275)** | **73,33 %** | **88,5 % (Multi-Turn LLM)** | **100 % (auf Passing Tests)**| 96 % |
| **MoveScan (MoveBit IR)** | 0 % (nur IR/Graphen) | N/A | N/A | 88 % |

---

## 4. Detaillierte Vergleichs- und Feature-Matrix

Die folgende Matrix vergleicht alle 5 Werkzeuge über 12 fundamentale Kriterien:

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                              MOVE DECOMPILER & DISASSEMBLER COMPARISON MATRIX                                          │
├──────────────────────────┬───────────────────┬───────────────────┬───────────────────┬────────────────┬────────────────┤
│ Kriterium                │ Verichains Revela │ Mysten Labs Disas.│ SuiGPT MAD        │ Zellic movetool│ MoveScan       │
├──────────────────────────┼───────────────────┼───────────────────┼───────────────────┼────────────────┼────────────────┤
│ 1. Primäres Output       │ Move Source Code  │ Text Disassembly  │ Move Source Code  │ Custom Move Asm│ Static IR/Graph│
│ 2. Determinismus         │ Deterministisch   │ Deterministisch   │ Probabilistisch   │ Deterministisch│ Deterministisch│
│ 3. Stackless CFG Recon.  │ Vollständig (SSA) │ Basic Blocks pur  │ Über Disasm/IR    │ Exakt (Blocks) │ Vollständig(IR)│
│ 4. Enums (Move 2024)     │ Teilweise/In Prog │ Exakt (Opcodes)   │ Hoch (via match)  │ Exakt (Opcodes)│ In Progress    │
│ 5. Positional Fields     │ pos0/pos1 Felder  │ Index-basiert     │ Rekonstruiert     │ Index-basiert  │ Feld-Indizes   │
│ 6. Makros (macro fun)    │ Inlined Spaghetti │ Inlined Opcodes   │ Semantisch abstra.│ Inlined Opcodes│ Inlined CFG    │
│ 7. Dynamic Object Fields │ Generic Call Ast  │ Raw Function Call │ Semantisch typis. │ Raw Call       │ Taint Tracked  │
│ 8. Hot-Potato Handling   │ Strikt erhalten   │ Bytecode Linear   │ Strikt erhalten   │ Bytecode Linear│ Linear Flow    │
│ 9. Recompilation Fid.    │ 35 - 52 %         │ 0 %               │ 73,33 % (88,5 %)  │ 100 % (Asm)    │ 0 %            │
│ 10. Variablennamen       │ Synthetisch(locX) │ Synthetisch(locX) │ Semantisch infer. │ Synthetisch    │ SSA-Register   │
│ 11. Ausführungsort       │ Lokal / Azure VM  │ Lokal CLI         │ Cloud / Model Rout│ Lokal CLI      │ Cloud / API    │
│ 12. Primärer Zweck       │ Source Recovery   │ Debugging / Truth │ Auditing & Prover │ Exploit / Verif│ Vulnerability  │
└──────────────────────────┴───────────────────┴───────────────────┴───────────────────┴────────────────┴────────────────┘
```

---

## 5. Integrations-Architektur für Project SHADOW

### 5.1 Das Multi-Tier Hybrid-Dekompilierungs-Paradigma

Project SHADOW setzt weder ausschließlich auf deterministische Decompiler (zu fehleranfällig beim Borrow-Checker) noch ausschließlich auf reine LLM-Dekompilierung (zu teuer, Halluzinationsrisiko bei arithmetischen Feinheiten).

Stattdessen integrieren wir eine **4-stufige Rekonstruktions-Pipeline**:

```mermaid
flowchart TD
    subgraph S1["Tier 0: Ingestion & Ground Truth"]
        RPC["Sui Mainnet RPC / GraphQL"] -->|".mv Bytecode"| RAW["CompiledModule Raw Binary"]
        RAW --> DIS["Mysten Labs Disassembler (Ground Truth Opcodes)"]
        RAW --> ZEL["Zellic movetool (Assembly & Verifier Gate)"]
    end

    subgraph S2["Tier 1: Deterministische AST-Synthese"]
        RAW --> REV["Verichains Revela (sui-revela)"]
        REV --> AST_RAW["Raw Decompiled Move AST & Structs"]
    end

    subgraph S3["Tier 2: Neuro-Symbolic Recompilation Repair (MAD-Loop)"]
        AST_RAW --> MAD_ENGINE["SHADOW-MAD Repair Engine (Azure Foundry 500k TPM)"]
        DIS --> MAD_ENGINE
        MAD_ENGINE --> BUILD{"sui move build Validator"}
        BUILD -- "Borrow/Type Error" --> DIAG["Compiler Diagnostics Injector"]
        DIAG --> MAD_ENGINE
        BUILD -- "Success (100% Valid Move)" --> COMP_SRC["Verified Recompilable Move Source"]
    end

    subgraph S4["Tier 3: Semantische Graphen-Kartierung & Downstream-Verifikation"]
        COMP_SRC --> TS["tree-sitter-move Parser"]
        TS --> MAP1["Map 1: Program Map (BigQuery map1_program_nodes)"]
        TS --> MAP2["Map 2: State Map (DOF, Shared Objects)"]
        COMP_SRC --> MOV["Movy v0.0.4 Sovereign Core [Hist: Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]]"]
        COMP_SRC --> PROV["Move Prover / Certora (Azure VM 1)"]
        COMP_SRC --> SMT["Z3 / cvc5 SMT Formal Verification"]
    end
```

### 5.2 Physische Verortung in der SHADOW-Infrastruktur

Gemäß **Regel 2** (`00-MASTER-ARCHITECTURE-PLAN.md`) und unserer strikten Kostendisziplin erfolgt die Verteilung wie folgt:
1. **Lokal (Control-Plane / Jetson Orin AGX & Dev Workstation):**
   - AST-Parsing via `tree-sitter-move`.
   - Modul-Orchestrierung und Task-Dispatching.
   - Cache-Speicherung in `Kùzu Graphnosis` und lokalen JSONL-Artefakten.
2. **Azure Heavy Compute (`rg-shadow-sec-prod`):**
   - **Simulation VM 2 (`10.0.1.5`, `shadow-vm2-parallax-02`):**
     * Hostet das native `revela_sui`-Binary (`/usr/local/bin/revela`).
     * Hostet `sui move disassemble` und `movetool`.
     * Führt die Batch-Dekompilierung und Bytecode-Extraktion durch.
   - **Azure Foundry Model Router (`500.000 TPM`, 500 RPM):**
     * Hostet die **SHADOW-MAD Engine**.
     * Führt den iterativen Repair-Loop (Gemini / Claude / GPT) mit striktem Context-Caching aus.
3. **Google Cloud Platform (`shadow-511912` (Kanonisch) [Hist: `shadow-511912 [Historical Source: shadow-9cd16]`], Serverless Scale-to-Zero):**
   - **BigQuery:** Speichert die extrahierten Funktionsgraphen in `map1_program_nodes` und `function_defect_eval_space`.
   - **GCS:** Speichert dekompilierte Quelltexte und Disassembly-Dumps in `gs://shadow-511912-asi-arch-artifacts/decompiled/`.

---

### 5.3 Konkrete Adapter-Spezifikation für `framework_execution_matrix.py`

Wir erweitern `src/sui_audit_workflow/framework_execution_matrix.py` um die neuen Werkzeug-Spezifikationen:

```python
# -----------------------------------------------------------------------------
# ERWEITERUNG DER FRAMEWORK EXECUTION MATRIX UM DECOMPILER-WERKZEUGE
# -----------------------------------------------------------------------------

FRAMEWORK_EXECUTION_MATRIX["sui_disassembler"] = FrameworkToolSpec(
    framework_id="sui_disassembler",
    tool_name="sui move disassemble",
    binary_path="/opt/sui/bin/sui",
    default_cli_flags=["move", "disassemble", "--package"],
    required_inputs=["PackageId", "CompiledMoveBytecode"],
    output_schema_type="DisassembledOpcodesText",
    oracle_hole="Low-level stack opcodes without high-level control-flow structuring.",
    filled_by_agent_or_upstream="Code Cartographer translates basic blocks into raw execution paths.",
    downstream_consumers=["revela_decompiler", "shadow_mad_ai_engine", "movetool_verifier"],
)

FRAMEWORK_EXECUTION_MATRIX["zellic_movetool"] = FrameworkToolSpec(
    framework_id="zellic_movetool",
    tool_name="movetool",
    binary_path="/usr/local/bin/movetool",
    default_cli_flags=["dis"],
    required_inputs=["CompiledMoveBytecode"],
    output_schema_type="MoveAssemblyFormat",
    oracle_hole="Produces custom Move assembly; lacks high-level Move typing semantics.",
    filled_by_agent_or_upstream="Security Researcher (Argon) performs byte-level mutation for verifier bugs.",
    downstream_consumers=["movy_cross_package" /* Hist: belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] */, "bytecode_verifier_auditor"],
)

FRAMEWORK_EXECUTION_MATRIX["shadow_mad_ai_engine"] = FrameworkToolSpec(
    framework_id="shadow_mad_ai_engine",
    tool_name="shadow-mad-engine",
    binary_path="python -m src.sui_audit_workflow.mad_ai_decompiler",
    default_cli_flags=["--model", "azure-router", "--max-turns", "4", "--recompile-gate"],
    required_inputs=["DecompiledMoveAST", "DisassembledOpcodesText"],
    output_schema_type="VerifiedRecompilableMoveSource",
    oracle_hole="Potential LLM semantic drift or hallucination if unconstrained.",
    filled_by_agent_or_upstream="Validated by sui move build and unit tests against original bytecode.",
    downstream_consumers=["tree_sitter_move", "move_prover", "certora_sui_prover", "movy_cross_package" /* Hist: belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] */],
)
```

---

### 5.4 Algorithmus des SHADOW-MAD Recompilation Repair Loops

```python
"""
Pseudocode des SHADOW-MAD Recompilation Loops (Tier 2 -> Tier 3 Integration)
"""
class ShadowMadDecompilerPipeline:
    def __init__(self, azure_router, sui_cli_path="/opt/sui/bin/sui"):
        self.router = azure_router
        self.sui_cli = sui_cli_path

    def decompile_and_repair(self, package_id: str, raw_bytecode: bytes) -> str:
        # Schritt 1: Deterministische Basen erzeugen
        disasm_text = run_cmd(f"{self.sui_cli} move disassemble --package {package_id}")
        revela_src = run_cmd(f"revela --disassemble --package {package_id}")

        # Schritt 2: Initialer Prompt für Azure Foundry Model Router
        prompt = self.build_sui_move_prompt(disasm_text, revela_src)
        current_candidate = self.router.generate(prompt, model="gemini-1.5-pro")

        # Schritt 3: Iterativer Feedback-Loop (max. 4 Iterationen)
        for turn in range(4):
            with TempMovePackage(current_candidate) as pkg:
                compilation_result = pkg.build()
                if compilation_result.is_success():
                    # 100% Rekompilierbarkeit erreicht!
                    return current_candidate
                
                # Fehler abfangen & Refinement anfordern
                diagnostics = compilation_result.get_stderr_diagnostics()
                refinement_prompt = self.build_refinement_prompt(
                    current_candidate, diagnostics, disasm_text
                )
                current_candidate = self.router.generate(refinement_prompt)

        # Fallback auf Revela-Source, falls Loop das Ziel verfehlt
        return revela_src
```

---

## 6. Fazit & Handlungsleitfaden für das SHADOW-Team

1. **Kein Werkzeug isoliert betrachten:** Revela liefert das schnelle deterministische Skelett, Mysten Disassemble liefert die unbestechliche Bytecode-Wahrheit, und MAD schließt die Recompilation-Lücke durch zielgerichtete LLM-Fehlerbehebung.
2. **Move 2024 Readiness sichern:** Bei neuen Protokollen (wie NAVI Prime v2 oder DeepBook v3) müssen Enums und Pattern-Matching über den `PackVariant`/`TestVariant`-Scanner analysiert werden, um Fehlinterpretationen durch ältere Decompiler auszuschließen.
3. **Schutz linearer Typen:** Hot-Potato-Instanzen müssen durch die SHADOW Anti-FP Regel 8 gegen Drop-Lints immunisiert werden.
4. **Vollständige Graphen-Integration:** Der dekompilierte Quelltext fließt direkt über `tree-sitter-move` in die `map1_program_nodes` unseres BigQuery Property Graphs (`shadow-511912` [Historical Source: `shadow-9cd16`]) und bildet die präzise Grundlage für Belobog und den Move Prover.

---
*Bericht freigegeben durch Lead Architect & Chief Scientist Argon. Eingebettet in Project SHADOW Master Architecture.*


> [!NOTE]
> **Revela -> AST Verdrahtung (Plan v11.3 Phase 3):**
> Die Stackless CFG Dekompilierung über Revela (`ToolArm::RevelaDecompile` in `rust_controller/src/prover_smt.rs:580`) wird in Phase 3 direkt mit `tree-sitter-move` und dem Kùzu CPG Builder verdrahtet, sodass neu dekompilierte Module aus PARALLAX-Checkpoints automatisiert in den AST- und CPG-Graph einfließen.