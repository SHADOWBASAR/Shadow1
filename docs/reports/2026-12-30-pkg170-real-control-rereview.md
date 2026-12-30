# PKG170 – Erneute Read-only-Gate-Review des T3-Rebuilds (reale 2^128-1 Maske)

- **Task-ID:** PKG170-REAL-CONTROL-REREVIEW
- **Agent:** shadow-evidence-reviewer (unabhängige Prüfung), Requester: shadow-coordinator
- **Datum:** 2026-12-30 (UTC) · **Modus:** strikt read-only, kein Commit/Push, keine Mainnet-TX
- **Ziel:** VM2 `azureuser@20.84.49.17` (shadow-vm2), Run `pkg165-t3-verifiers-20261230/patched_control`

## 1. Urteil (exakt)

| Feld | Wert |
|---|---|
| **E2 eligible** | **no** |
| **E3** | **no** |
| **bounty_ready** | **no** |
| **Gate-Felder** | `has_disjoint_second`: nicht gesetzt · `non_vacuous`: nicht bestätigt · `p_bounty>=0.9346`: nicht berechnet |

**Kurzfazit:** Der Rebuild **behebt den PKG168-No-Op**: der Differential ist jetzt **real** (aus tatsächlich ausgelesenen Events), die Maske ist **exakt 2^128-1**, das **v9-Upgrade** ist echt, und die **Vacuity der Move-Spec-Route ist per Negativtest ehrlich dokumentiert**. Es bleibt dennoch **Kalibrierungs-Infrastruktur** (synthetischer Control, kein realer Fund), und die E2-Gate-Bedingungen sind **nicht belegt**.

## 2. Selbst verifizierte Artefakte (SHA-256)

| Artefakt (VM2) | SHA-256 |
|---|---|
| `/srv/shadow/prod/ipc/pkg165_t3_target_bound_poc.json` | `a08ab2abdc3042a47b9baee4ee89e271e0d449aac76f1f7ac23e9117aad81ef1` |
| `/srv/shadow/prod/ipc/parallax_9006_patch_attestation.json` | `359f19ec147e4771d59e85bfee6f72624caa48b3d71b7fba02ccff41d8003364` |
| `.../patched_control/upgrade-9006-v9b.log` | `e27596719ae174f262c8968f671844b68037399c16d73adb2870a4caa90ab747` |
| `.../patched_control/probe-call-9002.log` | `ea918f4ea43d032e951c50051f416e0694444ecd94ebaa5379afd5f3ec35bd57` |
| `.../patched_control/probe-call-9006-fixed.log` | `f8f9d3c33a8155e4974400d77fda494f959441d2b0da1055784db8506b234d19` |
| `.../patched_control/prover-neg.json` | `fc25480d620df536b9daf4be41b46641a9b2ba2b1952d2fd1ad673d791572143` |
| `.../im-control-real/sources/math_u256.move` | `6544e456573139821daf87154a5467de638c1e3eb3ddaf08b3e617aaca912cdc` |
| `/dev/shm/.../pkg165_t3_target_bound_divergence.smt2` | `de7aa582fca17e5bbea248ea008d1974d51b08e860997c4695968254ff1fb679` |

## 3. Maske (exakt)

```move
let mask: u256 = 340282366920938463463374607431768211455; // = 2^128 - 1
if (n > mask) { (0, true) } else { ((n << 64), false) }
```
- `mask = 340282366920938463463374607431768211455 = 2^128-1` ✓ (**exakt**)
- Original-Bound `= 6277101735386680763835789423207666416102355444464034512896 = 2^192` (`1 << 192`)
- **Behoben:** früherer 2^192-1-No-Op → jetzt echte Verschärfung.

## 4. v9-Upgrade

- TX `Bxb55ALoabNRpV4KgQ3MCKvduXNZkhzBjBhUP2bEL82B`, **Status Success**, Epoch 1302, Paket **v9** `0xed59b371104c77384e6dd97db0aeabe7e0c6e7987f0f230a003ea07d489fd517`, Module inkl. `math_u256`, Cap `634079783 -> 634079788`.
- Attestation: `PROVEN_DISTINCT_BYTECODE`, `e2_gate_eligible=false`, `mainnet_transaction_count=0`.
- Digests: `digest_9002_v7 = 7d74f25a…` != `digest_9006_v9 = 9797905d…` (distinct).

## 5. Differential – real ausgelesene Events

| | unpatched :9002 (v7) | patched :9006 (v9) |
|---|---|---|
| Call | `probe::probe_checked_shlw(2^128)` | `probe::probe_checked_shlw(2^128)` |
| Probe-Pkg | `0x33022092…e560` | `0x980f94ec…6b2c` |
| TX | `4oTCJbXkwquReZfDCmXSroDduqWfRzg94msPWM6kR9gf` (Success) | n/a (Client-CheckpointTimeout; effects+events in Response) |
| Event `ShlwResult` | `{rejected:false, value:6277101735386680763835789423207666416102355444464034512896}` | `{rejected:true, value:"0"}` |

