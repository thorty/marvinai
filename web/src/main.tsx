import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, resolveApiUrl } from "./api";
import { mockRadioPresets, mockSettings, mockShoppingList, mockStatus, mockTimers } from "./mock";
import type {
  AppStatus,
  AssistantResponse,
  FrontendAction,
  RadioPreset,
  Settings,
  ShoppingItem,
  TimerItem,
  UiMessage,
  VoiceState,
} from "./types";
import "./styles.css";

const SESSION_ID = "local";
const SILENT_AUDIO_URL =
  "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAESsAACJWAAACABAAZGF0YQAAAAA=";
const MICROPHONE_CONSTRAINTS: MediaTrackConstraints = {
  channelCount: 1,
  echoCancellation: false,
  noiseSuppression: false,
  autoGainControl: false,
};

function createMessageId(): string {
  return globalThis.crypto?.randomUUID?.() ?? `message_${Date.now()}_${Math.random().toString(36).slice(2)}`;
}

function microphoneUnavailableReason(): string | null {
  if (!window.isSecureContext) {
    return "Microphone access needs HTTPS or localhost. Open Marvin through https://marvin.local.";
  }
  if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
    return "Microphone capture is not available in this browser.";
  }
  if (typeof MediaRecorder === "undefined") {
    return "MediaRecorder is not available in this browser.";
  }
  return null;
}

function microphoneErrorText(error: unknown): string {
  if (!window.isSecureContext) {
    return "Microphone access needs HTTPS or localhost. Open Marvin through https://marvin.local.";
  }
  if (error instanceof DOMException) {
    if (error.name === "NotAllowedError") {
      return "Microphone permission was denied. Allow microphone access and try again.";
    }
    if (error.name === "NotFoundError") {
      return "No microphone was found for voice recording.";
    }
    if (error.name === "SecurityError") {
      return "Microphone access is blocked by the browser security context.";
    }
  }
  return "The microphone could not be started. Please try again.";
}

async function openMicrophoneStream(): Promise<MediaStream> {
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: MICROPHONE_CONSTRAINTS });
  } catch (error) {
    if (error instanceof DOMException && (error.name === "NotAllowedError" || error.name === "SecurityError")) {
      throw error;
    }
    return navigator.mediaDevices.getUserMedia({ audio: true });
  }
}

function getSupportedRecordingMimeType(): string | undefined {
  const mimeTypes = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
  return mimeTypes.find((mimeType) => MediaRecorder.isTypeSupported(mimeType));
}

function recordingFileName(mimeType: string): string {
  if (mimeType.includes("ogg")) {
    return "marvin-command.ogg";
  }
  if (mimeType.includes("mp4")) {
    return "marvin-command.m4a";
  }
  return "marvin-command.webm";
}

function voiceErrorText(error: AssistantResponse["error"]): string {
  if (!error) {
    return "Die Spracheingabe konnte nicht ausgewertet werden.";
  }
  const messages: Record<string, string> = {
    audio_too_short: "Die Aufnahme war zu kurz.",
    invalid_audio: "Die Aufnahme konnte nicht gelesen werden.",
    stt_empty_transcript: "STT hat keinen Text erkannt.",
    stt_unavailable: "STT ist gerade nicht erreichbar.",
  };
  return messages[error.code] ?? error.message;
}

