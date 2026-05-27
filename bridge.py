"""
Meshtastic <-> Discord Bridge
Forwards mesh messages to Discord and Discord messages back to the mesh.

Prefix system (type in Discord):
  [longfast] message    → sends on LongFast (CH0, public)
  [csusb] message       → sends on csusb (CH1, private)
  [cybercrew] message   → sends on CyberCrew (CH2, private)
  [sos] message         → sends on SOS (CH3, emergency)
  [test] message        → sends on Testing (CH4, sandbox)
  @WIO message          → DM to WioTracker
  @TDCK message         → DM to T-Deck
  message (no prefix)   → defaults to the Discord channel you're typing in
"""

import asyncio
import threading
import time
import re
import config

import meshtastic
import meshtastic.serial_interface
import meshtastic.tcp_interface
from pubsub import pub

import discord
from discord.ext import commands

# ── Discord setup ─────────────────────────────────────────────────────────────

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# ── Globals ───────────────────────────────────────────────────────────────────

mesh = None
_mesh_lost = threading.Event()   # set when connection drops, cleared on reconnect

# ── Channel maps ──────────────────────────────────────────────────────────────

# mesh channel index → display name
MESH_CHANNEL_NAMES = {
    0: "LongFast",
    1: "csusb",
    2: "CyberCrew",
    3: "SOS",
    4: "Testing",
}

# mesh channel emoji labels
MESH_CHANNEL_EMOJI = {
    0: "📡",   # LongFast — public
    1: "🎓",   # csusb
    2: "🔒",   # CyberCrew — private
    3: "🆘",   # SOS — emergency
    4: "🧪",   # Testing — sandbox
}

# text prefix → mesh channel index
PREFIX_TO_CHANNEL = {
    "longfast":  0,
    "lf":        0,
    "csusb":     1,
    "cybercrew": 2,
    "crew":      2,
    "cc":        2,
    "sos":       3,
    "emergency": 3,
    "test":      4,
    "testing":   4,
    "tst":       4,
}

# ── Helpers ───────────────────────────────────────────────────────────────────

def get_sender_name(packet, interface):
    sender_id = packet.get("fromId", "")
    node = (interface.nodes or {}).get(sender_id, {})
    return node.get("user", {}).get("longName", sender_id or config.FALLBACK_NAME)


def find_node_by_short(short_name):
    """Find a node's full ID by its short name (case-insensitive)."""
    if not mesh or not mesh.nodes:
        return None
    short_upper = short_name.upper()
    for node_id, data in mesh.nodes.items():
        user = data.get("user", {})
        if user.get("shortName", "").upper() == short_upper:
            return node_id
    return None


def get_discord_channel_id(mesh_ch):
    """Map mesh channel index to the right Discord channel ID."""
    if mesh_ch == 4 and config.TESTING_CHANNEL_ID:
        return config.TESTING_CHANNEL_ID
    if mesh_ch == 3 and config.SOS_CHANNEL_ID:
        return config.SOS_CHANNEL_ID
    if mesh_ch == 2 and config.CYBERCREW_CHANNEL_ID:
        return config.CYBERCREW_CHANNEL_ID
    if mesh_ch == 1 and config.CSUSB_CHANNEL_ID:
        return config.CSUSB_CHANNEL_ID
    return config.DISCORD_CHANNEL_ID


def send_to_discord_channel(channel_id, content: str):
    """Thread-safe: post a message to a specific Discord channel."""
    channel = bot.get_channel(channel_id)
    if channel and bot.loop.is_running():
        asyncio.run_coroutine_threadsafe(channel.send(content), bot.loop)


def send_to_discord(content: str):
    send_to_discord_channel(config.DISCORD_CHANNEL_ID, content)


# ── Mesh → Discord ────────────────────────────────────────────────────────────

