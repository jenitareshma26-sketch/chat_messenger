# PyWhats Desktop Chat (Python + Tkinter + Sockets + SQLite)

A WhatsApp-like desktop chat app with:

- Login / Signup authentication
- Password hashing with PBKDF2
- Remember-me session token support
- Multi-client real-time chat over TCP sockets
- Contact list with last message and time preview
- Typing indicator and online/offline presence
- Persistent chat history (SQLite)
- Light/Dark mode toggle
- Emoji-friendly text messaging

## Project Structure

- `database.py` - SQLite models and query layer
- `server.py` - TCP chat server and message routing
- `client.py` - Socket client + app launcher
- `ui.py` - WhatsApp-style Tkinter GUI

## Requirements

- Python 3.10+
- No external packages required

## Run

### 1) Start the server

```bash
python server.py --host 127.0.0.1 --port 5555
```

### 2) Start one or more clients (new terminal for each)

```bash
python client.py --host 127.0.0.1 --port 5555
```

## Usage Notes

- Create users from the Sign Up tab.
- Login with an existing account from the Login tab.
- Check "Remember me" to auto-login on next launch.
- Open multiple client windows to test live messaging.
- The app stores data in `chat_app.db` (created automatically).

## Optional Customization

- Server DB location:

```bash
python server.py --db my_chat.db
```

- Client session token file:

```bash
python client.py --session my_session.json
```
