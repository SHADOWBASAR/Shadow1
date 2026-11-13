import json, subprocess, hashlib, re, tomllib
from pathlib import Path
R=Path('C:/Users/User/Desktop/Shadow1')
def read(p): return (R/p).read_text(encoding='utf-8-sig')
def write(p,s):
    f=R/p; f.parent.mkdir(parents=True,exist_ok=True); f.write_text(s,encoding='utf-8')
def put(p,o): write(p,json.dumps(o,ensure_ascii=False,indent=2)+'\n')
def git(*a): return subprocess.check_output(['git',*a],cwd=R,text=True).strip()
sha=git('rev-parse','HEAD'); cfg=json.loads(read('config/gcp-targets.json'))
archive='docs/history/2026-11-13-before-reconciliation/'
for p in ['WORKTREE_INDEX.json','docs/00-NAVIGATION-HUB.md']:
    dest=archive+Path(p).name
    assert not (R/dest).exists(), dest
    write(dest,read(p))
old=json.loads(read('WORKTREE_INDEX.json'))
rows=[]
for mod in old.get('modules',[]):
    for item in [mod,*mod.get('subcomponents',[])]:
        path=item.get('file',item.get('path'))
        if not path: continue
        f=R/path
        rows.append({'path':path,'historical_status':item.get('status'),'historical_function':item.get('description',item.get('purpose')),'current_presence':f.exists(),'current_sha256':hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None,'assessment':'source_present_runtime_unverified' if f.exists() else 'missing_path_requires_function_mapping','acceptance':'Trace callers, actual implementation and cloud test; presence does not establish equivalence.'})
packages=[]
for p in git('ls-files','*Cargo.toml').splitlines():
    if p.startswith('external_frameworks/') or not (R/p).exists(): continue
    d=tomllib.loads(read(p))
    if 'package' in d: packages.append({'manifest':p,'name':d['package']['name'],'workspace':'adapted' if p.startswith('crates_movy_adapted/') else 'controller' if p.startswith('rust_controller/') else 'root'})
put('docs/function-reconciliation.json',{'schema_version':1,'source_revision':sha,'method':'Historical WORKTREE_INDEX claims compared with current filesystem; no runtime equivalence inferred. Current files may contain uncommitted changes; hashes identify exact files.','historical_source':archive+'WORKTREE_INDEX.json','components':rows,'rust_packages':packages})
wt=[]
for block in git('worktree','list','--porcelain').split('\n\n'):
    d=dict(line.split(' ',1) for line in block.splitlines() if ' ' in line)
    wt.append({'path':d.get('worktree'),'observed_head':d.get('HEAD'),'branch':d.get('branch'),'role':'canonical_integration' if d.get('branch')=='refs/heads/main' else 'historical_work_in_progress_review_only','automatic_merge':False})
