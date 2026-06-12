# Marvin - Lokaler Voice-First-Assistent
_MVP-orientiertes Anforderungs- und Architektur-Dokument_

## 1. Vision und Leitplanken

**Marvin** ist eine lokale, sprachzentrierte Webapp fuer persoenliche Alltagskommandos. Die App soll schnell und leichtgewichtig umsetzbar sein, aber von Anfang an wie ein Voice-Assistent funktionieren: Nutzer sprechen ein Kommando ein, Marvin erkennt die Absicht, fuehrt eine passende Aktion aus und antwortet per Text und Sprache.

Kernprinzipien:

- **Voice-first:** Push-to-Talk ist der zentrale Einstieg. Texteingabe bleibt als Debug- und Fallback-Modus erhalten.
- **Gesprochene Antwort ist Pflicht:** Jede Assistant-Antwort wird ueber **Piper TTS** synthetisiert und im Frontend abgespielt.
- **Lokal-first:** STT, TTS, Intent-Routing, Persistenz und optionales LLM laufen lokal. Internet wird im MVP nur fuer Radio-Streams benoetigt.
- **Leichtgewichtig:** Single-User, SQLite, wenige Container, keine komplexe Rechteverwaltung.
- **Deterministisch vor LLM:** Klare Kommandos werden regelbasiert erkannt. Das lokale LLM wird nur fuer freie Fragen oder optionale Formulierungen genutzt.
- **Webapp als Geraet:** Audioaufnahme, Audiowiedergabe, Radio und Timer-Benachrichtigung laufen zunaechst in der Webapp selbst.

Nicht-Ziel des MVP: ein allgemeiner Chatbot, ein vollstaendiger Smart-Home-Hub oder ein Multi-Device-Audiosystem.

## 2. MVP-Scope

### 2.1 Im MVP enthalten

1. **Voice-Eingabe**
   - Push-to-Talk Button in der Webapp.
   - Browser nimmt Audio auf und sendet es an das Backend.
   - Backend nutzt lokalen Whisper/faster-whisper STT-Service.

2. **Voice-Ausgabe**
   - Backend erzeugt fuer jede Antwort eine kurze Textantwort.
   - Backend ruft Piper TTS auf.
   - Frontend spielt die erzeugte Audiodatei ab.

3. **Intent-Routing**
   - Regelbasierte Erkennung fuer Timer, Radio, Einkaufsliste und Start-my-day.
   - LLM-Fallback nur fuer freie Fragen oder unklare Kommandos.

4. **Radio in der Webapp**
   - Lokale Radio-Presets mit Name, Alias und Stream-URL.
   - Wiedergabe ueber HTML5 Audio im Browser.

5. **Timer**
   - Timer werden im Backend angelegt und in SQLite gespeichert.
   - Frontend zeigt laufende Timer an und spielt bei Ablauf einen Alarm plus Piper-Ansage.

6. **Lokale Einkaufsliste**
   - Einkaufsliste wird lokal in SQLite gespeichert.
   - Items koennen per Sprache hinzugefuegt, vorgelesen und im UI angezeigt werden.

7. **Start my day - einfache MVP-Version**
   - Marvin begruesst den Nutzer.
   - Marvin liest einen vorbereiteten oder lokal generierten Motivationssatz vor.
   - Marvin startet den bevorzugten Radiosender im Web-Player.
   - Wetter, Kalender und externe Devices sind nicht Teil der ersten Version.

### 2.2 Bewusst nicht im MVP

- Wake-Word-Erkennung.
- Home Assistant Integration.
- Todoist, Kalender, Spotify oder andere Cloud-Integrationen.
- Auswahl externer Ausgabegeraete.
- Multi-User-Betrieb.
- Streaming-Audio per WebSocket/WebRTC.
- Vollstaendige Offline-PWA-Strategie.
- Komplexer Langzeit-Gespraechskontext.

