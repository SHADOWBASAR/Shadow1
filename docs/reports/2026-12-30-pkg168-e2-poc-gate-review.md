# PKG168 – E2-PoC-Gate-Review (T3 checked_shlw Control)

- **Task-ID:** PKG168-E2-POC-GATE-REVIEW
- **Agent:** shadow-evidence-reviewer (unabhängige Prüfung), Requester: shadow-coordinator
- **Datum:** 2026-12-30 (UTC) · **Modus:** strikt read-only, kein Commit/Push, keine Mainnet-TX
- **Ziel:** VM2 `azureuser@20.84.49.17` (shadow-vm2), Worktree `C:/Users/User/Desktop/Shadow1-openclaw-wt` @ `0625aec3`

## 1. Urteil (exakt)

| Feld | Wert |
|---|---|
| **E2 eligible** | **no** |
| **E3** | **no** |
| **bounty_ready** | **no** |
| **E2-Gate-Bedingungen** | `has_disjoint_second`: nicht gesetzt/belegt · `p_bounty>=0.9346`: kein Score emittiert · `non_vacuous`: false |

**Kurzfazit:** Der geprüfte T3-PoC ist **reine Infrastruktur-/Kalibrierungsevidenz**. Der „checked_shlw“-Control ist ein **semantisches No-Op** (Mask `2^192-1` ≙ Original-Bound `1<<192`); es existiert **kein echter Verhaltens-Differential**. Beide geforderten Gate-Bedingungen fehlen, und die formale Zeugenaussage ist nicht bindend bzw. wird vom Repo-eigenen Non-Vacuity-Gate fail-closed abgelehnt.

## 2. Selbst verifizierte Artefakte (SHA-256)

| Artefakt (VM2) | SHA-256 |
|---|---|
| `/srv/shadow/prod/ipc/parallax_9006_patch_attestation.json` | `d51bfe8944b0cdb0180bcef77dc770c96f6c4dbcfa6e0b03f17d86694306f059` |
| `/srv/shadow/prod/ipc/patched_controls/calibration_checked_shlw/manifest.json` | `7c65d3c782108e92e8fb60b62d7aa918e1f9e4bb2ea5273a49cb60fddb6534d4` |
| `.../pkg165-t3-verifiers-20261230/patched_control/upgrade-9006-fixed.log` | `f39ca21a1d4a8a1fce282974d0d294c4c3db9598d691b98715c9ac315bdab4b9` |
| `.../patched_control/call-9002-shlw-fixed.log` | `6fd1ed8d2798f4091d81636e7f09543e93de3728659b78262f9a69e65e711625` |
| `.../patched_control/call-9006-shlw-fixed.log` | `e2a81fd1ce5dbba1e67b51109d4caa50712e9fcec3836f738d13da26bca407ff` |
| `.../patched_control/prover-poc2.json` | `c2522f57a7b4a0d0219080d6d0a6f00878b7f49667d492327fc76b8e06329b3d` |
| `.../im-control-spec/sources/checked_shlw_poc_spec.move` | `f025693ab7cf34cee10bb0d1d4d11bbbea7f9833b534dc69ea7be6012ff2f592` |
| `.../patched_control/{im-control-spec,integer-mate-control}/sources/math_u256.move` | `aa28747319b5b094f1a113cec789d4fe393c25f7eb11053389f1157af1fc5268` |
| `integer-mate-control/` (gebautes gepatchtes Control-Paket) | vorhanden (Verzeichnis) |

Hinweis: `manifest.artifact_identity = sha256:64469f6b...` entspricht **nicht** der Datei-SHA256 des Manifests (`7c65d3c7...`) – die Identität ist also keine Hash-der-Manifestdatei.

## 3. TX-/Replay-Bindung

- **Upgrade (:9006):** TX `HEnK3KzaN6u12Ny7bUnGAjviPDVEbFgipTARRBDpGRXE`, Status **Success**, Epoch 1302, Paket **v7 → v8**, publiziert `0xd5ff9091…7062`; Ziel-Paket `0xdfaadf86…a778`; UpgradeCap `0x8b5a4ead…7449`; Modul `math_u256` enthalten.
- **:9002-Call (unpatched):** TX `6NtAx5eQGkeCsFeCFhsrR7sCtBc7fAXQsa2u7bB4khEz`, Status **Success**, `0xdfaadf86::math_u256::checked_shlw(2^128)`.
- **:9006-Call (patched):** ausgeführt, Effekte `success=true`, aber Client-seitig `CheckpointTimeout` (grpc-status 0; `sui-fork/1.85.2-e36218779b8c`).
- **Befund:** TX-/Replay-Digests sind reproduzierbar gebunden. Die Logs enthalten **keine Rückgabewerte** → die behauptete Rejection-Semantik ist aus den Logs **nicht belegt**.

## 4. Zwei „unabhängige“ Zeugen

| | Familie | Artefakt | Stellt den behaupteten Differential her? |
|---|---|---|---|
| Zeuge 1 | PARALLAX Fork-Execution / gekoppeltes Replay (Move-VM) | `call-9002/9006-shlw-fixed.log` + Live-Attestation | **Nein** – bei n=2^128 akzeptieren **beide** Forks |
| Zeuge 2 | sui-prover 1.5.3 + Boogie 3.5.8.0 + Z3 4.13.4 | `prover-poc2.json` (4/4 VERIFIED, exit 0) | **Nein** – Spec widerspricht dem Code; Provenance nicht akzeptiert |

