# Meshtastic Discord Bridge

A Python bridge that connects a [Meshtastic](https://meshtastic.org) mesh radio device to a Discord channel — mesh messages appear in Discord, and Discord messages get sent back out to the mesh.

Built with Claude Code.

---

## How it works

```
[Mesh Network] <---> [T-Deck / Meshtastic Device] <---> [bridge.py] <---> [Discord Channel]
```

- Every text message received on the mesh is forwarded to your Discord channel
- Every message typed in the Discord channel is sent out to the mesh
- Bot commands let you query node info and bridge status directly from Discord

---

## Requirements

- Python 3.10+
- A Meshtastic device (tested on LilyGO T-Deck)
- A Discord bot token

---

## Setup

### 1. Clone and install dependencies

```bash
git clone https://github.com/ronparada/meshtastic-discord-bridge.git
cd meshtastic-discord-bridge
pip install -r requirements.txt
```

### 2. Create a Discord bot

1. Go to [discord.com/developers/applications](https://discord.com/developers/applications)
2. Click **New Application** → name it anything → **Create**
3. Go to **Bot** → click **Reset Token** → copy the token
4. Scroll down → enable **Message Content Intent** → Save
5. Go to **OAuth2 → URL Generator** → check `bot` scope
6. Under Bot Permissions check: `Send Messages`, `Read Message History`, `View Channels`
7. Copy the generated URL → open it → add the bot to your server

### 3. Get your Discord channel ID

In Discord: **Settings → Advanced → Developer Mode ON**  
Then right-click your bridge channel → **Copy Channel ID**

### 4. Configure

```bash
cp config.example.py config.py
```

Edit `config.py`:

```python
DISCORD_TOKEN      = "your-bot-token"
DISCORD_CHANNEL_ID = 1234567890123456789

CONNECTION_TYPE    = "serial"   # or "tcp"
SERIAL_PORT        = "COM4"     # Windows — check Device Manager
                                # Linux/Pi: "/dev/ttyACM0" or "/dev/ttyUSB0"
TCP_HOST           = ""         # T-Deck IP if using WiFi instead of USB
```

### 5. Run

```bash
python bridge.py
```

---

## Discord Commands

| Command | Description |
|---------|-------------|
| `!nodes` | List all nodes currently seen by your device |
| `!status` | Show bridge connection status |
| `!help` | Show available commands |

Any other message in the channel gets sent directly to the mesh.

---

## Deploying to a Raspberry Pi (always-on)

For a permanent bridge, run this on a Pi connected to your Meshtastic device:

```bash
# Via USB serial
SERIAL_PORT = "/dev/ttyACM0"

# Or via WiFi (no cable needed)
CONNECTION_TYPE = "tcp"
TCP_HOST = "192.168.1.X"  # your device's IP
```

To run as a service on the Pi, create `/etc/systemd/system/mesh-bridge.service`:

```ini
[Unit]
Description=Meshtastic Discord Bridge
After=network.target

[Service]
ExecStart=/usr/bin/python3 /home/pi/meshtastic-discord-bridge/bridge.py
WorkingDirectory=/home/pi/meshtastic-discord-bridge
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable mesh-bridge
sudo systemctl start mesh-bridge
```

---

## License

MIT
