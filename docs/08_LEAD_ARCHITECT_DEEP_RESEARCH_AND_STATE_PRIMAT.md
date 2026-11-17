# 08: LEAD ARCHITECT FORENSISCHE RECHERCHE & STATE-PRIMAT (OFFLINE-BACKUP)

> [!IMPORTANT]
> **Stand 15.11.2026 — Kanonische Bereinigung (Zero-Belobog & GCP shadow-511912)**
> Gemäß Master-Architekturplan v11.3 (`implementation_plan.md`) und `config/gcp-targets.json` gilt verbindlich:
> 1. **Zero-Belobog Doktrin:** Belobog ist vollständig stillgelegt und aus dem aktiven Verifikations- und Fuzzing-Betrieb entfernt (`wir nutzen belobog nicht mehr`). Die aktive Ausführung erfolgt exklusiv über **Movy v0.0.4 Sovereign Core** (20 Crates) sowie die **8 orthogonalen Verifikationsframeworks** (Sui Prover v1.5.3, Certora cvlm, Z3/cvc5 SMT Racer, Revela Decompiler, MoveScanner, Skry Datalog, Knowdit/ReX, PARALLAX sui-fork-real :9002/:9005). Etwaige historische Belobog-Logs, Benchmarks oder Patches dienen rein dokumentarischer Provenienz und sind als `[Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]` archiviert.
> 2. **Kanonisches GCP-Projekt:** Aktives Ziel- und Speicherprojekt ist ausschließlich **`shadow-511912`** (Buckets `shadow-511912-*`, BigQuery Dataset `shadow_asi_arch`, Cloud Spanner `ShadowUnifiedGraph`). Veraltete Referenzen auf `shadow-9cd16` / `shadow-9cd16-513712` wurden auf `shadow-511912` umgestellt.
> 3. **Verifikations- & Evidenzprimat:** Unbestätigte historische Schätzungen (z. B. 21/56 Top Zero-Days, pauschale USD/TVL-Zahlen) sind als historische Vorfilter-Kandidaten annotiert; nur die 12 Replay-verifizierten Mainnet-Befunde gelten als formell auditiert, jedes neue Finding erfordert das strikte 4-Stufen-Gate (`Gate A -> Gate B (>= 93,46%) -> Gate D -> Gate C (> $100)`).



**Datum:** 05.11.2026  
**Zweck:** Vollständige Dokumentation der Upstream-Quellcode-Befunde (GitHub MCP), der Behebung des Movy gRPC/GraphQL-Missverständnisses und der Umstellung von Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] auf den realen Onchain-State.

---

## 🧭 EINLEITUNG (ZWECK, KONTEXT & ZUSAMMENFASSUNG)

Dieses Dokument hält die forensische Upstream-Quellcode-Recherche (GitHub MCP) zu `BitsLabSec/movy` (Tonic HTTP/2 gRPC vs. GraphQL) und `abortfuzz/belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]` (Onchain-State-Hydrierung & kanonische Mainnet Shared-Object-IDs) fest.
Verknüpft mit der Master-Synthese in [`00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/`](./00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) und [`Shadow1/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md).

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `view_file` (StartLine/EndLine) in das gesuchte Kapitel:
>
> - **1. ZUSAMMENFASSUNG DER QUELLCODE-RECHERCHE (GITHUB MCP)** (Zeilen 28–39)
> - **2. KANONISCHE MAINNET SHARED-OBJECT IDS (STATE-PRIMAT)** (Zeilen 40–62)
> - **3. UMSETZUNGSBEFEHLE** (Zeilen 63–64)
>   - **Movy (mit Real State & Public gRPC):** (Zeilen 65–76)
>   - **Belobog [Historical Legacy Reference — Decommissioned unter Zero-Belobog]:** (Zeilen 77–92)
>   - **Formal Snapshot Download (40+ GB Offline RocksDB):** (Zeilen 93–103)

---

## 1. ZUSAMMENFASSUNG DER QUELLCODE-RECHERCHE (GITHUB MCP)

1. **`BitsLabSec/movy` (`crates/movy-sui/src/rpc/grpc.rs` & `database/graphql.rs`):**
   - Movy implementiert echtes gRPC über `tonic::transport::Channel` mit `LedgerServiceClient` und `StateServiceClient`.
   - Aufruf von Movy mit `-r http://127.0.0.1:9000` führte dazu, dass Tonic-gRPC fehlschlug, da Port 9000 (`sui_rpc_shim.py`) nur HTTP/1.1 JSON-RPC ist. Movy wich über `-g` auf MystenLabs' GraphQL aus.
   - Um echte Dynamic Fields und Child Objects zu laden, benötigt Movy die Übergabe von `--objects <OBJECT_IDS>`.
2. **`abortfuzz/belobog` (`crates/belobog/src/operations/fuzz.rs`) [Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]:**
> [!NOTE]
> Belobogs Onchain-Zustand wurde durch Movys native `CachedSnapshot` (`env.bin`, 184 MB) und `fuzz_meta.json` (649 MB) unter Movy v0.0.4 Sovereign Core vollständig ersetzt.
   - Im Modus `source --folder` nutzt Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] `ExecutionEnvironment::local_testing()`. Hier existieren KEINE realen Mainnet-Pools!
   - Im Modus `onchain -a <PKGS> -o <OBJECTS> -p -c 339738000` lädt Belobog alle historischen PTB-Objekte und speichert sie in der lokalen MDBX-Datenbank.