**Wirklich unabhängig?** Nein. Beide leiten aus **derselben Quelle** (`math_u256.move`) ab; es fehlt eine zweite unabhängige **Solver-Familie** mit gemeinsamer `formula_sha256`.

## 5. Patched-Semantik – der zentrale Befund

**Original** (`cfc07a2d…`, Repo-Kopie):
```move
public fun checked_shlw(n: u256): (u256, bool) {
    let bound = 1 << 192;
    if (n >= bound) { (0, true) } else { ((n << 64), false) }
}
```

**Gepatcht** (`aa287473…`, Control + im-control-spec):
```move
public fun checked_shlw(n: u256): (u256, bool) {
    // PKG90/PKG132 CALIBRATION control patch: stricter mask (2^128-1)
    let mask: u256 = 0xffffffffffffffffffffffffffffffffffffffffffffffff; // = 2^192-1
    if (n > mask) { (0, true) } else { ((n << 64), false) }
}
```

- `n >= 2^192` ⟺ `n > 2^192-1` → **beide Funktionen sind für alle n äquivalent**. Der Patch ist ein **semantisches No-Op**.
- Der Kommentar „stricter mask (2^128-1)“ ist **falsch**; die Maske hat 48 Hex-Stellen = **192 Bit**.
- Bei **n = 2^128** wird **nicht** rejected (2^128 < 2^192-1). Die Report-Behauptung „patched rejects n=2^128“ ist **widerlegt**.

## 6. Gate-Bedingungen (Repo)

- `rust_controller::main.rs::is_sql_e2_ready` verlangt: `has_disjoint_second == true` **und** `non_vacuous == true` **und** `p_bounty_score >= 0.9346` (Referenz 243/260 = 0.9346153846…) **und** ausgeführtes Patched-Control.
- **has_disjoint_second:** nicht gesetzt/nicht belegt.
- **non_vacuous:** `is_non_vacuous_verified_execution` akzeptiert nur `spec_provenance ∈ {TARGET_BOUND_COMPANION_SPEC, BYTECODE_GROUNDED_SMT2}`; dieser PoC liefert **`REAL_MOVE2024_SPEC`** → fail-closed (`non_vacuous=false`).
- **p_bounty:** kein `p_bounty_score` für diesen Kandidaten emittiert; im Repo als unkalibriert markiert.

## 7. Echter Schwachstellenfund vs. Infrastruktur

**Infrastruktur-/Kalibrierungsevidenz.** Target `calibration_checked_shlw`, Schema `pkg90_patched_control_v1`, Kommentar „PKG90/PKG132 CALIBRATION control patch“. Der Control ist semantisch ein No-Op; es liegt **kein realer Schwachstellenfund** in einem deployten Protokoll vor. Die Producer-Artefakte bestätigen dies selbst: Attestation `e2_gate_eligible=false`; `prover-poc2.json` `e2_accepted=false`, `e3_accepted=false`, `evidence_tier=E1`, `E2=[]`, `E3=0`.

## 8. Kritische Befunde

1. Gepatchter Control ist **semantisch identisch** zum Original (Mask 2^192-1 ≙ Bound 1<<192).
2. Behaupteter Differential (**rejects n=2^128**) ist **falsch**.
3. Formale Spec-Schranke (**2^96-1**) widerspricht der Control-Mask (**2^192-1**); prover meldet dennoch 4/4 VERIFIED → **Beweis nicht bindend** (Vacuity-/Soundness-Bedenken).
4. Repo-Gate lehnt `REAL_MOVE2024_SPEC` als non-vacuous ab.
5. Manifest-Diff umfasst ~100+ Dependency-Dateien (alle MoveStdlib/Sui) → Digest-Divergenz ist **toolchain-/build-getrieben**, nicht durch die Einzeilen-Änderung.
6. Call-Logs ohne Rückgabewerte → Zeuge 1 nicht direkt belegt.

## 9. Fehlende Bedingungen (E2/E3)

- `has_disjoint_second == true`
- `non_vacuous == true`
- `p_bounty_score >= 0.9346`
- `formula_sha256` zweier disjunkter Solver-Familien
- echter, reproduzierbarer Verhaltens-Differential des Patches
- (E3) `dual_tool_confirmation` + PARALLAX-Netto-Extraktion > $100 + bestandene Negativkontrolle; `mainnet_transaction_count=0`

## 10. Verträge & Selbstcheck

- **Mainnet:** 0 Mainnet-TX (`mainnet_transaction_count=0`, `execution_scope=local_grpc_get_object_only`).
- **Read-only:** keine Source-/DB-/Service-/Credential-Änderung; kein Commit/Push; F-27/F-28 unberührt.
- **Ehrliche Grenzen:** keine eigene Prover-Ausführung (wäre schreibend); Vacuity-Befund abgeleitet aus Spec-Code-Widerspruch + Repo-Gate; Rückgabewerte der Calls nicht verfügbar.
