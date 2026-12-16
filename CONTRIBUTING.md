# Mitmachen

Schön, dass du helfen willst! Fragen und Ideen kannst du auch auf dem Discord-Server stellen.

## Fehler melden
Öffne ein Issue mit der Vorlage „Fehler melden“. Nenne Drucker-System, Version (Seite „System“) und was im Protokoll steht (`docker compose logs`). **Schreibe keine Passwörter, API-Schlüssel oder private Adressen in Issues.**

## Code beitragen
```bash
python -m venv .venv && . .venv/bin/activate && pip install -r backend/requirements-dev.txt
```
*Legt eine Python-Umgebung an und installiert die Pakete.*

```bash
cd backend && python -m pytest -q
```
*Führt die Tests aus. Sie müssen vor einem Pull Request grün sein.*

Regeln: Texte und Oberfläche auf Deutsch. Neue Funktionen bekommen Tests. Neue Drucker-Systeme sind ein eigenes Modul in `backend/app/adapters/` mit der gemeinsamen Schnittstelle. **Bambu Lab wird nicht angebunden.** Das Design bleibt nüchtern (siehe `docs/Auftrag.md`).

## KI-Hinweis
Das Projekt wurde mit KI-Unterstützung entwickelt. Beiträge dürfen das auch sein, bitte aber vor dem Einreichen selbst lesen und testen.
