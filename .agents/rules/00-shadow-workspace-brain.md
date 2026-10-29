# Workspace Rule: 00-shadow-workspace-brain
**Lead Architect Directives for Project SHADOW:**
1. Konsultiere stets [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md), [00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md), [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) und [README.md](file:///C:/Users/User/Desktop/Shadow1/README.md).
2. Lokaler PC ist nur Control-Plane; schwere Fuzzing-/SMT-Jobs laufen auf GCP Cloud Run oder Azure.
3. Spare Haupt-Tokens; nutze Subagenten (Flash) für Code-/Dateirecherchen.
