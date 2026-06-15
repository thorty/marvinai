export type VoiceState = "idle" | "recording" | "processing" | "speaking" | "error";

export type DependencyStatus = "ok" | "degraded" | "unavailable";

export type AppStatus = {
  api: DependencyStatus;
  stt: DependencyStatus;
  tts: DependencyStatus;
  llm: DependencyStatus;
};

export type AssistantIntent =
  | "play_radio"
  | "stop_radio"
  | "set_timer"
  | "list_timers"
  | "shopping_list_add"
  | "shopping_list_read"
  | "shopping_list_done"
  | "start_my_day"
  | "free_question"
  | "unknown";

export type FrontendAction =
  | { type: "play_audio_stream"; label: string; url: string }
  | { type: "stop_audio_stream" }
  | { type: "set_timer"; timer_id: string; duration_seconds: number; ends_at: string }
  | { type: "show_shopping_list" }
  | { type: "show_message"; level: "info" | "warning" | "error"; message: string };

export type AssistantResponse = {
  session_id: string;
  transcript: string;
  intent: AssistantIntent;
  reply_text: string;
  reply_audio_url?: string | null;
  actions: FrontendAction[];
  error?: AssistantError | null;
};

export type AssistantError = {
  code: string;
  message: string;
};

export type RadioPreset = {
  id: string;
  name: string;
  aliases: string[];
  stream_url: string;
  is_default: boolean;
};

export type TimerItem = {
  id: string;
  label: string;
  duration_seconds: number;
  start_time: string;
  end_time: string;
  status: "running" | "finished" | "cancelled";
};

export type ShoppingItem = {
  id: string;
  text: string;
  quantity: number | null;
  unit: string | null;
  done: boolean;
  created_at: string;
  updated_at: string;
};

export type Settings = {
  default_radio_preset_id: string;
  tts_voice: string;
  llm_model: string;
  language: string;
};

export type UiMessage = {
  id: string;
  level: "info" | "warning" | "error";
  text: string;
};
