# Unternehmenschat und lokale Inferenz
Status: Chat als spätere Erweiterung bestätigt; technische Optionen vorgeschlagen.

## Ziel
Fragen zu Unternehmen, historischen Kennzahlen, Berichten, Bewertungsannahmen und Analystenmeinungen mit Belegen beantworten. Wiederverwendung von RAG, Datenbank und API. Chat darf keine Finanzwerte erfinden oder unkontrolliert Daten ändern.

## Laufzeitoptionen
| Laufzeit | Windows | macOS | Integration |
|---|---|---|---|
| llama.cpp | Ja | Ja | lokaler HTTP-Server, GGUF, CPU/GPU |
| llama-cpp-python | Ja | Ja | direkte Python-Bindings oder Server |
| LM Studio | Ja | Apple Silicon | GUI und lokale API |
| MLX-LM | Nein als regulärer Zielbetrieb | Apple Silicon | Python, lokale Inferenz |

Empfehlung: Ollama-LAN für schwere Analysen behalten; llama.cpp als portable Option für kleines Chatmodell auf App-PC, LM Studio für manuelle Modelltests, MLX-LM bei Apple Silicon. Modelladapter und konfigurierbare Endpunkte, kein Cloud-Fallback. Modellgrößen 1–3B für einfache Aufgaben, 4–8B als Benchmark-Kandidaten für RAG; keine Qualitätsgarantie. Quantisierung, RAM, Kontext, Laufzeit und Belegqualität messen. Hardware der anderen Rechner unbekannt.

## Unabhängigkeit vom Ollama-PC
Auch Query-Embedding muss verfügbar sein: identisches Embedding-Modell und Version lokal auf App-PC, oder explizit gekennzeichneter BM25-Modus. Index und Rohdaten bleiben beim Backend. Ein Browser auf Mac/Handy nutzt üblicherweise den App-PC; lokale Inferenz auf dem Endgerät wäre eine gesonderte Architektur (lokaler Dienst oder Browser-Inferenz), nicht automatisch Teil von Streamlit.

## FastAPI und Streamlit
FastAPI stellt Python-Funktionen über HTTP/JSON bereit (OpenAPI, Validierung). Streamlit erzeugt Browseroberfläche aus Python und ruft ausschließlich die Backend-API auf. Beide laufen separat auf dem App-PC, Backend im MVP auf Loopback wenn nur Streamlit es benötigt, Frontend mit LAN-Firewall und Zugriffsschutz. Keine direkten DB/LLM-Zugriffe aus Frontend. Keine öffentlichen Ports.

Beispiel: `GET /companies/MSFT/metrics` liefert strukturierte Daten; Streamlit zeigt diese an. Illustrative Endpunkte, keine implementierte App. TDD: API-Vertrag, UI-Integration und Modelladapter mit Mocks testen.
