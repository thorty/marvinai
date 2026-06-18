import type {
  AppStatus,
  AssistantResponse,
  RadioPreset,
  Settings,
  ShoppingItem,
  TimerItem,
} from "./types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:18080").replace(/\/$/, "");

type ApiErrorDetail = {
  detail?: {
    code?: string;
    message?: string;
  };
};

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(resolveApiUrl(path), {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let message = `Request failed with ${response.status}`;
    try {
      const error = (await response.json()) as ApiErrorDetail;
      message = error.detail?.message ?? message;
    } catch {
      // Keep the generic message when the server does not return JSON.
    }
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export function resolveApiUrl(pathOrUrl: string): string {
  if (/^https?:\/\//i.test(pathOrUrl)) {
    return pathOrUrl;
  }
  const path = pathOrUrl.startsWith("/") ? pathOrUrl : `/${pathOrUrl}`;
  if (!API_BASE_URL) {
    return path;
  }
  if (API_BASE_URL.endsWith("/api") && path.startsWith("/api/")) {
    return `${API_BASE_URL}${path.slice("/api".length)}`;
  }
  return `${API_BASE_URL}${path}`;
}

export const api = {
  baseUrl: API_BASE_URL,

  getHealth(): Promise<{ status: "ok"; service: "marvin-api" }> {
    return requestJson<{ status: "ok"; service: "marvin-api" }>("/health");
  },

  getStatus(): Promise<AppStatus> {
    return requestJson<AppStatus>("/api/status");
  },

  sendText(text: string, sessionId = "local"): Promise<AssistantResponse> {
    return requestJson<AssistantResponse>("/api/text", {
      method: "POST",
      body: JSON.stringify({ text, session_id: sessionId }),
    });
  },

  sendVoice(audio: Blob, sessionId = "local", language = "de", fileName = "marvin-command.webm"): Promise<AssistantResponse> {
    const form = new FormData();
    form.append("audio", audio, fileName);
    form.append("session_id", sessionId);
    form.append("language", language);

    return requestJson<AssistantResponse>("/api/voice", {
      method: "POST",
      body: form,
    });
  },

  getRadioPresets(): Promise<{ items: RadioPreset[] }> {
    return requestJson<{ items: RadioPreset[] }>("/api/radio-presets");
  },

  getTimers(): Promise<{ items: TimerItem[] }> {
    return requestJson<{ items: TimerItem[] }>("/api/timers");
  },

  createTimer(durationSeconds: number, label: string): Promise<TimerItem> {
    return requestJson<TimerItem>("/api/timers", {
      method: "POST",
      body: JSON.stringify({ duration_seconds: durationSeconds, label }),
    });
  },

  updateTimer(timerId: string, status: TimerItem["status"]): Promise<TimerItem> {
    return requestJson<TimerItem>(`/api/timers/${encodeURIComponent(timerId)}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  },

  getShoppingList(): Promise<{ items: ShoppingItem[] }> {
    return requestJson<{ items: ShoppingItem[] }>("/api/shopping-list");
  },

  createShoppingItem(text: string, quantity: number | null = null, unit: string | null = null): Promise<ShoppingItem> {
    return requestJson<ShoppingItem>("/api/shopping-list/items", {
      method: "POST",
      body: JSON.stringify({ text, quantity, unit }),
    });
  },

  updateShoppingItem(itemId: string, done: boolean): Promise<ShoppingItem> {
    return requestJson<ShoppingItem>(`/api/shopping-list/items/${encodeURIComponent(itemId)}`, {
      method: "PATCH",
      body: JSON.stringify({ done }),
    });
  },

  getSettings(): Promise<Settings> {
    return requestJson<Settings>("/api/settings");
  },

  updateSettings(settings: Partial<Settings>): Promise<Settings> {
    return requestJson<Settings>("/api/settings", {
      method: "PATCH",
      body: JSON.stringify(settings),
    });
  },
};
