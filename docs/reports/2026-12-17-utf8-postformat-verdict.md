# UTF8-Postformat-Abnahme — 17.12.2026

## Urteil: PASS (lokaler Code-/Format-Gate)

- Fix-Commit: `5a7df6fed0d310cc4d2dd366355d1593954ce020` (`fix(controller): avoid UTF8 boundary panic in stderr tail`), Parent `692329c8250952d315fbf84b8624a608bfb5422c`; Commit ist im aktuellen HEAD `9599d871a76a186f957af779552e6029b9723e49` enthalten.
- Der zuvor einzige Blocker aus `docs/reports/2026-12-17-reader-wiring-utf8-independent-review.md` ist geschlossen: Die lange `assert_eq!`-Zeile in `sanitize_debug_stderr_tail_tests` ist rustfmt-konform mehrzeilig. Der Fix verschiebt den 320-Byte-Start auf eine UTF-8-Zeichengrenze und behält die zwei gezielten Regressionen.
- `git diff --exit-code 5a7df6fe..9599d871 -- rust_controller/src/main.rs` ergab Exit 0: Die geprüfte Datei ist seit dem Fix-Commit unverändert. `git show --check 5a7df6fe` meldete keinen Whitespacefehler.
- Vorhandene Ausführungsbelege laut Auftrag: hunkbegrenztes `rustfmt --edition 2021 --check` Exit 0; `cargo test --manifest-path rust_controller/Cargo.toml --bin shadow-rust-controller sanitize_debug_stderr_tail` **2/2**, Exit 0; F-27/F-28-Guard **28 Crates + `pub mod monitor;`** grün. Diese Befehle wurden im Nachtrag nicht wiederholt.
- Aktuelle SHA-256: `rust_controller/src/main.rs` = `66CF56638D3D3F30F3CFCE17F58108BDD9CF7F69EBCC41168F7418E0AB5D02C2`; voriger unabhängiger Bericht = `675C5B98C9275260FD19CEFA7D702F03D57C8DB378F1BFD065FADFE106A19483`.

**Grenze:** PASS betrifft ausschließlich den lokalen UTF-8-/Formatfix. Kein VM-Build, Deployment, Runtime-Readback oder E2/E3-Nachweis; `full_loop_accepted=false` bleibt unverändert.
