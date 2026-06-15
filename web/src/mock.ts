import type { AppStatus, RadioPreset, Settings, ShoppingItem, TimerItem } from "./types";

const now = new Date();
const timerEnd = new Date(now.getTime() + 25 * 60 * 1000).toISOString();

export const mockStatus: AppStatus = {
  api: "unavailable",
  stt: "unavailable",
  tts: "unavailable",
  llm: "unavailable",
};

export const mockRadioPresets: RadioPreset[] = [
  {
    id: "ambient",
    name: "Ambient Currents",
    aliases: ["ambient", "drone zone"],
    stream_url: "",
    is_default: true,
  },
  {
    id: "swr3",
    name: "SWR3",
    aliases: ["swr drei", "swr3"],
    stream_url: "",
    is_default: false,
  },
];

export const mockTimers: TimerItem[] = [
  {
    id: "mock_focus",
    label: "25 Minuten",
    duration_seconds: 1500,
    start_time: now.toISOString(),
    end_time: timerEnd,
    status: "running",
  },
];

export const mockShoppingList: ShoppingItem[] = [
  {
    id: "mock_1",
    text: "Review project architectural plans",
    quantity: null,
    unit: null,
    done: false,
    created_at: now.toISOString(),
    updated_at: now.toISOString(),
  },
  {
    id: "mock_2",
    text: "Confirm appointment with tailor",
    quantity: null,
    unit: null,
    done: false,
    created_at: now.toISOString(),
    updated_at: now.toISOString(),
  },
  {
    id: "mock_3",
    text: "Refill the water reservoir",
    quantity: null,
    unit: null,
    done: false,
    created_at: now.toISOString(),
    updated_at: now.toISOString(),
  },
];

export const mockSettings: Settings = {
  default_radio_preset_id: "ambient",
  tts_voice: "de_DE-thorsten-low",
  llm_model: "qwen2.5:3b",
  language: "de",
};
