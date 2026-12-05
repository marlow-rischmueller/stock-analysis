# Architektur und Betrieb (Vorschlag)

```text
Laptop / Handy / Desktop (Browser)
          | Heimnetz, HTTP(S)
Windows-App-PC: Streamlit :8501
          | Anwendungsservices / Job-Queue
          +-- Python Analyse / Validierung / Provider
          +-- DuckDB + Originaldateien + Suchindex
          +-- HTTPS -> SEC / IR / Yahoo / weitere Quellen
          +-- LAN -> separater Ollama-PC :11434
                       RTX 3090 Ti (24 GB VRAM), 32 GB RAM
```

Streamlit + Plotly für MVP bestätigt. Backend/Frontend strikt trennen; Empfehlung: FastAPI als HTTP-Backend bereits im MVP, Streamlit als austauschbarer API-Client (E20 bestätigt). Python 3.12 als zunächst zu prüfende Basis, Abhängigkeiten nach Kompatibilität pinnen. pandas/NumPy, HTTPX, Pydantic, Arelle bei XBRL-Bedarf, MarkItDown, pytest, Git. DuckDB für Analysen; ein koordinierter Schreibprozess, keine konkurrierenden unkontrollierten Writer. Bei separatem Job-Worker SQLite für Job-Queue erwägen; DuckDB-Verbindungen über einen einzigen Datenservice koordinieren. Kein Scheduler pro Browser-Session.

## Repository-Vorschlag
```text
app.py
src/research/{providers,domain,storage,metrics,valuation,analysts,documents,llm,jobs,ui}/
config/                 # Schwellenwerte, Quellen, Modellwahl
tests/{unit,integration,fixtures}/
docs/                   # diese Dokumente
var/{raw,processed,index,db,logs}/  # nicht in Git
.env.example
AGENTS.md
CLAUDE.md
```

## Betrieb und Sicherheit
- App-Host und KI-Host per DHCP-Reservierung oder stabiler DNS-Adresse erreichbar machen. Keine tatsächlichen IPs bekannt.
- Streamlit testweise: `streamlit run app.py --server.address 0.0.0.0 --server.port 8501`. Browser: `http://<APP-IP>:8501`. Firewall nur privates vertrauenswürdiges Netz, besser ausgewählte Clients; keine Portweiterleitung. Bei nicht ausschließlich vertrauenswürdigen Nutzern Zugriffsschutz und HTTPS vorsehen. CORS/XSRF nicht abschalten.
- Ollama bereits im LAN verfügbar; Firewall TCP 11434 auf App-PC begrenzen, da lokale API standardmäßig keine Authentifizierung voraussetzt. Keine Cloud-Modelle oder externen KI-Fallbacks. Browser spricht nur mit App.
- Windows-Aufgabenplanung: Start beim Hochfahren/Anmelden nach Bedarf, Wiederanlauf und Nachholen verpasster Jobs. App/Backend muss laufen; bei beendeter App keine Abfragen. Browser darf bei laufendem Backend geschlossen sein (Auslegung siehe 13). Jobstatus dauerhaft speichern, deduplizieren, Abbruch/Retry vorsehen.
- Secrets/SEC-Kontakt lokal in Konfiguration; Backup von Datenbank, Rohdateien und Konfiguration, Restore testen. Downloads mit Host-Allowlist, Größenlimit, Timeout, Dateitypprüfung; keine beliebigen URLs aus Dokumenten ausführen.

## Konfiguration (Platzhalter)
```dotenv
OLLAMA_BASE_URL=http://<OLLAMA-IP>:11434
OLLAMA_MODEL=<installed-model-tag>
SEC_USER_AGENT=<app-name-and-contact-email>
DATA_DIR=./var
```

## Verbindliche Schichtengrenze
Browser -> Streamlit-Frontend -> versionierte Backend-Schnittstelle -> Anwendungsservices -> Domain/Provider/Storage. Keine SQL-Abfragen, Ollama-Aufrufe oder Finanzformeln im Frontend. Keine Streamlit-Abhängigkeit im Backend. Backend besitzt Datenbank und Jobsteuerung; UI pollt Jobstatus und zeigt gespeicherte Ergebnisse. API-Vertrag testen; spätere React/Vue-Oberfläche ohne Änderung des Finanzkerns. FastAPI als bestätigtes MVP-Backend; zunächst nur LAN-Frontend exponieren, Backend auf Loopback, sofern UI auf demselben Host läuft. DuckDB-Datei lokal, nicht über SMB teilen. Ein Backend-Prozess als Dateieigentümer; Schreibaufträge koordinieren. SQLite für operative Jobs erst bei Bedarf, kein unnötiger zweiter Speicher im MVP.

## Schnittstellen und lokale Inferenz
FastAPI (E20) stellt REST/JSON und OpenAPI bereit; Streamlit ist separater Python-Webserver und API-Client. Browser auf Endgerät führt normalerweise kein Python oder LLM aus. Optionaler Modelladapter auf App-PC; Modell auf Mac/Windows-Endgerät würde gesonderten lokalen Dienst oder Browser-Inferenz plus sichere Architektur erfordern. Siehe 12.
