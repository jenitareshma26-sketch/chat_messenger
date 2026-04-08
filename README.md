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
- `client.py` - Socket client + launcher and connection handling
- `ui.py` - WhatsApp-style Tkinter GUI
- `config.json` - client-side server host/port configuration

## Requirements

- Python 3.10+
- No external packages required

## Configuration File

`config.json` is used by the client as default connection target.

```json
{
	"host": "127.0.0.1",
	"port": 5555
}
```

- For LAN: set host to server machine IP, e.g. `192.168.1.50`
- For internet via Ngrok TCP tunnel: set host/port from Ngrok output

## Run

### 1) Start the server

The server is bound to all interfaces by default (`0.0.0.0`) so LAN clients can connect.

```bash
python server.py --host 0.0.0.0 --port 5555
```

### 2) Start one or more clients

```bash
python client.py
```

In the login window:

- Enter Server IP/Host and Port
- Click **Connect**
- Status label shows `Connected` / `Disconnected`
- Then use Login/Sign Up

You can still override via CLI if needed:

```bash
python client.py --host 192.168.1.50 --port 5555 --session session1.json
```

## Multi-System Usage

### A) Same WiFi / LAN

1. Run server on machine A.
2. Find machine A IP (`ipconfig` on Windows), e.g. `192.168.1.50`.
3. On machine B/C clients, connect to host `192.168.1.50`, port `5555`.

### B) Different Networks using Ngrok (TCP)

1. Run server locally: `python server.py --host 0.0.0.0 --port 5555`
2. Start tunnel:

```bash
ngrok tcp 5555
```

3. Ngrok prints a forwarding address like `0.tcp.ngrok.io:17823`.
4. Set client host to `0.tcp.ngrok.io` and port to `17823`.

## Firewall Notes

If clients cannot connect, allow server port through firewall.

Windows example (run as Administrator):

```powershell
netsh advfirewall firewall add rule name="PyWhats 5555" dir=in action=allow protocol=TCP localport=5555
```

## Packaging Client (No Python Needed on Client Machine)

Install PyInstaller:

```bash
pip install pyinstaller
```

Build executable:

```bash
pyinstaller --onefile client.py
```

Output executable is under `dist/`.

If you want no console window for GUI app:

```bash
pyinstaller --onefile --windowed client.py
```

## Notes

- `chat_app.db` is created automatically on the server machine.
- Server logs include client connections, events, and routed messages.
- The server is designed to keep running even if a client disconnects unexpectedly.
