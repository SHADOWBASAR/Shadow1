# Primary RLIMIT-/Lifecycle-Reparatur (2026-12-25)

## Ursache

Die Abbrüche waren keine Folge fehlenden physischen RAMs. Die Primary hatte zeitweise über 50 GiB freien RAM, aber Movy-Worker brachen nach Corpus-Wachstum mit `memory allocation of … failed` ab. Zusätzlich führte `KillMode=process` dazu, dass alte Worker nach Orchestrator-Neustarts verwaist und mit veralteten oder fehlenden Limits weiterliefen. Eine spätere Live-Konfiguration hatte `SHADOW_WORKER_RLIMIT_AS_GB=0`; ein Worker erreichte dadurch etwa 45 GiB RSS.

## Durchgeführte Reparatur

- Environment mit Backup auf `SHADOW_WORKER_RLIMIT_AS_GB=24.0`, `SHADOW_WORKER_MAX_RSS_GB=8.0`, `SHADOW_WORKER_HARD_MAX_RSS_GB=10.0` gesetzt.
- Systemd-Drop-in `99-lifecycle.conf`: `KillMode=control-group`, `TimeoutStopSec=30`.
- Minimaler Backport auf exakt `a70949ac`: nur `_effective_worker_rlimit_as_gb()` mit mindestens 2× RSS-Headroom; keine neuen Auth-/T1-/T2-Abhängigkeiten.
- Backport-SHA-256: `231035a14f208c3ecde5d9a85b16bec8a59535405a253fc59d90736f94b60e5a`.
- Backups: `/srv/shadow/staging/backups/pkg148b_primary_safe_limits_pre_20261225T185223Z`, `.../pkg148b_primary_lifecycle_pre_20261225T185435Z`, `.../pkg148b_primary_rlimit_backport_pre_20261225T185844Z`.
- Commits `8154cdfe22767fb48392ecec50cf88bf160315ee` (Headroom-Regel + Test) und `f92079d81b787ad406a5daf3fde916bf8dc198c2` (Bootstrap-Lifecycle) auf GitHub/GitLab gepusht.

## Readback

- `ActiveState=active`, `NRestarts=0`, `KillMode=control-group`.
- Vier Movy-Worker mit gemeinsamem Orchestrator-Parent und `Max address space=25769803776` Bytes (24 GiB).
- 90-Sekunden-Kontrolle nach dem Backport: kein neuer `SIGABRT` im Journal. Historische Allokationszeilen in alten Logs wurden nicht als neue Abbrüche gezählt.
- Lokale Regression: **9 passed** (RLIMIT-/Supervisor-Tests). Bootstrap-Shellsyntax mit verfügbarer Git-Bash geprüft.

## Ehrliche Restaussage

Die 90-Sekunden-Kontrolle ist noch kein Langzeit-Soak und kein E2-/E3-Nachweis. Eine frühere 24-GiB-Beobachtung zeigte einen Allokationsabbruch; deshalb wird keine dauerhafte Stabilität behauptet. Die fehlerhaften UTF-16- und Auth-Import-Hotfix-Versuche wurden vor dem Produktivstart abgefangen bzw. durch Restore des Originals behoben. `E2=0`, `E3=0`, `full_loop_accepted=false`; keine DB-Resets und keine Mainnet-Transaktionen.