Diese Themen bleiben als Erweiterungen vorgesehen, duerfen aber den ersten lauffaehigen Prototyp nicht blockieren.

## 3. Kern-Use-Cases

### UC1: Sprachkommando verarbeiten

**Beschreibung:** Nutzer spricht ein Kommando per Push-to-Talk ein.

**Ablauf:**

1. Nutzer haelt den Push-to-Talk Button gedrueckt oder startet eine Aufnahme.
2. Die Webapp sendet die Audiodatei an `POST /api/voice`.
3. Backend ruft den STT-Service auf und erhaelt ein Transkript.
4. Backend erkennt den Intent.
5. Backend fuehrt die Aktion aus.
6. Backend erzeugt eine kurze Antwort.
7. Backend ruft Piper TTS auf.
8. Webapp zeigt Text, Intent und Aktion an und spielt die TTS-Antwort ab.

**Akzeptanzkriterium:** Ein einfaches Kommando wie "Stell einen Timer auf 10 Minuten" fuehrt ohne Texteingabe zu einem sichtbaren Timer und einer gesprochenen Bestaetigung.

### UC2: Radiosender abspielen

**Beschreibung:** Nutzer startet einen vordefinierten Radiosender per Sprache.

**Beispiele:**

- "Spiel Deutschlandfunk Nova."
- "Spiel SWR3."
- "Stoppe das Radio."

**Ablauf:**

1. Backend erkennt `play_radio` oder `stop_radio`.
2. Backend mapped den Sendernamen auf ein lokales Radio-Preset.
3. Backend gibt eine Action `play_audio_stream` oder `stop_audio_stream` zurueck.
4. Frontend steuert den HTML5 Audio-Player.
5. Marvin bestaetigt die Aktion per Piper TTS.

**MVP-Abgrenzung:** Wiedergabe erfolgt nur im aktuellen Browser. Keine Spotify-, Chromecast-, AirPlay- oder Home-Assistant-Ausgabe.

### UC3: Timer stellen

**Beschreibung:** Nutzer setzt einen Timer per Sprache.

**Beispiele:**

- "Stell einen Timer auf 10 Minuten."
- "Timer fuer 30 Sekunden."
- "Welche Timer laufen?"

**Ablauf:**

1. Backend erkennt `set_timer` und parsed die Dauer regelbasiert.
2. Backend speichert den Timer mit `start_time`, `end_time` und `status`.
3. Frontend zeigt den laufenden Timer an.
4. Beim Ablauf spielt das Frontend einen Alarm und ruft optional eine Piper-Ansage ab.

**MVP-Abgrenzung:** Timer sind lokale Marvin-Timer, keine Home-Assistant-Timer.

### UC4: Einkaufsliste pflegen

**Beschreibung:** Nutzer verwaltet eine lokale Einkaufsliste per Sprache.

**Beispiele:**

- "Fuege Milch und Eier zur Einkaufsliste hinzu."
- "Was steht auf der Einkaufsliste?"
- "Markiere Milch als erledigt."

**Ablauf:**

1. Backend erkennt `shopping_list_add`, `shopping_list_read` oder `shopping_list_done`.
2. Items werden regelbasiert aus dem Transkript extrahiert.
3. Backend speichert oder aktualisiert Items in SQLite.
4. Frontend zeigt die Liste an.
5. Marvin bestaetigt oder liest die Liste per Piper TTS vor.

**MVP-Abgrenzung:** Keine Todoist-Synchronisation im MVP. Eine spaetere Todoist-Anbindung kann als Adapter ergaenzt werden.

### UC5: Start my day

**Beschreibung:** Nutzer startet eine einfache Morgenroutine.

**Beispiele:**

- "Marvin, starte meinen Tag."
- "Guten Morgen Marvin."

**Ablauf im MVP:**

1. Backend erkennt `start_my_day`.
2. Marvin erzeugt eine kurze Begruessung.
3. Marvin waehlt einen Motivationssatz aus einer lokalen Liste oder fragt optional das lokale LLM.
4. Backend gibt eine `play_audio_stream` Action fuer den Standard-Radiosender zurueck.
5. Frontend startet Radio und spielt die Piper-Antwort ab.

