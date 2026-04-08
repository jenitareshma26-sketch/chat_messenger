from __future__ import annotations

import argparse
import json
import queue
import socket
import threading
from pathlib import Path
from typing import Any

from ui import ChatUI


class ChatClient:
    def __init__(self, host: str, port: int, session_file: str = "session.json") -> None:
        self.host = host
        self.port = port
        self.session_file = Path(session_file)

        self.sock: socket.socket | None = None
        self.recv_file = None
        self.send_lock = threading.Lock()
        self.events: queue.Queue[dict[str, Any]] = queue.Queue()
        self.listener_thread: threading.Thread | None = None
        self.running = False
        self.connected = False
        self.on_disconnect = None

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((self.host, self.port))
        self.recv_file = self.sock.makefile("r", encoding="utf-8", newline="\n")
        self.running = True
        self.connected = True

        self.listener_thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.listener_thread.start()

    def _listen_loop(self) -> None:
        try:
            while self.running and self.recv_file:
                line = self.recv_file.readline()
                if not line:
                    break
                try:
                    packet = json.loads(line)
                    self.events.put(packet)
                except json.JSONDecodeError:
                    continue
        except (ConnectionError, OSError):
            pass
        finally:
            self.connected = False
            self.running = False
            if self.on_disconnect:
                self.on_disconnect()

    def send(self, event: str, data: dict[str, Any]) -> None:
        if not self.connected or not self.sock:
            return
        payload = json.dumps({"event": event, "data": data}, ensure_ascii=False) + "\n"
        raw = payload.encode("utf-8")
        with self.send_lock:
            try:
                self.sock.sendall(raw)
            except OSError:
                self.connected = False

    def poll_event(self) -> dict[str, Any] | None:
        try:
            return self.events.get_nowait()
        except queue.Empty:
            return None

    def signup(self, username: str, password: str, display_name: str, remember: bool) -> None:
        self.send(
            "signup",
            {
                "username": username,
                "password": password,
                "display_name": display_name,
                "remember": remember,
            },
        )

    def login(self, username: str, password: str, remember: bool) -> None:
        self.send(
            "login",
            {
                "username": username,
                "password": password,
                "remember": remember,
            },
        )

    def try_resume_session(self) -> None:
        token = self.load_session_token()
        if token:
            self.send("resume_session", {"token": token})

    def save_session_token(self, token: str) -> None:
        if token:
            self.session_file.write_text(json.dumps({"token": token}), encoding="utf-8")
        else:
            if self.session_file.exists():
                self.session_file.unlink(missing_ok=True)

    def load_session_token(self) -> str:
        if not self.session_file.exists():
            return ""
        try:
            data = json.loads(self.session_file.read_text(encoding="utf-8"))
            return str(data.get("token", ""))
        except (json.JSONDecodeError, OSError):
            return ""

    def fetch_contacts(self, search: str) -> None:
        self.send("fetch_contacts", {"search": search})

    def add_contact(self, username: str) -> None:
        self.send("add_contact", {"username": username})

    def remove_contact(self, contact_id: int) -> None:
        self.send("remove_contact", {"contact_id": contact_id})

    def fetch_history(self, with_user_id: int) -> None:
        self.send("fetch_history", {"with_user_id": with_user_id})

    def send_message(self, to_user_id: int, content: str) -> None:
        self.send("send_message", {"to_user_id": to_user_id, "content": content})

    def send_typing(self, to_user_id: int, is_typing: bool) -> None:
        self.send("typing", {"to_user_id": to_user_id, "is_typing": is_typing})

    def logout(self) -> None:
        self.save_session_token("")
        self.send("logout", {})

    def close(self) -> None:
        self.running = False
        self.connected = False
        if self.recv_file:
            try:
                self.recv_file.close()
            except OSError:
                pass
            self.recv_file = None
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


def main() -> None:
    parser = argparse.ArgumentParser(description="WhatsApp-like Python chat client")
    parser.add_argument("--host", default="127.0.0.1", help="Server host")
    parser.add_argument("--port", type=int, default=5555, help="Server port")
    parser.add_argument("--session", default="session.json", help="Local session token file")
    args = parser.parse_args()

    client = ChatClient(host=args.host, port=args.port, session_file=args.session)
    client.connect()

    ui = ChatUI(client)
    ui.after(300, client.try_resume_session)
    ui.run()


if __name__ == "__main__":
    main()