---

## 2. KANONISCHE MAINNET SHARED-OBJECT IDS (STATE-PRIMAT)

- **Cetus CLMM:**
  - SUI/USDC Pool: `0xc6faf3703b0e8ba9ed06b7851134bbbe7565eb35ff823fd78432baa4cbeaa12e`
  - GlobalConfig: `0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f`
  - Factory: `0x9e52df32c1c68f2f814b7e806bc402bf0270a6c0b968cd98df3252aeb3ff095d`
- **Scallop Protocol:**
  - Market: `0xa757975255146dc9686aa823b7838724a3bc677b8ee26017095abde8a307d929`
  - Version: `0x07871c4ba631a0e1aa0449942a2221e7d82531a0ea4c5208f7bb9c6566416ba3`
  - Registry: `0x16ab2a62884b256860c2331c19b0b14c33f443fbdb2711ab323985b9856ad09f`
- **Suilend:**
  - LendingMarket: `0x84030d326da0a7114b024479570172e19f72439a04a8b7dd5589178ad3be6192`
- **NAVI:**
  - Storage: `0xbb44f4a3be9e3166300499e159ab3e35a39626359eb368ff61be326f50519a4a`
- **DeepBook v3:**
  - Registry: `0x7f526b1263c4b91b43c948e2849b2cfca7437646845ca5271979e0a028491249`
  - Pool: `0xb429b64627b0c34538fc1008630045260170a4a8b7dd5589178ad3be61920000`
- **X-Oracle / Pyth:**
  - Pyth State: `0xd845e4d32a0c4f87a39397e55134606f36ebc60e3efc02909405d45d3765e94b`
  - Wormhole State: `0xaeab97f96cf9877fb28830150d3fb5f160f68467a8d5006df12d09980877beec`

---

## 3. UMSETZUNGSBEFEHLE

### Movy (mit Real State & Public gRPC):
```bash
/usr/local/bin/movy sui fuzz \
  --onchains 0x1eabed72...,0xefe8b36d... \
  --objects 0xc6faf370...,0xdaa46292...,0xa7579752...,0x84030d32... \
  --checkpoint 341905794 \
  --rpc https://fullnode.mainnet.sui.io:443 \
  -g -f \
  -o /mnt/disks/shadow-data/movy_runs/<target>/output_latest \
  --time-limit 86400
```

### Belobog [Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine] (Historischer Onchain State & PTB Harvester):
```bash
/usr/local/bin/movy sui fuzz [Hist: belobog fuzz dekommissioniert] \
  --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
  --output /mnt/disks/shadow-data/belobog_runs/onchain_<target> \
  --cache-db /dev/shm/belobog_cache_<target> \
  --rpc https://fullnode.mainnet.sui.io:443 \
  --debug-code-coverage 131072 \
  --debug-eval-metrics --debug-eval-metrics-cycles 10 \
  --time-limit 86400 \
  onchain \
  -a <PACKAGE_ID> \
  -o <OBJECT_IDS> \
  -p -c 339738000
```

### Formal Snapshot Download (40+ GB Offline RocksDB):
```bash
sui-tool download-formal-snapshot \
  --latest \
  --network mainnet \
  --genesis /mnt/disks/shadow-data/genesis.blob \
  --path /mnt/disks/shadow-data/sui_mainnet_latest_fork \
  --num-parallel-downloads 50 \
  --no-sign-request
```