**Spaetere Erweiterungen:** Wetter, Kalender, Home Assistant, Profile fuer Arbeitstag/Wochenende.

### UC6: Freie Fragen und Motivationssprueche

**Beschreibung:** Nutzer stellt eine freie Frage oder bittet um eine kreative Antwort.

**Beispiele:**

- "Gib mir einen motivierenden Spruch."
- "Was sollte ich heute priorisieren?"
- "Formuliere mir eine kurze Erinnerung."

**Ablauf:**

1. Backend erkennt keinen klaren Command-Intent oder erkennt `free_question`.
2. Backend ruft Ollama/Qwen lokal auf.
3. Antwort wird als Text angezeigt.
4. Antwort wird ueber Piper TTS gesprochen.

**MVP-Abgrenzung:** Das LLM bekommt nur explizit freigegebenen lokalen Kontext, z.B. aktuelle Timer oder Einkaufsliste. Kein Kalender- oder E-Mail-Kontext.

## 4. Zielarchitektur fuer den MVP

### 4.1 Komponenten

1. **Marvin Webapp**
   - React/Next.js oder Vite + React.
   - `pagedesign.png` dient als visuelle Designreferenz fuer Layout, Stimmung, zentrale UI-Flaechen und Priorisierung der Bedienelemente.
   - Push-to-Talk Aufnahme mit MediaRecorder.
   - Chat-/Log-Ansicht fuer Transkript, Antwort und erkannte Aktion.
   - Radio-Player mit HTML5 Audio.
   - Timer-Anzeige.
   - Einkaufsliste.
   - Einfache Settings fuer Standard-Radiosender und TTS-Stimme.

2. **Marvin Backend**
   - FastAPI + uvicorn.
   - Zentrale Orchestrierung fuer Voice/Text, Intent-Routing, Actions und Persistenz.
   - Pydantic v2 fuer Request-/Response-Schemas.
   - SQLite fuer MVP-Persistenz.

3. **STT-Service**
   - Lokaler Whisper/faster-whisper Container.
   - API: `POST /transcribe`.
   - Input: Audiodatei.
   - Output: Transkript und Sprache.

4. **TTS-Service**
   - Lokaler Piper Container.
   - API: `POST /speak`.
   - Input: Text, Stimme, optional Geschwindigkeit.
   - Output: Audiodatei oder streambare Audio-Response.
   - Pflichtbestandteil des MVP.

5. **LLM-Service**
   - Lokaler Ollama Container mit kleinem Qwen-Modell.
   - Wird nicht fuer Standard-Kommandos benoetigt.
   - Wird fuer freie Fragen, Motivationssprueche und spaetere natuerlichere Formulierungen genutzt.

### 4.2 Docker Compose Services

MVP-Services:

- `web`: Marvin Webapp.
- `api`: FastAPI Backend.
- `stt`: Whisper/faster-whisper API.
- `tts`: Piper API.
- `ollama`: lokales LLM.

Optional spaeter:

- `homeassistant`: nur wenn Marvin eine eigene HA-Testinstanz mitbringen soll.
- `redis`: nur falls spaeter Hintergrundjobs, Queueing oder mehrere Backend-Instanzen noetig werden.

## 5. Datenfluss

### 5.1 Voice Flow

1. Webapp nimmt Audio per Push-to-Talk auf.
2. Webapp sendet `multipart/form-data` an `POST /api/voice`.
3. Backend sendet Audio an `stt`.
4. STT liefert Transkript.
5. Backend ruft den Intent-Router auf.
6. Intent-Handler fuehrt die Aktion aus oder erstellt eine Frontend-Action.
7. Backend erzeugt `reply_text`.
8. Backend sendet `reply_text` an Piper.
9. Piper liefert eine Audiodatei oder Audio-URL.
10. Backend antwortet mit Transkript, Intent, Reply, Actions und TTS-Audio.
11. Webapp aktualisiert UI, fuehrt Actions aus und spielt TTS ab.

