"""
Meshtastic <-> Discord Bridge
Forwards mesh messages to a Discord channel and Discord messages back to the mesh.

Usage:
    1. Fill in config.py
    2. python bridge.py
"""

import asyncio
import threading
import time
import config

import meshtastic
import meshtastic.serial_interface
import meshtastic.tcp_interface
from pubsub import pub

import discord
from discord.ext import commands

# ── Discord setup ────────────────────────────────────────────────────────────

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# ── Globals ──────────────────────────────────────────────────────────────────

mesh = None          # meshtastic interface
bridge_ready = False # true once both sides are connected


# ── Helpers ──────────────────────────────────────────────────────────────────

def get_sender_name(packet, interface):
    sender_id = packet.get("fromId", "")
    node = (interface.nodes or {}).get(sender_id, {})
    return node.get("user", {}).get("longName", sender_id or config.FALLBACK_NAME)


def send_to_discord(content: str):
    """Thread-safe: post a message to the bridge channel."""
    channel = bot.get_channel(config.DISCORD_CHANNEL_ID)
    if channel and bot.loop.is_running():
        asyncio.run_coroutine_threadsafe(channel.send(content), bot.loop)


# ── Mesh → Discord ───────────────────────────────────────────────────────────

def on_mesh_message(packet, interface):
    try:
        decoded = packet.get("decoded", {})
        if decoded.get("portnum") != "TEXT_MESSAGE_APP":
            return
        text = decoded.get("text", "").strip()
        if not text:
            return
        sender = get_sender_name(packet, interface)
        hops   = packet.get("hopStart", 0) - packet.get("hopLimit", 0)
        hop_label = f" ·{hops} hop{'s' if hops != 1 else ''}" if hops > 0 else ""
        send_to_discord(f"📡 **{sender}**{hop_label}: {text}")
    except Exception as e:
        print(f"[mesh→discord] error: {e}")


def on_mesh_connection_established(interface, topic=pub.AUTO_TOPIC):
    print("[mesh] Connected to T-Deck")
    send_to_discord("🟢 Meshtastic bridge online — T-Deck connected")


def on_mesh_connection_lost(interface, topic=pub.AUTO_TOPIC):
    print("[mesh] Connection lost")
    send_to_discord("🔴 T-Deck disconnected")


# ── Discord → Mesh ───────────────────────────────────────────────────────────

@bot.event
async def on_ready():
    print(f"[discord] Logged in as {bot.user}")


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return
    if message.channel.id != config.DISCORD_CHANNEL_ID:
        await bot.process_commands(message)
        return

    # Forward to mesh
    text = f"[{message.author.display_name}]: {message.content}"
    if len(text) > 228:   # Meshtastic max text length
        text = text[:225] + "..."
    try:
        if mesh:
            mesh.sendText(text)
    except Exception as e:
        await message.channel.send(f"⚠️ Could not send to mesh: {e}")

    await bot.process_commands(message)


@bot.command(name="nodes")
async def nodes_cmd(ctx):
    """!nodes — list all nodes currently seen by the T-Deck"""
    if ctx.channel.id != config.DISCORD_CHANNEL_ID:
        return
    if not mesh or not mesh.nodes:
        await ctx.send("No nodes found.")
        return
    lines = ["**Nodes in mesh:**"]
    for node_id, data in mesh.nodes.items():
        user   = data.get("user", {})
        name   = user.get("longName", node_id)
        model  = user.get("hwModel", "?")
        hops   = data.get("hopsAway")
        snr    = data.get("snr")
        parts  = [f"• **{name}** `{node_id}` ({model})"]
        if hops is not None:
            parts.append(f"{hops} hop{'s' if hops != 1 else ''} away")
        if snr is not None:
            parts.append(f"SNR {snr} dB")
        lines.append(" · ".join(parts))
    await ctx.send("\n".join(lines[:30]))  # cap at 30 to avoid Discord limits


@bot.command(name="status")
async def status_cmd(ctx):
    """!status — show bridge status"""
    if ctx.channel.id != config.DISCORD_CHANNEL_ID:
        return
    if mesh:
        info = mesh.localNode.localConfig if mesh.localNode else {}
        node_count = len(mesh.nodes or {})
        await ctx.send(
            f"**Bridge status:** 🟢 Online\n"
            f"**Your node:** existance (exis)\n"
            f"**Nodes seen:** {node_count}\n"
            f"**Connected via:** {config.CONNECTION_TYPE.upper()} ({config.SERIAL_PORT if config.CONNECTION_TYPE == 'serial' else config.TCP_HOST})"
        )
    else:
        await ctx.send("**Bridge status:** 🔴 Mesh not connected")


@bot.command(name="help")
async def help_cmd(ctx):
    if ctx.channel.id != config.DISCORD_CHANNEL_ID:
        return
    await ctx.send(
        "**Meshtastic Bridge Commands:**\n"
        "`!nodes` — list all nodes in the mesh\n"
        "`!status` — show bridge connection status\n"
        "Any message you type here gets sent to the mesh 📡"
    )


# ── Startup ──────────────────────────────────────────────────────────────────

def start_mesh():
    global mesh
    pub.subscribe(on_mesh_message,              "meshtastic.receive")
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
            break
        except Exception as e:
            print(f"[mesh] Connection failed: {e} — retrying in 5s")
            time.sleep(5)


if __name__ == "__main__":
    print("Starting Meshtastic <-> Discord bridge...")

    if config.DISCORD_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("\n⚠️  Fill in config.py with your Discord bot token and channel ID first.\n")
        exit(1)

    mesh_thread = threading.Thread(target=start_mesh, daemon=True)
    mesh_thread.start()

    bot.run(config.DISCORD_TOKEN)