def on_mesh_message(packet, interface):
    try:
        decoded = packet.get("decoded", {})
        if decoded.get("portnum") != "TEXT_MESSAGE_APP":
            return
        text = decoded.get("text", "").strip()
        if not text:
            return

        sender    = get_sender_name(packet, interface)
        hops      = packet.get("hopStart", 0) - packet.get("hopLimit", 0)
        hop_label = f" ·{hops} hop{'s' if hops != 1 else ''}" if hops > 0 else ""
        mesh_ch   = packet.get("channel", 0)
        ch_name   = MESH_CHANNEL_NAMES.get(mesh_ch, f"CH{mesh_ch}")
        emoji     = MESH_CHANNEL_EMOJI.get(mesh_ch, "📡")

        # Check if this is a DM (to field is a specific node, not broadcast)
        # Meshtastic broadcast address is 0xFFFFFFFF (4294967295) or "^all"
        to_id  = packet.get("to", 0xFFFFFFFF)
        is_dm  = (to_id not in (0xFFFFFFFF, "^all", "", 0)
                  and not str(to_id).startswith("^"))

        if is_dm:
            label      = f"📩 **{sender}** (DM): {text}"
            discord_ch = config.DISCORD_CHANNEL_ID
        else:
            label      = f"{emoji} **{sender}** [{ch_name}]{hop_label}: {text}"
            discord_ch = get_discord_channel_id(mesh_ch)

        send_to_discord_channel(discord_ch, label)
        print(f"[mesh→discord] {sender} [{ch_name}]: {text}")

    except Exception as e:
        print(f"[mesh→discord] error: {e}")


def on_mesh_connection_established(interface, topic=pub.AUTO_TOPIC):
    print("[mesh] Connected")
    send_to_discord("🟢 Meshtastic bridge online")


def on_mesh_connection_lost(interface, topic=pub.AUTO_TOPIC):
    global mesh
    print("[mesh] Connection lost")
    send_to_discord("🔴 Mesh bridge disconnected")
    mesh = None
    _mesh_lost.set()   # wake the mesh thread so it retries


# ── Discord → Mesh ────────────────────────────────────────────────────────────

@bot.event
async def on_ready():
    print(f"[discord] Logged in as {bot.user}")
    # If mesh was already connected before Discord finished logging in, send the online message now
    if mesh:
        await asyncio.sleep(1)
        send_to_discord("🟢 Meshtastic bridge online")


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    ch_id      = message.channel.id
    is_main    = ch_id == config.DISCORD_CHANNEL_ID
    is_csusb   = bool(config.CSUSB_CHANNEL_ID)    and ch_id == config.CSUSB_CHANNEL_ID
    is_crew    = bool(config.CYBERCREW_CHANNEL_ID) and ch_id == config.CYBERCREW_CHANNEL_ID
    is_sos     = bool(config.SOS_CHANNEL_ID)       and ch_id == config.SOS_CHANNEL_ID
    is_testing = bool(config.TESTING_CHANNEL_ID)   and ch_id == config.TESTING_CHANNEL_ID

    if not (is_main or is_csusb or is_crew or is_sos or is_testing):
        await bot.process_commands(message)
        return

    if message.content.startswith("!"):
        await bot.process_commands(message)
        return

    content   = message.content.strip()
    author    = message.author.display_name
    mesh_ch   = None
    dest_id   = None
    dm_target = None

    # ── DM prefix: @WIO hello ────────────────────────────────────────────────
    dm_match = re.match(r'^@(\w+)\s+(.*)', content, re.DOTALL)
    if dm_match:
        short   = dm_match.group(1)
        msg     = dm_match.group(2).strip()
        node_id = find_node_by_short(short)
        if node_id:
            dest_id   = node_id
            dm_target = short.upper()
            content   = msg
            mesh_ch   = 0
        else:
            await message.channel.send(
                f"⚠️ Node `{short.upper()}` not found in mesh. Use `!nodes` to see available nodes."
            )
            return

    # ── Channel prefix: [sos] hello ──────────────────────────────────────────
    elif content.startswith("["):
        m = re.match(r'^\[(\w+)\]\s*(.*)', content, re.DOTALL)
        if m:
            prefix  = m.group(1).lower()
            content = m.group(2).strip()
            mesh_ch = PREFIX_TO_CHANNEL.get(prefix)
            if mesh_ch is None:
                await message.channel.send(
                    f"⚠️ Unknown channel `{prefix}`. "
                    f"Valid options: `longfast` `lf` `csusb` `cybercrew` `crew` `cc` `sos` `test` `testing`"
                )
                return

    # ── Default: route based on which Discord channel ─────────────────────────
    if mesh_ch is None:
        if is_sos:
            mesh_ch = 3
        elif is_testing:
            mesh_ch = 4
        elif is_crew:
            mesh_ch = 2
        elif is_csusb:
            mesh_ch = 1
        else:
            mesh_ch = 0

    # Build message text
    if dest_id:
        text = f"[{author}→{dm_target}]: {content}"
    else:
        text = f"[{author}]: {content}"

    if len(text) > 228:
        text = text[:225] + "..."

    try:
        if mesh:
            if dest_id:
                mesh.sendText(text, destinationId=dest_id, channelIndex=mesh_ch)
                ch_label = MESH_CHANNEL_NAMES.get(mesh_ch, f"CH{mesh_ch}")
                print(f"[discord→mesh] DM to {dm_target} via {ch_label}: {text}")
            else:
                ch_label = MESH_CHANNEL_NAMES.get(mesh_ch, f"CH{mesh_ch}")
                mesh.sendText(text, channelIndex=mesh_ch)
                print(f"[discord→mesh] [{ch_label}]: {text}")
    except Exception as e:
        await message.channel.send(f"⚠️ Could not send to mesh: {e}")

    await bot.process_commands(message)


