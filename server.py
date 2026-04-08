import argparse
import json
import logging
import socket
import threading
from typing import Any

from database import ChatDatabase


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("chat-server")


class ClientSession:
    def __init__(self, sock: socket.socket, address: tuple[str, int], server: "ChatServer") -> None:
        self.sock = sock
        self.address = address
        self.server = server
        self.file = sock.makefile("r", encoding="utf-8", newline="\n")
        self.send_lock = threading.Lock()
        self.user: dict[str, Any] | None = None
        self.alive = True

    def send(self, event: str, payload: dict[str, Any]) -> bool:
        message = {"event": event, "data": payload}
        raw = json.dumps(message, ensure_ascii=False) + "\n"
        with self.send_lock:
            try:
                self.sock.sendall(raw.encode("utf-8"))
                return True
            except OSError:
                self.alive = False
                return False

    def close(self) -> None:
        if not self.alive:
            return
        self.alive = False
        try:
            self.file.close()
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class ChatServer:
    def __init__(self, host: str, port: int, db_path: str = "chat_app.db") -> None:
        self.host = host
        self.port = port
        self.db = ChatDatabase(db_path)
        self.server_sock: socket.socket | None = None
        self.online_users: dict[int, ClientSession] = {}
        self.lock = threading.RLock()

    def start(self) -> None:
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.bind((self.host, self.port))
        self.server_sock.listen(128)
        logger.info("Chat server listening on %s:%s", self.host, self.port)

        while True:
            try:
                client_sock, addr = self.server_sock.accept()
                session = ClientSession(client_sock, addr, self)
                thread = threading.Thread(target=self._handle_client, args=(session,), daemon=True)
                thread.start()
            except OSError as exc:
                # Keep server alive even if accept() has intermittent socket failures.
                logger.exception("Accept loop error: %s", exc)

    def _handle_client(self, session: ClientSession) -> None:
        logger.info("Client connected from %s", session.address)
        try:
            while session.alive:
                line = session.file.readline()
                if not line:
                    break

                try:
                    message = json.loads(line)
                    event = message.get("event", "")
                    data = message.get("data", {})
                except json.JSONDecodeError:
                    session.send("error", {"message": "Invalid JSON payload."})
                    continue

                if event in {"signup", "login", "resume_session"}:
                    self._handle_auth(session, event, data)
                    continue

                if session.user is None:
                    session.send("auth_error", {"message": "Authenticate first."})
                    continue

                logger.info("Event '%s' from user_id=%s", event, session.user.get("id"))

                self._route_authenticated_event(session, event, data)
        except (ConnectionResetError, OSError):
            pass
        finally:
            self._disconnect_session(session)

    def _handle_auth(self, session: ClientSession, event: str, data: dict[str, Any]) -> None:
        if event == "signup":
            username = str(data.get("username", ""))
            password = str(data.get("password", ""))
            display_name = str(data.get("display_name", "")).strip() or username

            if len(username) < 3 or len(password) < 4:
                session.send("auth_error", {"message": "Username or password is too short."})
                return

            user = self.db.create_user(username=username, password=password, display_name=display_name)
            if not user:
                session.send("auth_error", {"message": "Username already exists."})
                return

            self._finish_auth(session, user, remember=bool(data.get("remember")))
            return

        if event == "login":
            username = str(data.get("username", ""))
            password = str(data.get("password", ""))
            user = self.db.authenticate_user(username, password)
            if not user:
                session.send("auth_error", {"message": "Invalid credentials."})
                return

            self._finish_auth(session, user, remember=bool(data.get("remember")))
            return

        if event == "resume_session":
            token = str(data.get("token", ""))
            if not token:
                session.send("auth_error", {"message": "Session token missing."})
                return

            user = self.db.authenticate_by_token(token)
            if not user:
                session.send("auth_error", {"message": "Session expired. Please login again."})
                return

            self._finish_auth(session, user, remember=True)

    def _finish_auth(self, session: ClientSession, user: dict[str, Any], remember: bool) -> None:
        user_id = int(user["id"])

        with self.lock:
            old_session = self.online_users.get(user_id)
            if old_session and old_session is not session:
                old_session.send("force_logout", {"message": "Logged in from another device."})
                old_session.close()
            self.online_users[user_id] = session

        session.user = user
        self.db.set_user_online(user_id, True)

        remember_token = self.db.issue_remember_token(user_id) if remember else ""
        if not remember:
            self.db.clear_remember_token(user_id)

        session.send(
            "auth_ok",
            {
                "user": user,
                "remember_token": remember_token,
            },
        )

        self._send_contacts(session)
        self._broadcast_presence(user_id, True)

    def _route_authenticated_event(self, session: ClientSession, event: str, data: dict[str, Any]) -> None:
        if event == "add_contact":
            self._add_contact(session, str(data.get("username", "")))
            return

        if event == "remove_contact":
            self._remove_contact(session, int(data.get("contact_id", 0)))
            return

        if event == "fetch_contacts":
            self._send_contacts(session, search=str(data.get("search", "")))
            return

        if event == "fetch_history":
            self._send_history(session, int(data.get("with_user_id", 0)))
            return

        if event == "send_message":
            self._send_message(session, data)
            return

        if event == "typing":
            self._forward_typing(session, data)
            return

        if event == "logout":
            self._logout(session)
            return

        session.send("error", {"message": f"Unknown event: {event}"})

    def _add_contact(self, session: ClientSession, username: str) -> None:
        if not session.user:
            return
        user_id = int(session.user["id"])
        ok, message, contact = self.db.add_contact_by_username(user_id, username)
        session.send(
            "add_contact_result",
            {
                "success": ok,
                "message": message,
                "contact": contact,
            },
        )
        if ok:
            self._send_contacts(session)

    def _remove_contact(self, session: ClientSession, contact_id: int) -> None:
        if not session.user:
            return
        user_id = int(session.user["id"])
        ok, message = self.db.remove_contact(user_id, contact_id)
        session.send(
            "remove_contact_result",
            {
                "success": ok,
                "message": message,
                "contact_id": contact_id,
            },
        )
        if ok:
            self._send_contacts(session)

    def _send_contacts(self, session: ClientSession, search: str = "") -> None:
        if not session.user:
            return
        user_id = int(session.user["id"])
        contacts = self.db.get_contacts(user_id, search=search)
        session.send("contacts", {"contacts": contacts})

    def _send_history(self, session: ClientSession, with_user_id: int) -> None:
        if not session.user or with_user_id <= 0:
            return
        user_id = int(session.user["id"])
        if not self.db.is_contact(user_id, with_user_id):
            session.send("error", {"message": "Contact not in your list."})
            return
        history = self.db.get_conversation(user_id, with_user_id, limit=300)
        session.send("history", {"with_user_id": with_user_id, "messages": history})

    def _send_message(self, session: ClientSession, data: dict[str, Any]) -> None:
        if not session.user:
            return
        sender_id = int(session.user["id"])
        receiver_id = int(data.get("to_user_id", 0))
        content = str(data.get("content", "")).strip()
        if receiver_id <= 0 or not content:
            return
        if not self.db.is_contact(sender_id, receiver_id):
            session.send("error", {"message": "Add this user to contacts first."})
            return

        stored = self.db.save_message(sender_id, receiver_id, content)
        logger.info("Message %s -> %s: %s", sender_id, receiver_id, content[:80])
        envelope = {
            "message": stored,
        }

        # Send message to sender and receiver to keep both UIs in sync.
        session.send("message", envelope)
        target = self._get_online_session(receiver_id)
        if target:
            target.send("message", envelope)

        self._send_contacts(session)
        if target:
            self._send_contacts(target)

    def _forward_typing(self, session: ClientSession, data: dict[str, Any]) -> None:
        if not session.user:
            return
        target_id = int(data.get("to_user_id", 0))
        is_typing = bool(data.get("is_typing", False))
        from_user_id = int(session.user["id"])
        target = self._get_online_session(target_id)
        if target:
            target.send("typing", {"from_user_id": from_user_id, "is_typing": is_typing})
            logger.info("Typing relay %s -> %s (%s)", from_user_id, target_id, is_typing)

    def _logout(self, session: ClientSession) -> None:
        user_id = int(session.user["id"]) if session.user else 0
        if user_id:
            self.db.clear_remember_token(user_id)
        session.close()

    def _disconnect_session(self, session: ClientSession) -> None:
        user_id = int(session.user["id"]) if session.user else 0

        if user_id:
            with self.lock:
                existing = self.online_users.get(user_id)
                if existing is session:
                    self.online_users.pop(user_id, None)
                    self.db.set_user_online(user_id, False)
                    self._broadcast_presence(user_id, False)

        session.close()
        logger.info("Client disconnected from %s", session.address)

    def _broadcast_presence(self, user_id: int, is_online: bool) -> None:
        payload = {
            "user_id": user_id,
            "is_online": is_online,
            "last_seen": None,
        }
        if not is_online:
            user = self.db.get_user_by_id(user_id)
            payload["last_seen"] = user["last_seen"] if user else None

        with self.lock:
            sessions = list(self.online_users.values())

        for sess in sessions:
            try:
                sess.send("presence", payload)
                self._send_contacts(sess)
            except OSError:
                continue

    def _get_online_session(self, user_id: int) -> ClientSession | None:
        with self.lock:
            return self.online_users.get(user_id)


def main() -> None:
    parser = argparse.ArgumentParser(description="WhatsApp-like Python chat server")
    parser.add_argument("--host", default="0.0.0.0", help="Server host")
    parser.add_argument("--port", type=int, default=5555, help="Server port")
    parser.add_argument("--db", default="chat_app.db", help="SQLite database path")
    args = parser.parse_args()

    server = ChatServer(host=args.host, port=args.port, db_path=args.db)
    server.start()


if __name__ == "__main__":
    main()