→ **BELEGT:** `checked_shlw(2^128)` liefert unpatched `(2^192, false)`, patched `(0, true)`.

## 6. SMT2-Companion (selbst mit cvc5/z3/bitwuzla ausgeführt)

- Datei: `pkg165_t3_target_bound_divergence.smt2` (QF_BV, n:256), Maske `2^128-1`, Bound `2^192`, Assertion `(bvugt n mask) AND (bvult n bound_orig)`.
- **Selbst reproduziert:** cvc5 1.4.2 -> **sat**; z3 4.13.4 -> **sat** (Modell `n = 2^191`); bitwuzla 0.11.1 -> **sat**.
- **Grenze:** Der Companion prüft nur die **Nicht-Leerheit** des Bereichs `(2^128-1, 2^192)` — eine **triviale** arithmetische Aussage, **kein** Bytecode-Semantik-Beweis.

## 7. Vacuity-Negativtest (bestätigt)

Dieselbe Spec `target_bound_rejects_above_mask` (`n <= 2^128-1 OR rejected`) wurde **gegen das Original-Paket** (`math_u256` = `cfc07a2d…`, bound 2^192) verifiziert -> **VERIFIED (exit 0, 0 counterexamples)** trotz falscher Aussage für `n ∈ (2^128-1, 2^192)`. Ebenso gegen das gepatchte Paket (`6544e456…`).
→ **Bestätigt:** Die Move-Spec-`_Check`-Route (`--skip-fun-no-abort`) ist für boolesche Theoreme **vacuous/nicht bindend**. Der Producer dokumentiert das ehrlich und nutzt stattdessen den direkten SMT-Companion.

## 8. Gate-Felder

- **has_disjoint_second:** nicht gesetzt (Producer `null`). Mechanisch zwei Familien (Move-VM vs direct-SMT), aber die 2. Familie ist ein trivialer Range-Check → **nicht erfüllt**.
- **non_vacuous:** nicht bestätigt; Move-Spec-Route vacuous, SMT-Companion trivial → **nicht erfüllt**.
- **p_bounty_score >= 0.9346:** `null` (nicht berechnet) → **nicht erfüllt**.
- **patched_control_executed:** **true** (v9-Upgrade + Event-Readback).

## 9. Echter Fund vs. Kalibrierung

**Weiterhin Kalibrierungs-Infrastruktur.** Der Control ist eine synthetisch gepatchte Kopie von `integer_mate::math_u256`; die „gepatchte“ Schranke `2^128-1` ist **keine echte Sicherheitskorrektur**, sondern eine konstruierte Verschärfung. Das Original (`bound 2^192` = korrekte Overflow-Schranke für `n<<64`) ist gerade nicht fehlerhaft. Cetus `checked_shlw` (2025-05-22, CALIB-01) ist bereits gepatcht (nur Kalibrierungsreferenz). Producer deklariert selbst: `e2_claimed=false`, `has_disjoint_second=null`, `p_bounty=null`, `non_vacuous=null`.

## 10. Kritische Befunde

1. **Positiv:** Differential real (Events), Maske exakt `2^128-1`, v9-Upgrade real, Digests divergent.
2. **Positiv/ehrlich:** Move-Spec-Vacuity per Negativtest bewiesen und offen dokumentiert (kein Overclaim).
3. Der direkte SMT-„Zeuge“ ist nur ein **trivialer Range-Check**, keine semantische Bytecode-Verifikation.
4. Zitierter `bytecode_sha256` (`c5de0757…`) ist **kein** on-disk `.mv` (`math_u256.mv = 72d4238a…`) → **unverifizierte Digest-Provenienz**.
5. Gate-Felder vom Producer selbst `null` → E2-Gate nicht erfüllt.

## 11. Fehlende Bedingungen (E2/E3)

- `has_disjoint_second == true`
- `non_vacuous == true`
- `p_bounty_score >= 0.9346`
- `formula_sha256`-gebundene zwei disjunkte Solver-Familien
- realer (nicht-synthetischer) Ziel-/Fundbezug
- (E3) `dual_tool_confirmation` + PARALLAX-Netto-Extraktion > $100 + bestandene Negativkontrolle; `mainnet_transaction_count=0`

## 12. Verträge & Selbstcheck

- **Mainnet:** 0 Mainnet-TX (`mainnet_transaction_count=0`, Fork lokal).
- **Read-only:** keine Source-/DB-/Service-/Credential-Änderung; kein Commit/Push; F-27/F-28 unberührt.
- **Ehrliche Grenzen:** keine eigene Neu-Ausführung des v9-Upgrades/Provers; Solver read-only auf vorhandener `.smt2`; patched-Probe ohne TX-Digest (CheckpointTimeout).