put('WORKTREE_INDEX.json',{'schema_version':3,'updated_at':'2026-11-13','canonical_root':str(R).replace('\\','/'),'canonical_branch':'main','observed_source_revision':sha,'environment_source':'config/gcp-targets.json','progress_source':'docs/progress.json','contracts_source':'config/system-contracts.json','function_comparison':'docs/function-reconciliation.json','historical_index':archive+'WORKTREE_INDEX.json','worktrees':wt,'rules':['One writer per task and path; claim before edits.','Integrate reviewed commits into main; never blanket-merge historical deletions.','Worktree heads are observation snapshots, not permanent current pointers.','No automatic reset, clean, stash or removal of another agents changes.'],'rust_package_count':len(packages)})
hub='''# SHADOW — Navigation und aktueller Nachweisstand

Stand: 13. November 2026. Architekturgrundbuch ist der Master; Betriebsstatus steht in progress.json. Historische Aussagen sind keine aktuellen Laufnachweise.

## 1. Kurzer Einstieg für Menschen und Agenten

1. [Fortschritt](progress.json) und [Aufgaben](coordination.json) lesen.
2. [Konten und Ressourcen](../config/gcp-targets.json) für jeden Cloudauftrag explizit auflösen.
3. [Worktrees](../WORKTREE_INDEX.json) und Ausgangscommit prüfen.
4. [Schnittstellen](../config/system-contracts.json), relevante Symbole und nur den benötigten Masterabschnitt lesen.

## 2. Architektur und vollständiger Funktionsvergleich

- [Master](00-MASTER-ARCHITECTURE-PLAN.md): aktueller Vorrangblock und Abschnitt 36; ältere Kapitel bleiben erhalten.
- [Ausführung und Koordination](00-EXECUTION-AND-COORDINATION.md): Frameworks, Graphen, Mathematik, Cloud und Abnahmen.
- [Historisch/aktuell: Funktionsvergleich](00-FUNCTION-RECONCILIATION.md) und [JSON](function-reconciliation.json).
- [Rust-/Movy-Spezifikation](09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md): historischer Anspruch, gegen Code und Lauf prüfen.
- [VM- und Datenflussaudit](70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md): Befunde mit ihrem jeweiligen Prüfzeitpunkt lesen.
- [Graphen und Domänenwissen](10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md).

## 3. Geprüfter Integrationsstand

Codebasis: `SOURCE_SHA`. [Cloud-CI 43451979001](https://github.com/SHADOWBASAR/Shadow1/actions/runs/43451979001) erfolgreich: Python, Rust-Hauptworkspace, Controller und Movy-Adapter. Das belegt nicht den vollständigen nativen VM-Regelkreis. Azure-Abnahme dieses Standes bleibt offen.

## 4. Quellen, Zuständigkeit und historische Navigation

Fatma-Quelle: `shadow-9cd16-513712`; Protonmail-Datenziel: `shadow-511912`; geplante Ersin-Ausführung: `famous-analyzer-512614-f4`. Maßgeblich ist die Konfigurationsdatei, einschließlich Prüfdatum und Blockern. Migration und Abschaltung bleiben bei Copilot. W2/W4/W5 sind erst nach Übernahme tatsächlich besetzt.

Der [unveränderte frühere Hub](history/2026-11-13-before-reconciliation/00-NAVIGATION-HUB.md) bewahrt alte Verweise und Behauptungen. Seine Projektzuordnung, Testsummen, Finding-Zahlen, VM-IP und Leistungswerte sind historische Angaben. Keine pauschale Live-Zertifizierung daraus ableiten.
'''.replace('SOURCE_SHA',sha)
write('docs/00-NAVIGATION-HUB.md',hub)
report='''# SHADOW — Funktionsvergleich historisch / aktuell

## 1. Verfahren und Grenzen

Der frühere Worktree-Index ist unverändert archiviert. Jede darin genannte Modul-/Dateiposition wurde mit dem aktuellen Checkout verglichen; Dateihashes und historische Funktionsbeschreibungen stehen in `function-reconciliation.json`. Vorhandensein bedeutet weder funktionale Gleichwertigkeit noch laufenden Betrieb. Fehlende Pfade bedeuten zunächst einen offenen Zuordnungsfall, nicht bewiesenen Funktionsverlust. Uncommittete Dateien sind über ihren Hash kenntlich; der Referenzcommit allein beschreibt sie nicht.

## 2. Fachliche Entscheidungen und Abnahmen

| Bereich | Historischer Anspruch | Aktueller Nachweis / offene Arbeit |
|---|---|---|
| Belobog / Movy | Gemeinsame Runner und vier PropertySpec-Artefakte | Belobog inaktiv; Movy und sieben Artefaktarten im Zielvertrag. Alle realen Aufrufe und Ausgaben separat prüfen. |
| Rust-Struktur | Controller und wechselnde Crate-Zählungen | 35 Paketmanifeste in Root-, Controller- und Adapterbereichen; externe Framework-Repositories separat. CI grün ersetzt keinen Test jeder Funktion. |
| PARALLAX | Native Forks, feste Ports und Checkpoints | Binary-/State-Nachweise vorhanden; nativer Listener und echter Replay offen. Historischer Shim und Stub sind kein Ersatz. |
| Solver | Z3/cvc5 und 256-Bit-Arithmetik | CLI-Verfügbarkeit und echte Pfadinversion getrennt prüfen; Modell in Seed und Replay rückübersetzen. |
| Kuzu / Graphen | CPG, vier Maps, Multi-Hop, Performancewerte | Vier Ausgabeformen getrennt von Datenmodellen; Roundtrip und Benchmark fehlen als vollständige aktuelle Abnahme. |
| Sophia / Cognee | Persistenter kognitiver Regelkreis | Schutz vor implizitem Reset/Schema-DROP geprüft; echte Erfahrung → neue Auswahl end-to-end nachweisen. |
| Mathematik | 4D/5D, UCB, Markov, Pareto, Zeitfenster | 4D-Fachdimensionen gegen drei Code-Bins abgleichen; U256, QF_BV, kausale Tiers, Multi-Hop und Zeitmodelle einzeln evaluieren. |
| Cloudwissen | Frühere Projekte als Primary/Fallback | Fatma als Quelle, Protonmail511912 als Datenziel, Ersin als geplante Runtime. Historische Datenreferenzen nicht blind umschreiben. |
| Findings / Telemetrie | DONE, 56 Findings, feste Konfidenzen | Keine aktuelle Zertifizierung ohne Gate A/B/D/C, unabhängige Zeugen, Replay und Messdaten. |

## 3. Arbeitsreihenfolge

W6 synchronisiert Status und Cloud-CI. W3 verfolgt Framework-Aufrufe bis zum tatsächlichen Prozess und Output. W4 prüft Speicher-Roundtrips und gemeinsame KnowledgeRevision. W5 prüft Modellannahmen und Nutzen gegen feste Baseline. W2 bereitet die Cloudworker vor; produktive Aktivierung hängt an W1 und Runtime-Abnahme. Offline-Verträge und Tests müssen nicht auf die Migration warten.

Für jede offene Funktion wird ein Ergebnis ergänzt: erhalten, ersetzt (mit Nachfolger), fehlend oder ungeklärt; dazu Commit/Dateihash, Testkommando, Lauf-URL und verantwortliche Aufgabe. Automatische Gleichwertigkeitsbehauptungen sind ausgeschlossen.
'''
write('docs/00-FUNCTION-RECONCILIATION.md',report)
p=json.loads(read('docs/progress.json'))
p['github'].update(last_green_ci=43451979001,head_tested=sha,ci_url='https://github.com/SHADOWBASAR/Shadow1/actions/runs/43451979001')
p['main_integration']['status']='published; four GitHub CI jobs successful on recorded revision'
p['checks']['integrated_main_tests']['result']='local counts recorded previously; all four cloud CI jobs successful on head_tested'
p['blockers']=[x for x in p['blockers'] if 'unified committed main' not in x]
p['next'][0]='Align Azure CI and knowledge projections to integrated main; classify outstanding local changes'
p['documentation_reconciliation']={'date':'2026-11-13','source_revision':sha,'comparison':'docs/function-reconciliation.json','historical_entries':len(rows),'missing_paths':sum(not x['current_presence'] for x in rows),'runtime_equivalence':'not inferred'}
put('docs/progress.json',p)
c=json.loads(read('docs/coordination.json')); c['platforms']['github_actions']='Four CI jobs successful on '+sha+'; run43451979001. Framework smoke remains a separate older revision.'
for t in c['tracks']:
    if t['id']=='W6': t['write_ownership']='scripts/indexing/, scripts/ci/, telemetry contracts and reviewed documentation; canonical integration on main'