# ── Commands ──────────────────────────────────────────────────────────────────

@bot.command(name="nodes")
async def nodes_cmd(ctx):
    """!nodes — list all nodes in the mesh"""
    if not mesh or not mesh.nodes:
        await ctx.send("No nodes found.")
        return
    lines = ["**Nodes in mesh:**"]
    for node_id, data in mesh.nodes.items():
        user  = data.get("user", {})
        name  = user.get("longName", node_id)
        short = user.get("shortName", "?")
        model = user.get("hwModel", "?")
        hops  = data.get("hopsAway")
        snr   = data.get("snr")
        parts = [f"• **{name}** (`{short}`) `{node_id}` ({model})"]
        if hops is not None:
            parts.append(f"{hops} hop{'s' if hops != 1 else ''} away")
        if snr is not None:
            parts.append(f"SNR {snr} dB")
        lines.append(" · ".join(parts))
    chunk = ""
    for line in lines:
        if len(chunk) + len(line) + 1 > 1900:
            await ctx.send(chunk)
            chunk = line + "\n"
        else:
            chunk += line + "\n"
    if chunk:
        await ctx.send(chunk)


@bot.command(name="status")
async def status_cmd(ctx):
    """!status — show bridge connection status"""
    if mesh:
        node_count = len(mesh.nodes or {})
        conn = config.SERIAL_PORT if config.CONNECTION_TYPE == "serial" else config.TCP_HOST
        await ctx.send(
            f"**Bridge status:** 🟢 Online\n"
            f"**Nodes seen:** {node_count}\n"
            f"**Connected via:** {config.CONNECTION_TYPE.upper()} ({conn})\n"
            f"**Channels:** 📡 LongFast [0] · 🎓 csusb [1] · 🔒 CyberCrew [2] · 🆘 SOS [3] · 🧪 Testing [4]"
        )
    else:
        await ctx.send("**Bridge status:** 🔴 Mesh not connected")


@bot.command(name="ping")
async def ping_cmd(ctx):
    """!ping — send a ping on all mesh channels"""
    if not mesh:
        await ctx.send("⚠️ Mesh not connected.")
        return
    author = ctx.author.display_name
    for ch_idx, ch_name in MESH_CHANNEL_NAMES.items():
        try:
            mesh.sendText(f"[{author}]: 📶 ping from Discord", channelIndex=ch_idx)
            await asyncio.sleep(0.5)
        except Exception as e:
            await ctx.send(f"⚠️ Failed on {ch_name}: {e}")
    await ctx.send("📶 Ping sent on all 5 channels.")


