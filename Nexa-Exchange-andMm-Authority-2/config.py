import os

# Bot Configuration
BOT_TOKEN = os.environ.get('DISCORD_TOKEN', '')
BOT_PREFIX = '.'

# Database Configuration
DATABASE_PATH = 'tickets.db'

# Ticket Categories
TICKET_CATEGORIES = {
    'I2C': {
        'name': 'INR to Crypto',
        'role': 'i2c',
        'form_fields': ['payment_method', 'inr_amount'],
        'channel_prefix': 'i2c-ticket-',
        'payment_methods': ['Paytm', 'PhonePe', 'Google Pay', 'Slice', 'MobiKwik', 'FamPay', 'OmniCard', 'Others']
    },
    'C2I': {
        'name': 'Crypto to INR', 
        'role': 'c2i',
        'form_fields': ['crypto_type', 'inr_amount'],
        'channel_prefix': 'c2i-ticket-',
        'crypto_types': ['LiteCoin', 'Bitcoin', 'USDT', 'Ethereum', 'Others']
    },
    'C2C': {
        'name': 'Crypto to Crypto',
        'role': 'c2c', 
        'form_fields': ['crypto_type', 'inr_amount'],
        'channel_prefix': 'c2c-ticket-',
        'crypto_types': ['LiteCoin', 'Bitcoin', 'USDT', 'Ethereum', 'Others']
    }
}

# Exchange Rates (can be updated)
EXCHANGE_RATES = {
    'I2C': {
        'rate': 0.0108,  # 1 INR = 0.0108 USD (92.5₹ rate)
        'description': 'INR to Crypto conversion'
    },
    'C2I': {
        'rate': 88.0,  # 1 USD = 88 INR
        'description': 'Crypto to INR conversion'
    },
    'C2C': {
        'rate': 0.04,  # 4% fees
        'description': 'Crypto to Crypto conversion (4% fees, min ₹0.25)'
    }
}

# User Limits
MAX_TICKETS_PER_USER = 100

# Rates Display
RATES_EMBED = {
    'title': 'Current Exchange Rates',
    'description': 'Our current exchange rates for all services',
    'fields': [
        {'name': 'INR to Crypto (I2C)', 'value': '1 INR = 0.0108 USD\nMinimum: $0.10', 'inline': True},
        {'name': 'Crypto to INR (C2I)', 'value': '1 USD = ₹88\nMinimum: $0.10', 'inline': True},
        {'name': 'Crypto to Crypto (C2C)', 'value': '4% fees (Min: $0.25)\nMinimum: $0.10', 'inline': True}
    ]
}

# Channels
TICKET_LOGS_CHANNEL = 1406670855660109874
TRANSCRIPT_CHANNEL = 1406670855660109874
TICKET_LOGS_CHANNEL_NAME = "ticket-logs"

# Special Role ID to ping in ticket messages
PING_ROLE_ID = 1404453425692803255

# Special Role ID for ticket access control (must have this role to see claimed tickets)
TICKET_ACCESS_ROLE_ID = 1404453425692803255

# Exchanger Role ID (only they can close tickets)
EXCHANGER_ROLE_ID = 1404453425692803255

# Category ID to move closed tickets to
CLOSED_TICKETS_CATEGORY_ID = 1408826369277689978

# Role ID that can delete tickets (or higher)
DELETE_TICKETS_ROLE_ID = 1404453425692803255

# Colors for embeds - Neon Blue Theme
EMBED_COLORS = {
    'success': 0x00BFFF,  # Neon Blue
    'error': 0x00BFFF,    # Neon Blue
    'warning': 0x00BFFF,  # Neon Blue
    'info': 0x00BFFF,     # Neon Blue
    'I2C': 0x00BFFF,      # Neon Blue
    'C2I': 0x00BFFF,      # Neon Blue
    'C2C': 0x00BFFF,      # Neon Blue
    'SUPPORT': 0x00BFFF,  # Neon Blue
    'STAFF_APPLY': 0x00BFFF,  # Neon Blue
    'REPORT': 0x00BFFF,   # Neon Blue
    'DONATE': 0x00BFFF    # Neon Blue
}
