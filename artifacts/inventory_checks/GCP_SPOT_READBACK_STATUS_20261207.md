Status-Notiz, 2026-12-07, Defensive Verifikation.

Aktueller GCP-Knoten: shadow-spot-control, Projekt project-6edb9a2f-24f9-4dec-a8c, Zone europe-west3-a, Account Ersin.basar@web.de, IAP. Das frühere shadow-511912 (shadow-control) ist retired und billing-gesperrt und wurde irrtümlich geprüft.

GCP-Readback 2026-12-07 23:27-23:28 MEZ, nur lesend:
- VM RUNNING, Uptime 11h29, 12 vCPU, 112678 MiB RAM gesamt / 102040 MiB verfügbar, kein Swap, Load 10.67/13.11/14.27.
- Release-Symlink: /opt/shadow/current -> /srv/shadow/Shadow1_e75bc594 (kein Git-Repo am Pfad, Revision nur per Verzeichnisname).
- shadow-*-Services: 5 laufend, 0 failed.
- Controller PID 2513999 -> /usr/local/bin/shadow-rust-controller.
- :9101/metrics -> HTTP 200. :2480/ -> HTTP 000 (keine Antwort, nicht diagnostiziert).
- Keine Mutation, kein Restart, kein Deploy.

Offen: laufende Git-Revision nicht per Git bestätigt; :2480 nicht diagnosziert; keine vollständige Parität über alle Stores bestätigt.

Grenze: Keine Umgehung von Modell- oder Sicherheitsrichtlinien. Diese Datei dient als regulärer, lokaler Übergabeweg, damit der aktive Chat sie ohne Umgehung lesen kann.