@bot.command(name="map")
async def map_cmd(ctx):
    """!map — show the Meshtastic mesh map"""
    await ctx.send("🗺️ **Mesh map:** https://meshtastic.org/map/")


@bot.command(name="dm")
async def dm_cmd(ctx, target: str, *, msg: str):
    """!dm WIO hello — send a DM to a node by short name"""
    if not mesh:
        await ctx.send("⚠️ Mesh not connected.")
        return
    node_id = find_node_by_short(target)
    if not node_id:
        await ctx.send(
            f"⚠️ Node `{target.upper()}` not found. Use `!nodes` to see available nodes."
        )
        return
    text = f"[{ctx.author.display_name}→{target.upper()}]: {msg}"[:228]
    try:
        mesh.sendText(text, destinationId=node_id, channelIndex=0)
        await ctx.send(f"📩 DM sent to **{target.upper()}**.")
        print(f"[discord→mesh] DM to {target.upper()}: {text}")
    except Exception as e:
        await ctx.send(f"⚠️ Failed: {e}")


@bot.command(name="help")
async def help_cmd(ctx):
    """!help — show all commands and prefixes"""
    await ctx.send(
        "**Meshtastic Bridge — Commands & Prefixes**\n\n"
        "**📤 Send to a channel (type in any bridge channel):**\n"
        "`[longfast] message` or `[lf] message` — LongFast (public)\n"
        "`[csusb] message` — csusb (private)\n"
        "`[cybercrew] message` or `[crew] message` — CyberCrew (private)\n"
        "`[sos] message` or `[emergency] message` — SOS (emergency)\n"
        "`[test] message` or `[testing] message` — Testing (sandbox)\n"
        "_(no prefix)_ — uses the Discord channel you're typing in\n\n"
        "**📩 Direct messages:**\n"
        "`@WIO message` — DM to WioTracker\n"
        "`@TDCK message` — DM to T-Deck\n"
        "`!dm WIO message` — same as `@WIO message`\n\n"
        "**⚙️ Commands:**\n"
        "`!nodes` — list all nodes in the mesh\n"
        "`!status` — bridge connection info\n"
        "`!ping` — ping all mesh channels\n"
        "`!map` — open the Meshtastic mesh map\n"
        "`!dm <node> <message>` — send a DM by short name"
    )


# ── Startup ───────────────────────────────────────────────────────────────────

def start_mesh():
    global mesh
    pub.subscribe(on_mesh_message,               "meshtastic.receive")
    pub.subscribe(on_mesh_connection_established, "meshtastic.connection.established")
    pub.subscribe(on_mesh_connection_lost,        "meshtastic.connection.lost")

    while True:
        try:
            print(f"[mesh] Connecting via {config.CONNECTION_TYPE}...")
            if config.CONNECTION_TYPE == "serial":
                mesh = meshtastic.serial_interface.SerialInterface(config.SERIAL_PORT)
            else:
                mesh = meshtastic.tcp_interface.TCPInterface(config.TCP_HOST)
            print("[mesh] Ready")
            _mesh_lost.clear()
            _mesh_lost.wait()          # block here — wakes up when connection drops
            print("[mesh] Reconnecting in 5s...")
            time.sleep(5)
        except Exception as e:
            print(f"[mesh] Connection failed: {e} — retrying in 5s")
            try:
                if mesh:
                    mesh.close()
            except Exception:
                pass
            mesh = None
            time.sleep(5)


if __name__ == "__main__":
    print("Starting Meshtastic <-> Discord bridge...")
    if config.DISCORD_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("\n⚠️  Fill in config.py with your Discord bot token and channel ID first.\n")
        exit(1)
    mesh_thread = threading.Thread(target=start_mesh, daemon=True)
    mesh_thread.start()
    bot.run(config.DISCORD_TOKEN)
