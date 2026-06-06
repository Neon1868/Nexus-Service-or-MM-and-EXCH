import os

# Bot Configuration
BOT_TOKEN = os.getenv('DISCORD_BOT_TOKEN', 'your_bot_token_here')
BOT_PREFIX = '!'

# Database Configuration
DATABASE_PATH = 'tickets.db'

# Ticket Categories
TICKET_CATEGORIES = {
    'I2C': {
        'name': 'INR to Crypto',
        'role': 'i2c',
        'form_fields': ['inr_amount'],
        'channel_prefix': 'i2c-ticket-'
    },
    'C2I': {
        'name': 'Crypto to INR', 
        'role': 'c2i',
        'form_fields': ['usd_amount'],
        'channel_prefix': 'c2i-ticket-'
    },
    'C2C': {
        'name': 'Crypto to Crypto',
        'role': 'c2c', 
        'form_fields': ['usd_amount', 'sending_crypto', 'receiving_crypto'],
        'channel_prefix': 'c2c-ticket-'
    }
}

# User Limits
MAX_TICKETS_PER_USER = 3

# Channels
TICKET_LOGS_CHANNEL = 'ticket-logs'

# Colors for embeds
EMBED_COLORS = {
    'success': 0x00ff00,
    'error': 0xff0000,
    'warning': 0xffff00,
    'info': 0x0099ff,
    'I2C': 0xff6b35,
    'C2I': 0x4ecdc4,
    'C2C': 0x45b7d1
}