function formatTime(date: Date): string {
  return new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

function formatDate(date: Date): string {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(date);
}

function formatRemaining(endTime: string): string {
  const remaining = Math.max(0, new Date(endTime).getTime() - Date.now());
  const totalSeconds = Math.ceil(remaining / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

function makeLocalTimer(minutes: number): TimerItem {
  const start = new Date();
  const end = new Date(start.getTime() + minutes * 60 * 1000);
  return {
    id: `local_${minutes}_${start.getTime()}`,
    label: `${minutes} Minuten`,
    duration_seconds: minutes * 60,
    start_time: start.toISOString(),
    end_time: end.toISOString(),
    status: "running",
  };
}

function App() {
  const [now, setNow] = useState(() => new Date());
  const [voiceState, setVoiceState] = useState<VoiceState>("idle");
  const [status, setStatus] = useState<AppStatus>(mockStatus);
  const [settings, setSettings] = useState<Settings>(mockSettings);
  const [radioPresets, setRadioPresets] = useState<RadioPreset[]>(mockRadioPresets);
  const [radioLabel, setRadioLabel] = useState("Ambient Currents");
  const [radioDetail, setRadioDetail] = useState("SomaFM - Drone Zone");
  const [radioBlocked, setRadioBlocked] = useState(false);
  const [radioPlaying, setRadioPlaying] = useState(false);
  const [volume, setVolume] = useState(0.68);
  const [timers, setTimers] = useState<TimerItem[]>(mockTimers);
  const [shoppingList, setShoppingList] = useState<ShoppingItem[]>(mockShoppingList);
  const [inputText, setInputText] = useState("");
  const [lastTranscript, setLastTranscript] = useState("");
  const [lastReply, setLastReply] = useState("Marvin is ready.");
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [isMockMode, setIsMockMode] = useState(true);
  const [highlightList, setHighlightList] = useState(false);
  const [pendingReplyUrl, setPendingReplyUrl] = useState<string | null>(null);
  const micUnavailableReason = microphoneUnavailableReason();
  const micSupported = micUnavailableReason === null;

  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const isStartingRecordingRef = useRef(false);
  const stopRequestedRef = useRef(false);
  const replyAudioRef = useRef<HTMLAudioElement | null>(null);
  const radioAudioRef = useRef<HTMLAudioElement | null>(null);
  const lastRadioUrlRef = useRef("");

  const activeTimer = useMemo(
    () =>
      timers
        .filter((timer) => timer.status === "running" && new Date(timer.end_time).getTime() > now.getTime())
        .sort((a, b) => new Date(a.end_time).getTime() - new Date(b.end_time).getTime())[0],
    [now, timers],
  );

  const lastTimer = useMemo(
    () => [...timers].sort((a, b) => new Date(b.start_time).getTime() - new Date(a.start_time).getTime())[0],
    [timers],
  );

  const incompleteItems = useMemo(() => shoppingList.filter((item) => !item.done), [shoppingList]);
  const visibleShoppingItems = useMemo(
    () =>
      shoppingList
        .filter((item) => !item.done)
        .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
        .slice(0, 8),
    [shoppingList],
  );

  const addMessage = useCallback((level: UiMessage["level"], text: string) => {
    setMessages((current) => [{ id: createMessageId(), level, text }, ...current].slice(0, 3));
  }, []);

  const unlockReplyAudio = useCallback(async () => {
    const audio = replyAudioRef.current;
    if (!audio || audio.dataset.unlocked === "true") {
      return;
    }
    const previousVolume = audio.volume;
    try {
      audio.src = SILENT_AUDIO_URL;
      audio.volume = 0;
      await audio.play();
      audio.pause();
      audio.currentTime = 0;
      audio.dataset.unlocked = "true";
    } catch {
      // Browsers only allow this during a real click/tap. A later gesture can retry.
    } finally {
      audio.volume = previousVolume;
      audio.removeAttribute("src");
      audio.load();
    }
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const nextStatus = await api.getStatus();
      setStatus(nextStatus);
      setIsMockMode(false);
    } catch {
      setStatus(mockStatus);
      setIsMockMode(true);
    }
  }, []);

  const refreshLists = useCallback(async () => {
    try {
      const [presets, timerResponse, listResponse, nextSettings] = await Promise.all([
        api.getRadioPresets(),
        api.getTimers(),
        api.getShoppingList(),
        api.getSettings(),
      ]);
      setRadioPresets(presets.items);
      setTimers(timerResponse.items.length > 0 ? timerResponse.items : []);
      setShoppingList(listResponse.items);
      setSettings(nextSettings);
      setIsMockMode(false);
    } catch {
      setRadioPresets(mockRadioPresets);
      setTimers(mockTimers);
      setShoppingList(mockShoppingList);
      setSettings(mockSettings);
      setIsMockMode(true);
    }
  }, []);

  useEffect(() => {
    refreshStatus();
    refreshLists();
    const clock = window.setInterval(() => setNow(new Date()), 1000);
    const poll = window.setInterval(() => {
      refreshStatus();
      if (!isMockMode) {
        api.getTimers().then((response) => setTimers(response.items)).catch(() => undefined);
      }
    }, 15000);
    return () => {
      window.clearInterval(clock);
      window.clearInterval(poll);
    };
  }, [isMockMode, refreshLists, refreshStatus]);

  useEffect(() => {
    radioAudioRef.current = new Audio();
    radioAudioRef.current.volume = volume;
    replyAudioRef.current = new Audio();
    replyAudioRef.current.addEventListener("ended", () => setVoiceState("idle"));
    replyAudioRef.current.addEventListener("error", () => setVoiceState("idle"));
    return () => {
      radioAudioRef.current?.pause();
      replyAudioRef.current?.pause();
    };
  }, []);

  useEffect(() => {
    if (radioAudioRef.current) {
      radioAudioRef.current.volume = volume;
    }
  }, [volume]);

  const playReplyAudio = useCallback(
    async (url: string | null) => {
      if (!url || !replyAudioRef.current) {
        setVoiceState("idle");
        return;
      }
      replyAudioRef.current.src = resolveApiUrl(url);
      try {
        setVoiceState("speaking");
        await replyAudioRef.current.play();
        setPendingReplyUrl(null);
      } catch {
        setVoiceState("idle");
        setPendingReplyUrl(url);
        addMessage("warning", "Browser blocked Marvin's spoken reply. Press Speak once to replay it.");
      }
    },
    [addMessage],
  );

  const replayPendingReply = useCallback(async () => {
    await unlockReplyAudio();
    await playReplyAudio(pendingReplyUrl);
  }, [pendingReplyUrl, playReplyAudio, unlockReplyAudio]);

  const playRadio = useCallback(
    async (label: string, url: string) => {
      setRadioLabel(label);
      setRadioDetail(url ? "Live stream" : "Mock stream unavailable");
      setRadioBlocked(false);
      lastRadioUrlRef.current = url;

      if (!radioAudioRef.current || !url) {
        setRadioPlaying(false);
        return;
      }

      radioAudioRef.current.pause();
      radioAudioRef.current.src = url;
      try {
        await radioAudioRef.current.play();
        setRadioPlaying(true);
      } catch {
        setRadioPlaying(false);
        setRadioBlocked(true);
        addMessage("warning", "Radio playback needs a click before the browser will start audio.");
      }
    },
    [addMessage],
  );

  const executeActions = useCallback(
    async (actions: FrontendAction[]) => {
      for (const action of actions) {
        if (action.type === "play_audio_stream") {
          await playRadio(action.label, action.url);
        }
        if (action.type === "stop_audio_stream") {
          radioAudioRef.current?.pause();
          setRadioPlaying(false);
          setRadioDetail("Paused");
        }
        if (action.type === "set_timer") {
          setTimers((current) => {
            const next: TimerItem = {
              id: action.timer_id,
              label: `${Math.round(action.duration_seconds / 60)} Minuten`,
              duration_seconds: action.duration_seconds,
              start_time: new Date().toISOString(),
              end_time: action.ends_at,
              status: "running",
            };
            return [next, ...current.filter((timer) => timer.id !== action.timer_id)];
          });
        }
        if (action.type === "show_shopping_list") {
          setHighlightList(true);
          api.getShoppingList().then((response) => setShoppingList(response.items)).catch(() => undefined);
          window.setTimeout(() => setHighlightList(false), 1600);
        }
        if (action.type === "show_message") {
          addMessage(action.level, action.message);
        }
      }
    },
    [addMessage, playRadio],
  );

  const handleAssistantResponse = useCallback(
    async (response: AssistantResponse) => {
      const transcript = response.transcript.trim();
      setLastTranscript(transcript || (response.error ? voiceErrorText(response.error) : ""));
      setLastReply(response.reply_text);
      if (response.error) {
        addMessage("warning", voiceErrorText(response.error));
      }
      if (
        response.intent === "shopping_list_add" ||
        response.intent === "shopping_list_read" ||
        response.intent === "shopping_list_done"
      ) {
        api.getShoppingList().then((listResponse) => setShoppingList(listResponse.items)).catch(() => undefined);
        setHighlightList(true);
        window.setTimeout(() => setHighlightList(false), 1600);
      }
      await executeActions(response.actions);
      await playReplyAudio(response.reply_audio_url ?? null);
    },
    [addMessage, executeActions, playReplyAudio],
  );

  const submitText = useCallback(
    async (text: string) => {
      const command = text.trim();
      if (!command) {
        return;
      }
      setInputText("");
      setVoiceState("processing");
      try {
        const response = await api.sendText(command, SESSION_ID);
        await handleAssistantResponse(response);
      } catch (error) {
        setVoiceState("error");
        setLastTranscript(command);
        setLastReply("I cannot reach the backend yet, but the shell is ready.");
        addMessage("error", error instanceof Error ? error.message : "Backend is unavailable.");
        window.setTimeout(() => setVoiceState("idle"), 1800);
      }
    },
    [addMessage, handleAssistantResponse],
  );

  const startRecording = useCallback(async () => {
    if (!micSupported) {
      setVoiceState("error");
      setLastReply(micUnavailableReason ?? "Microphone capture is not available in this browser.");
      addMessage("error", micUnavailableReason ?? "Microphone capture is not available in this browser.");
      window.setTimeout(() => setVoiceState("idle"), 2400);
      return;
    }
    if (isStartingRecordingRef.current || recorderRef.current?.state === "recording") {
      return;
    }
    isStartingRecordingRef.current = true;
    stopRequestedRef.current = false;
    try {
      await unlockReplyAudio();
      const stream = await openMicrophoneStream();
      chunksRef.current = [];
      const mimeType = getSupportedRecordingMimeType();
      const recorderOptions = mimeType ? { mimeType } : undefined;
      const recorder = new MediaRecorder(stream, recorderOptions);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };
      recorder.onstop = async () => {
        recorderRef.current = null;
        isStartingRecordingRef.current = false;
        stopRequestedRef.current = false;
        stream.getTracks().forEach((track) => track.stop());
        const audioType = recorder.mimeType || mimeType || "audio/webm";
        const audio = new Blob(chunksRef.current, { type: audioType });
        if (audio.size === 0) {
          setVoiceState("idle");
          addMessage("warning", "The microphone did not provide audio. Please try again.");
          return;
        }
        setVoiceState("processing");
        try {
          const response = await api.sendVoice(audio, SESSION_ID, settings.language || "de", recordingFileName(audioType));
          await handleAssistantResponse(response);
        } catch (error) {
          setVoiceState("error");
          setLastReply("Voice capture worked, but Marvin's backend is not responding.");
          addMessage("error", error instanceof Error ? error.message : "Voice request failed.");
          window.setTimeout(() => setVoiceState("idle"), 1800);
        }
      };
      recorder.start(250);
      setVoiceState("recording");
      isStartingRecordingRef.current = false;
      if (stopRequestedRef.current && recorder.state === "recording") {
        try {
          recorder.requestData();
        } catch {
          // Some browsers only allow requestData after the first internal recorder tick.
        }
        recorder.stop();
      }
    } catch (error) {
      recorderRef.current = null;
      isStartingRecordingRef.current = false;
      stopRequestedRef.current = false;
      setVoiceState("error");
      const message = microphoneErrorText(error);
      setLastReply(message);
      addMessage("error", message);
      window.setTimeout(() => setVoiceState("idle"), 1800);
    }
  }, [addMessage, handleAssistantResponse, micSupported, settings.language, unlockReplyAudio]);

  const stopRecording = useCallback(() => {
    stopRequestedRef.current = true;
    if (recorderRef.current?.state === "recording") {
      try {
        recorderRef.current.requestData();
      } catch {
        // Best-effort flush before stop; onstop still receives final data in most browsers.
      }
      recorderRef.current.stop();
    }
  }, []);

  const toggleRecording = useCallback(async () => {
    if (recorderRef.current?.state === "recording" || isStartingRecordingRef.current) {
      stopRecording();
      return;
    }
    if (voiceState === "processing" || voiceState === "speaking") {
      return;
    }
    await startRecording();
  }, [startRecording, stopRecording, voiceState]);

  const toggleRadio = useCallback(() => {
    if (radioPlaying) {
      radioAudioRef.current?.pause();
      setRadioPlaying(false);
      setRadioDetail("Paused");
      return;
    }
    if (lastRadioUrlRef.current) {
      playRadio(radioLabel, lastRadioUrlRef.current);
      return;
    }
    const preset = radioPresets.find((item) => item.id === settings.default_radio_preset_id) ?? radioPresets[0];
    if (preset) {
      playRadio(preset.name, preset.stream_url);
    }
  }, [playRadio, radioLabel, radioPlaying, radioPresets, settings.default_radio_preset_id]);

  const startLocalTimer = useCallback(
    async (minutes: number) => {
      try {
        const timer = isMockMode
          ? makeLocalTimer(minutes)
          : await api.createTimer(minutes * 60, `${minutes} Minuten`);
        setTimers((current) => [timer, ...current.filter((item) => item.id !== timer.id)]);
      } catch {
        setTimers((current) => [makeLocalTimer(minutes), ...current]);
        addMessage("warning", "Backend timer failed, so Marvin started a local visible timer.");
      }
    },
    [addMessage, isMockMode],
  );

  const startTimer = useCallback(async () => {
    const durationSeconds = activeTimer?.duration_seconds ?? lastTimer?.duration_seconds ?? 25 * 60;
    const label = activeTimer?.label ?? lastTimer?.label ?? `${Math.round(durationSeconds / 60)} Minuten`;
    const start = new Date();
    const localTimer: TimerItem = {
      id: `local_${durationSeconds}_${start.getTime()}`,
      label,
      duration_seconds: durationSeconds,
      start_time: start.toISOString(),
      end_time: new Date(start.getTime() + durationSeconds * 1000).toISOString(),
      status: "running",
    };

    try {
      const timer = isMockMode ? localTimer : await api.createTimer(durationSeconds, label);
      setTimers((current) => [timer, ...current.filter((item) => item.id !== timer.id)]);
    } catch {
      setTimers((current) => [localTimer, ...current]);
      addMessage("warning", "Backend timer failed, so Marvin started a local visible timer.");
    }
  }, [activeTimer, addMessage, isMockMode, lastTimer]);

  const stopTimer = useCallback(async () => {
    if (!activeTimer) {
      return;
    }

    setTimers((current) =>
      current.map((timer) => (timer.id === activeTimer.id ? { ...timer, status: "cancelled" } : timer)),
    );

    if (isMockMode) {
      return;
    }

    try {
      const timer = await api.updateTimer(activeTimer.id, "cancelled");
      setTimers((current) => current.map((item) => (item.id === timer.id ? timer : item)));
    } catch {
      addMessage("warning", "Backend timer stop failed, so Marvin stopped the visible timer locally.");
    }
  }, [activeTimer, addMessage, isMockMode]);

  const statusText = {
    idle: "VOICE - READY",
    recording: "LISTENING",
    processing: "THINKING",
    speaking: "SPEAKING",
    error: "ATTENTION",
  }[voiceState];

  return (
    <main className={`app-shell state-${voiceState}`}>
      <section className="panel-stack left-panels" aria-label="Time and audio">
        <article className="utility-panel time-panel">
          <p className="panel-kicker">CURRENT TIME</p>
          <strong className="current-time">{formatTime(now)}</strong>
          <span>{formatDate(now)}</span>
        </article>

        <article className="utility-panel audio-panel">
          <div className="panel-row">
            <p className="panel-kicker">LIVE AUDIO</p>
            <span className={`signal-dot ${radioPlaying ? "on" : ""}`} />
          </div>
          <strong>{radioLabel}</strong>
          <span>{radioBlocked ? "Click play to allow audio" : radioDetail}</span>
          <div className="audio-controls">
            <button className="round-button light" type="button" onClick={toggleRadio} aria-label="Toggle radio">
              {radioPlaying ? "II" : ">"}
            </button>
            <span className="volume-icon" aria-hidden="true">
              -
            </span>
            <input
              aria-label="Radio volume"
              max="1"
              min="0"
              step="0.01"
              type="range"
              value={volume}
              onChange={(event) => setVolume(Number(event.target.value))}
            />
          </div>
        </article>
      </section>

      <section className="center-stage" aria-label="Marvin voice control">
        <button
          className="voice-orb"
          type="button"
          onClick={toggleRecording}
          onContextMenu={(event) => event.preventDefault()}
          aria-label={voiceState === "recording" ? "Stop recording and send to Marvin" : "Start recording for Marvin"}
        >
          <span className="orb-inner">
            <span className="mic-icon" />
          </span>
        </button>
        <h1>Hi, I'm Marvin</h1>
        <p className="command-hint">Try: "set a timer for 10 minutes", "play radio", or "add milk to the list".</p>
        <form
          className="command-form"
          onSubmit={async (event) => {
            event.preventDefault();
            await unlockReplyAudio();
            submitText(inputText);
          }}
        >
          <input
            aria-label="Typed command fallback"
            placeholder="Type a fallback command"
            value={inputText}
            onChange={(event) => setInputText(event.target.value)}
          />
          <button type="submit">Send</button>
        </form>
        {pendingReplyUrl && (
          <button className="speak-button" type="button" onClick={replayPendingReply}>
            Speak
          </button>
        )}
        <div className="assistant-log" aria-live="polite">
          <span>{lastTranscript || "Awaiting your first command"}</span>
          <strong>{lastReply}</strong>
        </div>
        {messages.length > 0 && (
          <div className="messages">
            {messages.map((message) => (
              <p key={message.id} className={`message ${message.level}`}>
                {message.text}
              </p>
            ))}
          </div>
        )}
      </section>

      <section className="panel-stack right-panels" aria-label="Timer and list">
        <article className="utility-panel timer-panel">
          <p className="panel-kicker">TIMER</p>
          <strong className="timer-value">{activeTimer ? formatRemaining(activeTimer.end_time) : "00:00"}</strong>
          <div className="timer-presets" aria-label="Timer presets">
            {[5, 15, 25].map((minutes) => (
              <button key={minutes} type="button" onClick={() => startLocalTimer(minutes)}>
                {minutes}m
              </button>
            ))}
          </div>
          <div className="timer-actions">
            <button className="session-button" type="button" onClick={stopTimer} disabled={!activeTimer}>
              Stop
            </button>
            <button className="session-button" type="button" onClick={startTimer}>
              Start
            </button>
            <button className="round-button" type="button" onClick={refreshLists} aria-label="Refresh timers">
              ↻
            </button>
          </div>
        </article>

        <article className={`utility-panel list-panel ${highlightList ? "highlight" : ""}`}>
          <div className="panel-row">
            <p className="panel-kicker">LIST</p>
            <span>{incompleteItems.length} left</span>
          </div>
          <ul>
            {visibleShoppingItems.map((item) => (
              <li key={item.id}>
                <button
                  aria-label={`Mark ${item.text} ${item.done ? "open" : "done"}`}
                  className={`checkbox ${item.done ? "checked" : ""}`}
                  type="button"
                  onClick={() => {
                    setShoppingList((current) =>
                      current.map((entry) => (entry.id === item.id ? { ...entry, done: !entry.done } : entry)),
                    );
                    if (!isMockMode) {
                      api.updateShoppingItem(item.id, !item.done).catch(() => undefined);
                    }
                  }}
                />
                <span>{item.text}</span>
              </li>
            ))}
          </ul>
          <button className="add-item-button" type="button" onClick={() => submitText("Was steht auf der Einkaufsliste?")}>
            <span>+</span> Add item
          </button>
        </article>
      </section>

      <footer className="bottom-status">
        <span>{micSupported ? "TAP THE ORB TO SPEAK" : "MICROPHONE NEEDS HTTPS OR LOCALHOST"}</span>
        <span className={isMockMode ? "mock" : "online"}>
          {statusText}
          {isMockMode ? " - MOCK" : ""}
        </span>
      </footer>
    </main>
  );
}

createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
