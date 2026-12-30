# Astra Architektur- und Model-Router-Review (2026-12-28)

**Quelle:** Unabhaengige Astra-Bewertung ueber den vorhandenen azure-basarersin2-0756-Endpunkt, Modell `gpt-6-astra`, Response-ID `resp_0a7ababbbad4dc62006b32d09caf2c87d19415f99fe96b8409`. Keine Gateway-/Credential-/Modellkonfiguration geaendert. Astra dient nur als fachlicher Reviewer, nicht als Ausfuehrungsautoritaet.

## Urteil
Architektonisch bedingtes GO, aber derzeit kein belastbares Merge-/Deploy-GO. Die 103 Orchestrator-Tests sind Teilabsicherung, nicht der produktive Closed-Loop-Nachweis. Uncommitted PKG159/160, rote CI, laufender VM2-Native-Build und fehlender LAW-Nachweis bleiben offen. HTTP 204 beweist keine erfolgreiche Transformation/Speicherung.

## Fuenf priorisierte Architekturentscheidungen
1. **Ausfuehrungsgrenzen als Controller-Invariante:** VM1 57.162.26.130 = alle Movy-Subcommands; VM2 135.222.208.253 = 0 Movy und nur orthogonale Frameworks/PARALLAX/Master-Graphen. Jetson nur Priors-Quelle, keine privilegierte Reward-Quelle. Assignment mit run_id/framework/subcommand/target_node/policy_version/budget/lease_epoch; placement_violation_total=0.
2. **Durchgaengiger replaybarer Outcome-Vertrag:** ipc_framework_observations -> GraphCommit -> RewardCommitted -> PolicyUpdate(EventReset/Thompson) -> Assignment -> RotationOutcome. Gemeinsame event/run/assignment/parent/schema/digest/time-Felder, Outbox/Inbox und Idempotenz. Prozessende ist kein Outcome.
3. **Rewards nur aus verifiziertem Nutzen:** RewardRecord mit assignment_id/objective_version/verified_delta/cost/confidence/evidence_refs/status. Keine Rewards aus Logmenge oder Exit-Codes. Pending bei verzoegerter Evidenz; Priors versioniert und getrennt.
4. **Ein Schreibbesitzer je Zustand, Modelle nur als Vorschlagsgeber:** Proposal{base_version,scope,evidence_refs,proposed_change} -> deterministische Validierung -> autorisierter Commit. Fencing Tokens, keine konkurrierenden Assignment-Autoritaeten.
5. **Recovery als Regelkreis:** checkpoint_full mit Graph-Version, Reward-Ledger-Offset, Posterior, Reset-Epoche, Assignments, Budgets und Writer-Zustand. Memory Split trennt fluechtigen Kontext von dauerhafter Evidenz/Policy-State.

## Empfohlener Model-Router
- **Planung:** Kimi; Astra prueft Invarianten/Risiken.
- **Framework-Integration:** GLM fuer typisierte Adapter-/Patchvorschlaege, kein direkter Dispatch.
- **Wissen:** Kimi, GLM als Gegenpruefung; quellengebundene Zusammenfassungen, Priors != Evidenz.
- **Evidenzbewertung:** Astra prueft Claims gegen Artefakte, erzeugt keine Messergebnisse.
- **Deploy-Bewertung:** Astra nur als Empfehlung; Freigabe/Ausfuehrung ausserhalb der Modelle.

Routervertrag: RouteRequest{task_class,risk,context_refs,evidence_required,budget} -> ModelResult{claims,evidence_refs,uncertainty,proposal}. Fallbacks behalten dieselben Evidenz-/Schreibgrenzen. Modelluebereinstimmung ersetzt keinen Nachweis.

## Verbindliche Gates
- Revisionsbindung auf denselben Commit-/Tree-Digest inkl. PKG159/160, nicht nur de3307f6.
- GitHub-/GitLab-/Azure-DevOps-CI gruen; Sonar main ersetzt kein Branch-Gate.
- VM2-Native-Build + Laufzeitnachweis; VM1 Movy-Abdeckung und VM2 Movy-Abwesenheit belegt.
- Korrelierter Observation->Rotation-Lauf mit persistiertem Reward/Policy-Update und Replay ohne Doppelzaehlung.
- LAW-Ereignis nach Transformation mit TimeGenerated und Trace-/Run-Korrelation; RBAC/204 allein reicht nicht.
- Release-Digest, Gate-Ergebnisse, Ziel und Recovery-Nachweis konsistent.

## Zusaetzliche Risiken
Doppelter DevOps-Agent (Job-/Credential-/Workspace-Kollisionen), VNet-Identitaeten/Rueckwege/Telemetrie, Jetson-Provenienz/Aktualitaet, Clock-Skew, Survivorship Bias nur erfolgreicher Jobs, und keine Unabhaengigkeit desselben Modelllaufs als Autor und Pruefer.

## Einordnung
Diese Empfehlungen aendern keine Ausfuehrungsberechtigung. Die aktive PKG-160-Arbeit bleibt: laufende Tests, native VM2-Pruefung, OTLP-LAW-Nachweis, Clean Merge mit exakten Excludes, danach CI/CodeRabbit und gestuftes VM2->VM1-Rollout. E2=0, E3=0, full_loop_accepted=false.
