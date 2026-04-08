import hashlib
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any


class ChatDatabase:
    """SQLite-backed storage for users, sessions, and messages."""

    def __init__(self, db_path: str = "chat_app.db") -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._create_tables()

    def _create_tables(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                remember_token TEXT,
                avatar_path TEXT,
                is_online INTEGER NOT NULL DEFAULT 0,
                last_seen TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                receiver_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                FOREIGN KEY (sender_id) REFERENCES users(id),
                FOREIGN KEY (receiver_id) REFERENCES users(id)
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                contact_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(user_id, contact_id),
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (contact_id) REFERENCES users(id)
            )
            """
        )
        self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_messages_pair_time
            ON messages(sender_id, receiver_id, timestamp)
            """
        )
        self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_contacts_user
            ON contacts(user_id)
            """
        )
        self._ensure_messages_schema_compatibility()
        self._conn.commit()

    def _ensure_messages_schema_compatibility(self) -> None:
        cols = {
            row["name"]: row
            for row in self._conn.execute("PRAGMA table_info(messages)").fetchall()
        }

        if "message" not in cols and "content" in cols:
            self._conn.execute("ALTER TABLE messages ADD COLUMN message TEXT")
            self._conn.execute("UPDATE messages SET message = content WHERE message IS NULL")

        if "timestamp" not in cols and "created_at" in cols:
            self._conn.execute("ALTER TABLE messages ADD COLUMN timestamp TEXT")
            self._conn.execute("UPDATE messages SET timestamp = created_at WHERE timestamp IS NULL")

        if "content" not in cols and "message" in cols:
            self._conn.execute("ALTER TABLE messages ADD COLUMN content TEXT")
            self._conn.execute("UPDATE messages SET content = message WHERE content IS NULL")

        if "created_at" not in cols and "timestamp" in cols:
            self._conn.execute("ALTER TABLE messages ADD COLUMN created_at TEXT")
            self._conn.execute("UPDATE messages SET created_at = timestamp WHERE created_at IS NULL")

        self._conn.execute("UPDATE messages SET message = content WHERE message IS NULL")
        self._conn.execute("UPDATE messages SET timestamp = created_at WHERE timestamp IS NULL")
        self._conn.execute("UPDATE messages SET content = message WHERE content IS NULL")
        self._conn.execute("UPDATE messages SET created_at = timestamp WHERE created_at IS NULL")

    @staticmethod
    def _utc_now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _hash_password(password: str, salt_hex: str) -> str:
        salt = bytes.fromhex(salt_hex)
        hashed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 240000)
        return hashed.hex()

    def create_user(self, username: str, password: str, display_name: str | None = None) -> dict[str, Any] | None:
        username = username.strip().lower()
        display_name = (display_name or username).strip()
        if not username or not password:
            return None

        salt_hex = os.urandom(16).hex()
        password_hash = self._hash_password(password, salt_hex)
        created_at = self._utc_now_iso()

        try:
            with self._lock:
                cur = self._conn.execute(
                    """
                    INSERT INTO users (username, display_name, password_hash, salt, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (username, display_name, password_hash, salt_hex, created_at),
                )
                self._conn.commit()
                user_id = cur.lastrowid
        except sqlite3.IntegrityError:
            return None

        return self.get_user_by_id(user_id)

    def authenticate_user(self, username: str, password: str) -> dict[str, Any] | None:
        username = username.strip().lower()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username,),
            ).fetchone()

        if not row:
            return None

        expected = row["password_hash"]
        supplied = self._hash_password(password, row["salt"])
        if not secrets.compare_digest(expected, supplied):
            return None

        return self._row_to_user(row)

    def issue_remember_token(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._conn.execute(
                "UPDATE users SET remember_token = ? WHERE id = ?",
                (token, user_id),
            )
            self._conn.commit()
        return token

    def clear_remember_token(self, user_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE users SET remember_token = NULL WHERE id = ?",
                (user_id,),
            )
            self._conn.commit()

    def authenticate_by_token(self, token: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE remember_token = ?",
                (token,),
            ).fetchone()
        if not row:
            return None
        return self._row_to_user(row)

    def set_user_online(self, user_id: int, online: bool) -> None:
        last_seen = None if online else self._utc_now_iso()
        with self._lock:
            self._conn.execute(
                "UPDATE users SET is_online = ?, last_seen = ? WHERE id = ?",
                (1 if online else 0, last_seen, user_id),
            )
            self._conn.commit()

    def save_message(self, sender_id: int, receiver_id: int, content: str) -> dict[str, Any]:
        created_at = self._utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO messages (sender_id, receiver_id, message, timestamp, content, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (sender_id, receiver_id, content, created_at, content, created_at),
            )
            self._conn.commit()
            msg_id = cur.lastrowid
        return {
            "id": msg_id,
            "sender_id": sender_id,
            "receiver_id": receiver_id,
            "content": content,
            "created_at": created_at,
        }

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        username = username.strip().lower()
        if not username:
            return None
        with self._lock:
            row = self._conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if not row:
            return None
        return self._row_to_user(row)

    def add_contact_by_username(self, user_id: int, username: str) -> tuple[bool, str, dict[str, Any] | None]:
        target = self.get_user_by_username(username)
        if not target:
            return (False, "User not found", None)

        target_id = int(target["id"])
        if target_id == user_id:
            return (False, "You cannot add yourself", None)

        try:
            with self._lock:
                self._conn.execute(
                    """
                    INSERT INTO contacts (user_id, contact_id, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (user_id, target_id, self._utc_now_iso()),
                )
                self._conn.commit()
        except sqlite3.IntegrityError:
            return (False, "Already added", None)

        return (True, "Contact added", target)

    def is_contact(self, user_id: int, contact_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM contacts WHERE user_id = ? AND contact_id = ? LIMIT 1",
                (user_id, contact_id),
            ).fetchone()
        return row is not None

    def remove_contact(self, user_id: int, contact_id: int) -> tuple[bool, str]:
        if contact_id <= 0:
            return (False, "Invalid contact")

        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM contacts WHERE user_id = ? AND contact_id = ?",
                (user_id, contact_id),
            )
            self._conn.commit()

        if cur.rowcount <= 0:
            return (False, "Contact not found")
        return (True, "Contact removed")

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            return None
        return self._row_to_user(row)

    def get_contacts(self, current_user_id: int, search: str = "") -> list[dict[str, Any]]:
        search = search.strip().lower()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT u.id, u.username, u.display_name, u.is_online, u.last_seen, u.avatar_path
                FROM contacts c
                JOIN users u ON u.id = c.contact_id
                WHERE c.user_id = ?
                """,
                (current_user_id,),
            ).fetchall()

            contacts: list[dict[str, Any]] = []
            for row in rows:
                if search and search not in row["display_name"].lower() and search not in row["username"].lower():
                    continue

                last_msg = self._conn.execute(
                    """
                    SELECT message, timestamp
                    FROM messages
                    WHERE (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?)
                    ORDER BY id DESC
                    LIMIT 1
                    """,
                    (current_user_id, row["id"], row["id"], current_user_id),
                ).fetchone()

                contacts.append(
                    {
                        "id": row["id"],
                        "username": row["username"],
                        "display_name": row["display_name"],
                        "is_online": bool(row["is_online"]),
                        "last_seen": row["last_seen"],
                        "avatar_path": row["avatar_path"],
                        "last_message": last_msg["message"] if last_msg else "",
                        "last_message_time": last_msg["timestamp"] if last_msg else None,
                    }
                )

        contacts.sort(key=lambda c: c["last_message_time"] or "", reverse=True)
        return contacts

    def get_conversation(self, user_a: int, user_b: int, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, sender_id, receiver_id, message, timestamp
                FROM messages
                WHERE (sender_id = ? AND receiver_id = ?) OR (sender_id = ? AND receiver_id = ?)
                ORDER BY id DESC
                LIMIT ?
                """,
                (user_a, user_b, user_b, user_a, limit),
            ).fetchall()

        messages = [
            {
                "id": row["id"],
                "sender_id": row["sender_id"],
                "receiver_id": row["receiver_id"],
                "content": row["message"],
                "created_at": row["timestamp"],
            }
            for row in reversed(rows)
        ]
        return messages

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "avatar_path": row["avatar_path"],
            "is_online": bool(row["is_online"]),
            "last_seen": row["last_seen"],
        }
