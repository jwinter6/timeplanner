# Timeplanner

Django + HTMX MVP für Musiklehrer-Terminkoordination mit passwortgeschützten Buchungslinks.

## Setup (lokal)
1. Python 3.12 bereitstellen.
2. Abhängigkeiten installieren: `pip install -r requirements.txt`
3. Migrationen anwenden: `python manage.py migrate`
4. Superuser erstellen: `python manage.py createsuperuser`
5. Entwicklung starten: `python manage.py runserver`

## Docker
- Build & Start (SQLite Default): `docker compose up --build`
  - Nutzt `DATABASE_URL=sqlite:////app/data/db.sqlite3` und persistente Volume `sqlite_data`.
- Mit Postgres (Profile): `docker compose --profile postgres up --build`
  - Web liest `DATABASE_URL` falls gesetzt, sonst SQLite.
- Static Files werden via WhiteNoise ausgeliefert. Gunicorn dient als WSGI-Server im Container.

## Tests
- `python manage.py test`

## Workflow
1. Lehrer legt Schüler mit Zugangscode an.
2. Verfügbarkeitstag definieren (Dashboard).
3. Buchungslink pro Schüler/Datum erzeugen und weitergeben.
4. Schüler öffnet `/book/<token>/`, gibt Zugangscode ein, sieht Slots, bucht oder storniert via HTMX.

## Assumptions
- Single-Use-Links werden beim ersten erfolgreichen **Buchungsvorgang** konsumiert (nicht beim Unlock).
- Bedingte UniqueConstraints für aktive Buchungen funktionieren mit aktueller SQLite-Version; Storno setzt `canceled_at`, kein Hard-Delete nötig.
- Slotdauer gilt strikt; nur Slots, deren Ende innerhalb des Verfügbarkeitsfensters liegt, werden angezeigt.
- Basis-E-Mail/Telefonvalidierung reicht für MVP, keine Double-Opt-In-Flows.

## Wichtige URLs
- Admin UI: `/dashboard/`, Login: `/login/`
- Schüler-Buchung: `/book/<token>/`

