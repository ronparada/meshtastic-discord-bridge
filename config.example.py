# Copy this file to config.py and fill in your values

DISCORD_TOKEN      = "YOUR_BOT_TOKEN_HERE"
DISCORD_CHANNEL_ID = 0          # right-click channel → Copy Channel ID

# Optional channels — set to 0 to route everything to main channel
CSUSB_CHANNEL_ID     = 0        # Discord channel ID for csusb mesh channel (CH1)
CYBERCREW_CHANNEL_ID = 0        # Discord channel ID for CyberCrew mesh channel (CH2)
SOS_CHANNEL_ID       = 0        # Discord channel ID for SOS emergency channel (CH3)
TESTING_CHANNEL_ID   = 0        # Discord channel ID for Testing sandbox channel (CH4)

CONNECTION_TYPE    = "serial"   # "serial" or "tcp"
SERIAL_PORT        = "COM4"     # Windows: COMx  |  Linux/Pi: /dev/ttyACM0
TCP_HOST           = ""         # e.g. "192.168.1.50" if using WiFi/TCP

FALLBACK_NAME      = "Unknown Node"