put('docs/coordination.json',c)
master=read('docs/00-MASTER-ARCHITECTURE-PLAN.md')
header='''> **Aktueller Vorrang — 13. November 2026:** Konten und Ressourcen ausschließlich aus [gcp-targets.json](../config/gcp-targets.json); Arbeitsstand aus [progress.json](progress.json), Aufgaben aus [coordination.json](coordination.json), tatsächliche Worktrees aus [WORKTREE_INDEX.json](../WORKTREE_INDEX.json). Aktuelle Zusammenführung: Abschnitt 36. Frühere Projektrollen, VM-Adressen, Crate-/Testsummen und Leistungsbehauptungen gelten nur für ihren historischen Nachweiszeitpunkt. [Funktionsvergleich](00-FUNCTION-RECONCILIATION.md) erhält alte Fähigkeiten als Prüfaufträge statt sie stillschweigend zu entfernen.

'''
master=master.replace('\n\n','\n\n'+header,1)
master+='''

## 36. Verbindliche Synchronisation, Funktionsvergleich und Cloudarbeit — 13.11.2026

### 36.1 Grundbuch und aktuelle Quellen

Dieses Dokument bleibt Architekturgrundbuch. Der kurze Hub führt zu Status, Aufgaben, Umgebung und Verträgen. Historische Kapitel bleiben nachvollziehbar; ihre Aussagen werden durch aktuelle Evidenz ergänzt. Die doppelte historische Abschnittsnummer 34 bleibt zur Linkkompatibilität erhalten; neue Entscheidungen stehen eindeutig in Abschnitt 36.

### 36.2 Konten und Ressourcen

Quelle: Fatma `shadow-9cd16-513712`; Datenziel: `silaeren2018@protonmail.com` / `shadow-511912`; geplante Runtime: `ersin@antifalsebounty.de` / `famous-analyzer-512614-f4`. `shadow-9cd16` ist ein früheres Ziel, kein aktueller Primary. Cloudkopien, finale Delta-/Restore-Abnahme und Kostenabschluss gehören Copilot. Runtime-Billing und aktuelle Ziel-VM sind gemäß Konfigurationsnachweis noch nicht betriebsbereit bestätigt. Keine historische IP als neue Runtime übernehmen. Azure-Endpunkte und Deployments benötigen eigene aktuelle Belege; alte Subscription-/Foundry-Namen werden nicht aus dem Archiv aktiviert.

### 36.3 Vollständigkeit und Synchronisation

Root-, Controller- und sieben Adapterpakete werden gemeinsam inventarisiert; Python, native Frameworks und Graphspeicher bleiben gleichwertige Bestandteile. Der Funktionsvergleich enthält historische Aussagen und aktuelle Pfad-/Hashbelege. Fehlende Pfade erfordern Suche nach Nachfolgern und Test der Fähigkeit. main ist die integrierte Codebasis; Worktrees sind begrenzte Arbeitsstände ohne automatische Löschungsübernahme. Azure-Repos-Synchronisation wird vor Änderungen auf Divergenz geprüft.

### 36.4 Parallelisierung und Abnahme

W1 Migration; W2 Cloudworker; W3 alle Frameworks einschließlich Movy, PARALLAX, cvc5/Z3; W4 Graphen/Sophia/Cognee/Wissensprojektionen; W5 vollständige Mathematik; W6 Index/CI/Telemetrie. Jeder Auftrag benennt Eigentümer, Pfade, Ausgangsrevision, Budget und Tests. Analyse, Containerdefinition und Offline-Evaluation laufen parallel zur Migration; Zielbetrieb wartet auf ihre Abnahme. Gemini und Foundry erhalten gezielte versionierte Wissenspakete; Rollen gelten erst nach tatsächlicher Übernahme als aktiv.

### 36.5 Umsetzung und Telemetrie

Stufen: Status synchronisieren → vollständige Verträge → Cloudimages und Telemetrie → positiver/negativer Referenzlauf → Framework-/Speichermatrix → adaptive Evaluation → kontrollierte Skalierung. Schwere Ausführung auf VM/Worker, Entwicklungsumgebung in Codespaces/VS Code. Jede Ausführung verbindet task_id, Commit, Image-Digest, run_id, Frameworkversion, Checkpoint, Input-/Outputhash, Status und Trace. Grüne Unit-CI ist kein vollständiger Runtime-Nachweis. Details und Abnahmekriterien stehen im Ausführungsplan und Funktionsvergleich.
'''
write('docs/00-MASTER-ARCHITECTURE-PLAN.md',master)
progress=read('docs/00-PROGRESS.md')
write('docs/00-PROGRESS.md','# Aktueller Übergabestand — 13. November 2026\n\nMain '+sha+' veröffentlicht; GitHub-CI43451979001 mit vier erfolgreichen Jobs geprüft. Master, Hub und Worktree-Index an aktuelle Quellen angepasst; historische Hub-/Indexfassungen unverändert archiviert. Funktionsvergleich trennt Pfadnachweise von Laufnachweisen. Azure-Abnahme, finale Migration und nativer vollständiger Regelkreis bleiben offen. Keine Cloudressourcen geändert.\n\n---\n\n'+progress)
plan=read('docs/00-EXECUTION-AND-COORDINATION.md')
plan=plan.replace('Desktop-Produktcode bleibt bis zum Reviewpatch unverändert.','Die geprüften Änderungen wurden in main f02f654 integriert; Cloud-CI43451979001 ist für diesen Commit erfolgreich. Historische lokale Testsummen bleiben auf ihren jeweiligen Umfang begrenzt.')
write('docs/00-EXECUTION-AND-COORDINATION.md',plan)
print(json.dumps({'historical_entries':len(rows),'missing_paths':sum(not x['current_presence'] for x in rows),'rust_packages':len(packages),'source_revision':sha}))