### 5.2 Text Flow

Der Text Flow nutzt denselben Router wie Voice, ueberspringt aber STT. Piper TTS bleibt aktiv, damit auch Textkommandos das Voice-first-Verhalten testen.

### 5.3 Action-Modell

Das Backend fuehrt lokale Datenaktionen selbst aus und sendet UI-Aktionen explizit an das Frontend.

Beispielantwort:

```json
{
  "session_id": "local",
  "transcript": "spiel swr3",
  "intent": "play_radio",
  "reply_text": "Ich spiele SWR3.",
  "reply_audio_url": "/api/audio/abc123.wav",
  "actions": [
    {
      "type": "play_audio_stream",
      "label": "SWR3",
      "url": "https://example.invalid/swr3.mp3"
    }
  ]
}
```

Unterstuetzte MVP-Actions:

- `play_audio_stream`
- `stop_audio_stream`
- `set_timer`
- `show_shopping_list`
- `show_message`

## 6. API-Entwurf

### 6.1 Eingangs-Endpoints

#### `POST /api/voice`

Input:

- `audio`: Audiodatei als `multipart/form-data`.
- `session_id`: optional.
- `language`: optional, Default `de`.

Output:

```json
{
  "session_id": "local",
  "transcript": "stell einen timer auf 10 minuten",
  "intent": "set_timer",
  "reply_text": "Timer auf 10 Minuten gestellt.",
  "reply_audio_url": "/api/audio/timer-confirmation.wav",
  "actions": [
    {
      "type": "set_timer",
      "timer_id": "timer_123",
      "duration_seconds": 600,
      "ends_at": "2026-06-12T08:15:00Z"
    }
  ]
}
```

#### `POST /api/text`

Input:

```json
{
  "text": "spiel swr3",
  "session_id": "local"
}
```

Output: gleiches Response-Schema wie `/api/voice`, aber ohne STT.

### 6.2 Fachliche Endpoints

- `GET /api/timers`
- `POST /api/timers`
- `PATCH /api/timers/{timer_id}`
- `GET /api/shopping-list`
- `POST /api/shopping-list/items`
- `PATCH /api/shopping-list/items/{item_id}`
- `GET /api/radio-presets`
- `GET /api/settings`
- `PATCH /api/settings`

### 6.3 Interne Service Calls

- STT: `POST http://stt:8080/transcribe`
- TTS/Piper: `POST http://tts:8081/speak`
- LLM/Ollama: `POST http://ollama:11434/api/chat`

## 7. Datenmodell fuer den MVP

### `Settings`

- `id`
- `default_radio_preset_id`
- `tts_voice`
- `llm_model`
- `language`

### `ConversationLog`

- `id`
- `session_id`
- `role` (`user`, `assistant`, `system`)
- `text`
- `intent`
- `created_at`

### `Timer`

- `id`
- `label`
- `duration_seconds`
- `start_time`
- `end_time`
- `status` (`running`, `finished`, `cancelled`)

### `ShoppingListItem`

- `id`
- `text`
- `quantity`
- `unit`
- `done`
- `created_at`
- `updated_at`

### `RadioPreset`

- `id`
- `name`
- `aliases`
- `stream_url`
- `is_default`

## 8. Intent-Routing

### 8.1 MVP-Intents

- `play_radio`
- `stop_radio`
- `set_timer`
- `list_timers`
- `shopping_list_add`
- `shopping_list_read`
- `shopping_list_done`
- `start_my_day`
- `free_question`
- `unknown`

### 8.2 Routing-Strategie

1. Text normalisieren: lowercase, Satzzeichen entfernen, deutsche Umlaute tolerant behandeln.
2. Regelbasierte Matcher ausfuehren.
3. Bei eindeutigem Treffer Intent-Handler ausfuehren.
4. Bei unklarem Treffer Rueckfrage erzeugen.
5. Nur bei freien Fragen oder explizitem Chat-Modus Ollama verwenden.

