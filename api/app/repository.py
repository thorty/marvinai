from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .config import Settings, sqlite_path
from .schemas import AppSettings, RadioPreset, ShoppingItem, Timer


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso_z(value: datetime) -> str:
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Repository:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.db_path = sqlite_path(settings.database_url)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    default_radio_preset_id TEXT NOT NULL,
                    tts_voice TEXT NOT NULL,
                    llm_model TEXT NOT NULL,
                    language TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS radio_presets (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    aliases_json TEXT NOT NULL,
                    stream_url TEXT NOT NULL,
                    is_default INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS timers (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    duration_seconds INTEGER NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    status TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS shopping_items (
                    id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    quantity REAL,
                    unit TEXT,
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._seed_radio_presets(conn)
            conn.execute(
                """
                INSERT OR IGNORE INTO settings
                    (id, default_radio_preset_id, tts_voice, llm_model, language)
                VALUES (1, ?, ?, ?, ?)
                """,
                (
                    "swr3",
                    self.settings.default_tts_voice,
                    self.settings.ollama_model,
                    self.settings.default_language,
                ),
            )

    def _seed_radio_presets(self, conn: sqlite3.Connection) -> None:
        count = conn.execute("SELECT COUNT(*) FROM radio_presets").fetchone()[0]
        if count:
            return
        presets = [
            ("swr3", "SWR3", ["swr3", "swr drei", "ess weh er drei"], "https://liveradio.swr.de/sw282p3/swr3/play.mp3", 1),
            (
                "dlfnova",
                "Deutschlandfunk Nova",
                ["deutschlandfunk nova", "dlf nova", "nova"],
                "https://st03.sslstream.dlf.de/dlf/03/128/mp3/stream.mp3",
                0,
            ),
            ("dlf", "Deutschlandfunk", ["deutschlandfunk", "dlf"], "https://st01.sslstream.dlf.de/dlf/01/128/mp3/stream.mp3", 0),
        ]
        conn.executemany(
            """
            INSERT INTO radio_presets (id, name, aliases_json, stream_url, is_default)
            VALUES (?, ?, ?, ?, ?)
            """,
            [(id_, name, json.dumps(aliases), url, default) for id_, name, aliases, url, default in presets],
        )

    def get_settings(self) -> AppSettings:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
        return AppSettings(**dict(row))

    def update_settings(self, **values: str | None) -> AppSettings:
        updates = {key: value for key, value in values.items() if value is not None}
        if updates:
            columns = ", ".join(f"{key} = ?" for key in updates)
            with self.connect() as conn:
                conn.execute(f"UPDATE settings SET {columns} WHERE id = 1", tuple(updates.values()))
                if "default_radio_preset_id" in updates:
                    conn.execute("UPDATE radio_presets SET is_default = CASE WHEN id = ? THEN 1 ELSE 0 END", (updates["default_radio_preset_id"],))
        return self.get_settings()

    def list_radio_presets(self) -> list[RadioPreset]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM radio_presets ORDER BY is_default DESC, name ASC").fetchall()
        return [self._radio_from_row(row) for row in rows]

    def get_radio_preset(self, preset_id: str) -> RadioPreset | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM radio_presets WHERE id = ?", (preset_id,)).fetchone()
        return self._radio_from_row(row) if row else None

    def find_radio_preset(self, text: str) -> RadioPreset | None:
        normalized = text.casefold()
        matches: list[tuple[int, RadioPreset]] = []
        for preset in self.list_radio_presets():
            names = [preset.name, preset.id, *preset.aliases]
            for alias in names:
                alias_normalized = alias.casefold()
                if alias_normalized in normalized:
                    matches.append((len(alias_normalized), preset))
        if not matches:
            return None
        return sorted(matches, key=lambda match: match[0], reverse=True)[0][1]

    def default_radio_preset(self) -> RadioPreset | None:
        settings = self.get_settings()
        return self.get_radio_preset(settings.default_radio_preset_id) or (self.list_radio_presets() or [None])[0]

    def _radio_from_row(self, row: sqlite3.Row) -> RadioPreset:
        return RadioPreset(
            id=row["id"],
            name=row["name"],
            aliases=json.loads(row["aliases_json"]),
            stream_url=row["stream_url"],
            is_default=bool(row["is_default"]),
        )

    def create_timer(self, duration_seconds: int, label: str | None = None) -> Timer:
        now = utc_now()
        end = now + timedelta(seconds=duration_seconds)
        timer = Timer(
            id=f"timer_{uuid.uuid4().hex[:10]}",
            label=label or self.duration_label(duration_seconds),
            duration_seconds=duration_seconds,
            start_time=iso_z(now),
            end_time=iso_z(end),
            status="running",
        )
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO timers (id, label, duration_seconds, start_time, end_time, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (timer.id, timer.label, timer.duration_seconds, timer.start_time, timer.end_time, timer.status),
            )
        return timer

    def list_timers(self) -> list[Timer]:
        self.mark_expired_timers()
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM timers ORDER BY end_time ASC").fetchall()
        return [Timer(**dict(row)) for row in rows]

    def update_timer(self, timer_id: str, status: str) -> Timer | None:
        with self.connect() as conn:
            conn.execute("UPDATE timers SET status = ? WHERE id = ?", (status, timer_id))
            row = conn.execute("SELECT * FROM timers WHERE id = ?", (timer_id,)).fetchone()
        return Timer(**dict(row)) if row else None

    def mark_expired_timers(self) -> None:
        now = iso_z(utc_now())
        with self.connect() as conn:
            conn.execute("UPDATE timers SET status = 'finished' WHERE status = 'running' AND end_time <= ?", (now,))

    @staticmethod
    def duration_label(duration_seconds: int) -> str:
        if duration_seconds % 60 == 0 and duration_seconds >= 60:
            minutes = duration_seconds // 60
            return f"{minutes} Minute{'n' if minutes != 1 else ''}"
        return f"{duration_seconds} Sekunden"

    def list_shopping_items(self) -> list[ShoppingItem]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM shopping_items ORDER BY done ASC, created_at ASC").fetchall()
        return [self._shopping_from_row(row) for row in rows]

    def create_shopping_item(self, text: str, quantity: float | None = None, unit: str | None = None) -> ShoppingItem:
        now = iso_z(utc_now())
        item = ShoppingItem(
            id=f"item_{uuid.uuid4().hex[:10]}",
            text=text.strip(),
            quantity=quantity,
            unit=unit,
            done=False,
            created_at=now,
            updated_at=now,
        )
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO shopping_items (id, text, quantity, unit, done, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (item.id, item.text, item.quantity, item.unit, int(item.done), item.created_at, item.updated_at),
            )
        return item

    def update_shopping_item(
        self,
        item_id: str,
        done: bool | None = None,
        text: str | None = None,
        quantity: float | None = None,
        unit: str | None = None,
    ) -> ShoppingItem | None:
        now = iso_z(utc_now())
        updates: dict[str, object] = {"updated_at": now}
        if done is not None:
            updates["done"] = int(done)
        if text is not None:
            updates["text"] = text.strip()
        if quantity is not None:
            updates["quantity"] = quantity
        if unit is not None:
            updates["unit"] = unit
        columns = ", ".join(f"{key} = ?" for key in updates)
        with self.connect() as conn:
            conn.execute(f"UPDATE shopping_items SET {columns} WHERE id = ?", (*updates.values(), item_id))
            row = conn.execute("SELECT * FROM shopping_items WHERE id = ?", (item_id,)).fetchone()
        return self._shopping_from_row(row) if row else None

    def mark_shopping_done_by_text(self, item_text: str) -> ShoppingItem | None:
        normalized = item_text.casefold().strip()
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM shopping_items WHERE done = 0 ORDER BY created_at ASC").fetchall()
        for row in rows:
            if row["text"].casefold() in normalized or normalized in row["text"].casefold():
                return self.update_shopping_item(row["id"], True)
        return None

    def _shopping_from_row(self, row: sqlite3.Row) -> ShoppingItem:
        data = dict(row)
        data["done"] = bool(data["done"])
        return ShoppingItem(**data)
