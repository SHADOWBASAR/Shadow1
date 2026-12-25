# PKG-148 Primary-Cutover und Live-Readback — 2026-12-25

## Ergebnis

Der Primary-Cutover auf **a70949acd427530a5dd67ba3aba969b9186e97db** ist mit **PREPARE_OK** und **CUTOVER_OK** abgeschlossen. Die produktive Writer→Reader→Effect-Kette ist für die unten dokumentierten Generationen belegt. **E2-/E3-Abnahme und full_loop_accepted bleiben offen.**

## Belege

- **Gast:** `/opt/shadow/current` → `/srv/shadow/staging/pkg148_deploy_d2461e05/Shadow1`, HEAD `a70949acd427530a5dd67ba3aba969b9186e97db`.
- **Binaries:** Controller `c20ee72c2c8a46b5fd10779359332126d27957ad0848fd411332ddc75540dacf`; Movy `2591bf1d324a625323087c36c43e6da065c66a814e2730eb3edd138c44d8ece3`. Der laufende Controller-Prozess (PID 259250) hat denselben Hash wie das installierte Binary.
- **Units:** alle sechs Controller-/Feedback-/Movy-/Formal-/Static-Units `active`; Listener `:9002`, `:9006`, `:9101` vorhanden.
- **Movy-Readback:** 5 aktive Prozesse, **0 defunct**. Die zuvor beobachteten Zombies wurden vom Supervisor nach dem vollständigen Pass ordnungsgemäß reaped; Worker-Abbrüche durch GraphQL-429 bleiben als Laufzeitproblem offen.
- **Reader:** PID 259250 schrieb `[LeontiefSparseUcb1] snapshot=c9bacfe8710e cp=341905794 candidate_count=12 prepended=12` mit `sequences_differ=true`, `improved_boosted=178/180`, `mean_rank_delta=224.8111`, `exploitation=810`, `distinct=15`.
- **SQLite-WAL:** Generation `d98998504c1411fc746813dfadb2da9828cd26a6d6f037ed384c42a439583707`, `write_seq=11`, `SUCCESS`, `reward_policy=zero`, `receipts_verified=1`, 12 Assignments; beide Receipts verifiziert (790/770 bzw. 1580/0). Residuen: Primal L1 `1.1967591263271268e-16`, Primal Linf `3.0253577421035516e-15`, Adjoint L1 `1.15713829140597e-17`, Adjoint Linf `2.220446049250313e-16`. JSON- und SBF-Priors stimmen mit dieser Generation überein.
- **Tests:** Python 62 passed/5 skipped; Rust `pkg148_live_feedback` 37/37; Rust `pkg148_leontief_ucb` 16/16; CodeRabbit `findings=0`; Protection-Guard mit 28 lokalen Crates bestanden.

## Generations- und Anti-FP-Korrektur

Die lokale Prior-Generation und die Jetson-Generation waren unterschiedlich. Der Controller schließt eine abweichende Jetson-Zusatzquelle jetzt **vor dem Merge** aus; tatsächlich gemischte beitragende Quellen bleiben fail-closed. Der Daemon verweigert zusätzlich jedes Jetson-Blend bei fehlender oder abweichender Generation und lässt die Basis-Arrow unverändert. Dadurch wird keine Cross-Generation-Priorität oder falsch attribuierte Bus-Generation erzeugt.

## VM2 und offene Abnahmen

- **VM2 `shadow-vm2-replacement` (20.83.33.78):** `ProvisioningState/failed/VMStoppedToWarnSubscription`, `PowerState/stopped`. Der reguläre `az vm start` wurde mit **ReadOnlyDisabledSubscription** abgelehnt. Kein Bypass, kein erneuter Startversuch, kein VM2-Non-Fuzz-Deploy.
- **E2:** unabhängige Signoffs fehlen weiterhin. **E3=0**, `full_loop_accepted=false`.
- Ladybug-Produktionsparität der historischen >100.000 Knoten, Protokoll-Replay/Dependency-Closures und vollständige Dual-VM-Abnahme bleiben offen.

Der Bericht trennt bewusst zwischen nachgewiesener Primary-Laufzeitwirkung und noch nicht erteilten E2-/E3-/Produktionsabnahmen.