Beispiele:

- `spiel|starte|mach ... <sender>` -> `play_radio`
- `stopp radio|radio aus|pause radio` -> `stop_radio`
- `timer|wecker ... <dauer>` -> `set_timer`
- `fuege|setze|pack ... einkaufsliste` -> `shopping_list_add`
- `was steht ... einkaufsliste` -> `shopping_list_read`
- `starte meinen tag|guten morgen marvin` -> `start_my_day`

## 9. Nicht-funktionale Anforderungen

### 9.1 Latenz

Zielwerte fuer typische kurze Kommandos:

- STT: unter 2 Sekunden.
- Intent-Routing: unter 100 Millisekunden.
- Piper TTS fuer kurze Antworten: unter 1 Sekunde bis Audio verfuegbar ist.
- Ende-zu-Ende: unter 4 Sekunden fuer einfache Kommandos.

Die Latenz ist hardwareabhaengig. Fuer das MVP ist Stabilitaet wichtiger als aggressive Realtime-Optimierung.

### 9.2 Sicherheit und Privacy

- Backend ist nur im lokalen Netz erreichbar oder per einfacher Auth geschuetzt.
- Keine Cloud-LLMs im MVP.
- Keine externen Todo-/Kalender-/Smart-Home-Tokens im MVP.
- Conversation Logs koennen in den Settings deaktiviert oder regelmaessig geloescht werden.

### 9.3 Betrieb

- Start per Docker Compose.
- SQLite-Datei wird als Volume persistiert.
- Radio-Presets und Default-Settings koennen zunaechst aus einer lokalen Konfigurationsdatei seeded werden.
- Fehler von STT, TTS oder LLM werden im UI sichtbar gemacht.

## 10. Roadmap

### Phase 1: Voice-first Basis

- Docker Compose mit `web`, `api`, `stt`, `tts` und `ollama`.
- Webapp mit Push-to-Talk, Textfeld, Log und TTS-Wiedergabe.
- `/api/voice` und `/api/text`.
- STT -> Intent Echo -> Piper TTS -> Audioantwort.

### Phase 2: MVP-Use-Cases

- Regelbasierter Intent-Router.
- Timer.
- Radio-Presets und Web-Player.
- Lokale Einkaufsliste.
- Einfache Start-my-day Routine.

### Phase 3: UX und Stabilisierung

- Frontend-Design anhand von `pagedesign.png` umsetzen.
- Bessere Fehlerzustaende.
- Settings-Seite.
- PWA-Manifest und Home-Screen-Icon.
- Tests fuer Intent-Matcher und API-Responses.

### Phase 4: Optionale Integrationen

- Home Assistant Adapter.
- Todoist Adapter.
- Wetter und Kalender.
- Externe Audio-Ausgabe.

### Phase 5: Erweiterte Voice-Funktionen

- Wake-Word.
- Streaming-STT.
- WebSocket/WebRTC Audio.
- Profile und komplexerer Kontext.

## 11. Architekturentscheidungen

- **Piper bleibt Pflicht:** Marvin ist Voice-first; gesprochene Antworten sind kein optionaler Bonus.
- **SQLite statt Postgres:** Fuer Single-User und lokalen Betrieb reicht SQLite im MVP.
- **Regeln vor LLM:** Bekannte Kommandos muessen schnell und reproduzierbar funktionieren.
- **Webapp ist erstes Ausgabegeraet:** Externe Lautsprecher und HA-Devices kommen spaeter.
- **Adapter spaeter:** Todoist, Home Assistant, Wetter und Kalender werden als spaetere Adapter geplant, nicht im Kern verankert.
- **Textmodus bleibt erhalten:** Er beschleunigt Entwicklung und Tests, ohne die Voice-first-Ausrichtung zu verwaessern.
