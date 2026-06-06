import sqlite3
import json
from datetime import datetime
import os
from config import DATABASE_PATH, MAX_TICKETS_PER_USER

class DatabaseManager:
    def __init__(self):
        self.db_path = DATABASE_PATH
        self.initialize_database()
    
    def get_connection(self):
        """Get database connection with row factory"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def execute_query(self, query, params=None):
        """Execute a query and return results"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)
                
                if query.strip().upper().startswith('SELECT'):
                    return cursor.fetchall()
                else:
                    conn.commit()
                    return cursor.rowcount
        except sqlite3.Error as e:
            print(f"Database error: {e}")
            return None
    
    def execute(self, query, params=None):
        """Execute a query (alias for execute_query for non-select queries)"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)
                conn.commit()
                return cursor.rowcount
        except sqlite3.Error as e:
            print(f"Database error in execute: {e}")
            return None
    
    def fetch_one(self, query, params=None):
        """Fetch a single row from query"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)
                result = cursor.fetchone()
                return dict(result) if result else None
        except sqlite3.Error as e:
            print(f"Database error in fetch_one: {e}")
            return None
    
    def fetch_all(self, query, params=None):
        """Fetch all rows from query"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                if params:
                    cursor.execute(query, params)
                else:
                    cursor.execute(query)
                results = cursor.fetchall()
                return [dict(row) for row in results] if results else []
        except sqlite3.Error as e:
            print(f"Database error in fetch_all: {e}")
            return []
    
    def initialize_database(self):
        """Initialize database with required tables"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                
                # Tickets table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS tickets (
                        ticket_id TEXT PRIMARY KEY,
                        user_id INTEGER NOT NULL,
                        guild_id INTEGER NOT NULL,
                        channel_id INTEGER,
                        category TEXT NOT NULL,
                        status TEXT DEFAULT 'open',
                        claimed_by INTEGER,
                        form_data TEXT,
                        panel_name TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        closed_at TIMESTAMP
                    )
                ''')
                
                # Panels table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS panels (
                        panel_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        panel_name TEXT NOT NULL,
                        guild_id INTEGER NOT NULL,
                        categories TEXT,
                        support_roles TEXT,
                        channel_id INTEGER,
                        message_id INTEGER,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(panel_name, guild_id)
                    )
                ''')
                
                # User limits table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS user_limits (
                        user_id INTEGER PRIMARY KEY,
                        open_tickets INTEGER DEFAULT 0,
                        total_tickets INTEGER DEFAULT 0,
                        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Transcripts table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS transcripts (
                        transcript_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ticket_id TEXT NOT NULL,
                        file_path TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (ticket_id) REFERENCES tickets (ticket_id)
                    )
                ''')
                
                # Guild settings table for storing custom prefixes
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS guild_settings (
                        guild_id INTEGER PRIMARY KEY,
                        prefix TEXT DEFAULT '.',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Exchange rates table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS exchange_rates (
                        rate_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        category TEXT NOT NULL,
                        rate_value REAL NOT NULL,
                        rate_type TEXT DEFAULT 'fixed',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, category)
                    )
                ''')
                
                # Staff limits table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS staff_limits (
                        limit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        limit_amount REAL DEFAULT 0.0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id)
                    )
                ''')
                
                # Custom forms table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS custom_forms (
                        form_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        category TEXT NOT NULL,
                        form_fields TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, category)
                    )
                ''')
                
                # UPI table for team members
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS user_upi (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        upi_id TEXT NOT NULL,
                        slot INTEGER DEFAULT 1,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id, slot)
                    )
                ''')
                
                # Add slot column to user_upi if it doesn't exist
                try:
                    cursor.execute("ALTER TABLE user_upi ADD COLUMN slot INTEGER DEFAULT 1")
                except sqlite3.OperationalError:
                    pass  # Column already exists
                
                # Update unique constraint by recreating or just handling it
                # For simplicity in SQLite, we just ensure the column exists for now.
                
                # User profiles table for staff and client tracking
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS user_profiles (
                        profile_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        profile_type TEXT NOT NULL CHECK(profile_type IN ('staff', 'client')),
                        deals_completed INTEGER DEFAULT 0,
                        deals_successful INTEGER DEFAULT 0,
                        deals_unsuccessful INTEGER DEFAULT 0,
                        total_amount REAL DEFAULT 0.0,
                        vouches_received INTEGER DEFAULT 0,
                        rating REAL DEFAULT 0.0,
                        join_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id, profile_type)
                    )
                ''')
                
                # Deals table for tracking completed transactions
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS deals (
                        deal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        ticket_id TEXT NOT NULL,
                        staff_user_id INTEGER NOT NULL,
                        client_user_id INTEGER NOT NULL,
                        deal_amount REAL NOT NULL,
                        category TEXT NOT NULL,
                        status TEXT DEFAULT 'completed' CHECK(status IN ('completed', 'disputed', 'cancelled')),
                        completion_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (ticket_id) REFERENCES tickets (ticket_id)
                    )
                ''')
                
                # Vouches table for reputation system
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS vouches (
                        vouch_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        from_user_id INTEGER NOT NULL,
                        to_user_id INTEGER NOT NULL,
                        deal_id INTEGER,
                        vouch_type TEXT NOT NULL CHECK(vouch_type IN ('positive', 'negative', 'neutral')),
                        vouch_message TEXT,
                        rating INTEGER CHECK(rating >= 1 AND rating <= 5),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (deal_id) REFERENCES deals (deal_id),
                        UNIQUE(guild_id, from_user_id, to_user_id, deal_id)
                    )
                ''')
                
                # Support role requests table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS support_requests (
                        request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        reason TEXT NOT NULL,
                        vouch_count INTEGER DEFAULT 0,
                        status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'approved', 'denied')),
                        approved_by INTEGER,
                        denial_reason TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        approved_at TIMESTAMP
                    )
                ''')
                
                # User LTC addresses table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS user_ltc_addresses (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        ltc_address TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id)
                    )
                ''')
                
                # Vouch support roles table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS vouch_support_roles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        role_id INTEGER NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, role_id)
                    )
                ''')
                
                # Crypto wallets table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS crypto_wallets (
                        wallet_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        wallet_address TEXT NOT NULL,
                        wallet_type TEXT DEFAULT 'ltc',
                        balance REAL DEFAULT 0.0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id, wallet_type)
                    )
                ''')
                
                # User break roles table for staff break system
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS user_break_roles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        role_ids TEXT NOT NULL,
                        break_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id)
                    )
                ''')
                
                # Break logs configuration table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS break_logs_config (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL UNIQUE,
                        logs_channel_id INTEGER NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Crypto transactions table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS crypto_transactions (
                        transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        wallet_id INTEGER NOT NULL,
                        transaction_type TEXT NOT NULL CHECK(transaction_type IN ('deposit', 'withdraw', 'transfer')),
                        amount REAL NOT NULL,
                        currency TEXT DEFAULT 'ltc',
                        to_address TEXT,
                        from_address TEXT,
                        tx_hash TEXT,
                        status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'confirmed', 'failed', 'cancelled')),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        confirmed_at TIMESTAMP,
                        FOREIGN KEY (wallet_id) REFERENCES crypto_wallets (wallet_id)
                    )
                ''')
                
                # User crypto profiles table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS user_crypto_profiles (
                        profile_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        total_deposits REAL DEFAULT 0.0,
                        total_withdrawals REAL DEFAULT 0.0,
                        successful_transactions INTEGER DEFAULT 0,
                        failed_transactions INTEGER DEFAULT 0,
                        reputation_score REAL DEFAULT 0.0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id)
                    )
                ''')
                
                # Warning system table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS user_warnings (
                        warning_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        moderator_id INTEGER NOT NULL,
                        reason TEXT NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Antinuke settings table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS antinuke_settings (
                        guild_id INTEGER PRIMARY KEY,
                        enabled BOOLEAN DEFAULT 1,
                        max_bans_per_minute INTEGER DEFAULT 3,
                        max_kicks_per_minute INTEGER DEFAULT 5,
                        max_deletes_per_minute INTEGER DEFAULT 10,
                        max_role_creates_per_minute INTEGER DEFAULT 3,
                        max_channel_creates_per_minute INTEGER DEFAULT 5,
                        whitelist_users TEXT DEFAULT '[]',
                        punishment_type TEXT DEFAULT 'ban',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Antinuke logs table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS antinuke_logs (
                        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        action_type TEXT NOT NULL,
                        action_count INTEGER DEFAULT 1,
                        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        punished BOOLEAN DEFAULT 0
                    )
                ''')
                
                # Giveaways table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS giveaways (
                        giveaway_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        channel_id INTEGER NOT NULL,
                        message_id INTEGER,
                        creator_id INTEGER NOT NULL,
                        prize TEXT NOT NULL,
                        duration_minutes INTEGER NOT NULL,
                        winner_count INTEGER DEFAULT 1,
                        min_role_id INTEGER,
                        participants TEXT DEFAULT '[]',
                        winners TEXT DEFAULT '[]',
                        status TEXT DEFAULT 'active' CHECK(status IN ('active', 'ended', 'cancelled')),
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        ends_at TIMESTAMP NOT NULL,
                        ended_at TIMESTAMP
                    )
                ''')

                # Giveaway logs table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS giveaway_logs (
                        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        giveaway_id INTEGER NOT NULL,
                        action TEXT NOT NULL,
                        user_id INTEGER,
                        details TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (giveaway_id) REFERENCES giveaways (giveaway_id)
                    )
                ''')

                # Bot wallets table for the mybal command
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS bot_wallets (
                        guild_id INTEGER,
                        user_id INTEGER,
                        currency TEXT,
                        address TEXT,
                        slot INTEGER,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (guild_id, user_id, currency, slot)
                    )
                ''')

                # Volume tracking table for confirmed deals
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS volume_tracking (
                        volume_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        staff_user_id INTEGER NOT NULL,
                        client_user_id INTEGER NOT NULL,
                        deal_amount REAL NOT NULL,
                        category TEXT NOT NULL,
                        ticket_id TEXT,
                        confirmed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS tax_settings (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL UNIQUE,
                        tax_rate REAL DEFAULT 5.0,
                        ltc_address TEXT DEFAULT '',
                        usdt_bep20_address TEXT DEFAULT '',
                        logs_channel_id INTEGER DEFAULT 0,
                        report_role_ids TEXT DEFAULT '[]',
                        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS tax_ledger (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        total_tax_due REAL DEFAULT 0.0,
                        total_tax_paid REAL DEFAULT 0.0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id)
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS tax_charges (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        deal_amount_usd REAL NOT NULL,
                        i2c_rate REAL DEFAULT 0.0,
                        c2i_rate REAL DEFAULT 0.0,
                        rate_gap REAL DEFAULT 0.0,
                        profit_inr REAL NOT NULL,
                        tax_inr REAL NOT NULL,
                        tax_rate_used REAL NOT NULL,
                        ticket_id TEXT,
                        category TEXT,
                        note TEXT DEFAULT '',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS tax_payments (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        currency TEXT NOT NULL,
                        expected_amount_crypto REAL NOT NULL,
                        expected_inr REAL NOT NULL,
                        wallet_address TEXT NOT NULL,
                        txid TEXT DEFAULT '',
                        status TEXT DEFAULT 'pending',
                        confirmations INTEGER DEFAULT 0,
                        channel_id INTEGER DEFAULT 0,
                        message_id INTEGER DEFAULT 0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        confirmed_at TIMESTAMP
                    )
                ''')

                # Fine system tables
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS fine_settings (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL UNIQUE,
                        ltc_address TEXT DEFAULT '',
                        usdt_bep20_address TEXT DEFAULT '',
                        logs_channel_id INTEGER DEFAULT 0,
                        report_role_ids TEXT DEFAULT '[]',
                        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS fine_ledger (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        total_fine_due REAL DEFAULT 0.0,
                        total_fine_paid REAL DEFAULT 0.0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(guild_id, user_id)
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS fine_charges (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        issued_by INTEGER NOT NULL,
                        amount_usd REAL NOT NULL,
                        reason TEXT DEFAULT '',
                        note TEXT DEFAULT '',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS fine_payments (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        currency TEXT NOT NULL,
                        expected_amount_crypto REAL NOT NULL,
                        expected_usd REAL NOT NULL,
                        wallet_address TEXT NOT NULL,
                        txid TEXT DEFAULT '',
                        status TEXT DEFAULT 'pending',
                        confirmations INTEGER DEFAULT 0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        confirmed_at TIMESTAMP
                    )
                ''')

                # Master log system tables
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS master_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id INTEGER NOT NULL,
                        event_type TEXT NOT NULL,
                        user_id INTEGER,
                        target_id INTEGER,
                        channel_id INTEGER,
                        ticket_id TEXT,
                        extra TEXT DEFAULT '',
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')

                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS master_log_config (
                        guild_id INTEGER PRIMARY KEY,
                        channel_id INTEGER NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')

                # Recovery tokens persistent storage
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS recovery_tokens (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        token TEXT NOT NULL UNIQUE,
                        guild_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        roles TEXT NOT NULL DEFAULT '[]',
                        generated_by INTEGER NOT NULL,
                        generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        used INTEGER DEFAULT 0,
                        used_at TIMESTAMP,
                        used_by INTEGER
                    )
                ''')

                # Add columns to user_profiles if they don't exist (for existing installations)
                try:
                    cursor.execute("ALTER TABLE user_profiles ADD COLUMN deals_successful INTEGER DEFAULT 0")
                except sqlite3.OperationalError:
                    pass  # Column already exists
                try:
                    cursor.execute("ALTER TABLE user_profiles ADD COLUMN deals_unsuccessful INTEGER DEFAULT 0")
                except sqlite3.OperationalError:
                    pass  # Column already exists
                
                conn.commit()
                print("Database tables created successfully")
                
        except sqlite3.Error as e:
            print(f"Error initializing database: {e}")
    
    def create_ticket(self, ticket_id, user_id, channel_id, category, form_data=None, panel_name=None, guild_id=None):
        """Create a new ticket"""
        form_data_json = json.dumps(form_data) if form_data else None
        
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO tickets (ticket_id, user_id, guild_id, channel_id, category, form_data, panel_name)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (ticket_id, user_id, guild_id, channel_id, category, form_data_json, panel_name))
                conn.commit()
                return True
        except sqlite3.Error as e:
            print(f"Error creating ticket: {e}")
            return False
    
    def get_ticket(self, ticket_id):
        """Get ticket by ID"""
        result = self.execute_query("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,))
        if isinstance(result, list) and len(result) > 0:
            return dict(result[0])
        return None
    
    def claim_ticket(self, ticket_id, user_id):
        """Claim a ticket"""
        return self.execute_query(
            "UPDATE tickets SET claimed_by = ?, updated_at = CURRENT_TIMESTAMP WHERE ticket_id = ?",
            (user_id, ticket_id)
        )
    
    def unclaim_ticket(self, ticket_id):
        """Unclaim a ticket"""
        return self.execute_query(
            "UPDATE tickets SET claimed_by = NULL, updated_at = CURRENT_TIMESTAMP WHERE ticket_id = ?",
            (ticket_id,)
        )
    
    def close_ticket(self, ticket_id):
        """Close a ticket"""
        return self.execute_query(
            "UPDATE tickets SET status = 'closed', closed_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE ticket_id = ?",
            (ticket_id,)
        )
    
    def get_user_limits(self, user_id):
        """Get user ticket limits"""
        result = self.execute_query("SELECT * FROM user_limits WHERE user_id = ?", (user_id,))
        if isinstance(result, list) and len(result) > 0:
            return dict(result[0])
        else:
            # Create new user limits record
            self.execute_query(
                "INSERT INTO user_limits (user_id, open_tickets, total_tickets) VALUES (?, 0, 0)",
                (user_id,)
            )
            return {'user_id': user_id, 'open_tickets': 0, 'total_tickets': 0}
    
    def update_user_limits(self, user_id, open_delta, total_delta):
        """Update user ticket limits"""
        return self.execute_query('''
            UPDATE user_limits 
            SET open_tickets = open_tickets + ?, 
                total_tickets = total_tickets + ?, 
                last_updated = CURRENT_TIMESTAMP 
            WHERE user_id = ?
        ''', (open_delta, total_delta, user_id))
    
    def create_panel(self, panel_name, guild_id):
        """Create a new panel"""
        try:
            return self.execute_query(
                "INSERT INTO panels (panel_name, guild_id, categories, support_roles) VALUES (?, ?, '[]', '[]')",
                (panel_name, guild_id)
            )
        except sqlite3.IntegrityError:
            return False
    
    def get_panel(self, panel_name, guild_id):
        """Get panel by name and guild"""
        result = self.execute_query(
            "SELECT * FROM panels WHERE panel_name = ? AND guild_id = ?",
            (panel_name, guild_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return dict(result[0])
        return None
    
    def add_panel_category(self, panel_name, guild_id, category):
        """Add a category to a panel"""
        panel = self.get_panel(panel_name, guild_id)
        if not panel:
            return False
        
        try:
            categories = json.loads(panel['categories']) if panel['categories'] else []
            if category not in categories:
                categories.append(category)
                return self.execute_query(
                    "UPDATE panels SET categories = ? WHERE panel_name = ? AND guild_id = ?",
                    (json.dumps(categories), panel_name, guild_id)
                )
            return True
        except json.JSONDecodeError:
            return False
    
    def add_panel_support_role(self, panel_name, guild_id, role_id):
        """Add a support role to a panel"""
        panel = self.get_panel(panel_name, guild_id)
        if not panel:
            return False
        
        try:
            support_roles = json.loads(panel['support_roles']) if panel['support_roles'] else []
            if role_id not in support_roles:
                support_roles.append(role_id)
                return self.execute_query(
                    "UPDATE panels SET support_roles = ? WHERE panel_name = ? AND guild_id = ?",
                    (json.dumps(support_roles), panel_name, guild_id)
                )
            return True
        except json.JSONDecodeError:
            return False
    
    def update_panel_message(self, panel_name, guild_id, channel_id, message_id):
        """Update panel with message information"""
        return self.execute_query(
            "UPDATE panels SET channel_id = ?, message_id = ? WHERE panel_name = ? AND guild_id = ?",
            (channel_id, message_id, panel_name, guild_id)
        )
    
    def save_transcript(self, ticket_id, file_path):
        """Save transcript file information"""
        return self.execute_query(
            "INSERT INTO transcripts (ticket_id, file_path) VALUES (?, ?)",
            (ticket_id, file_path)
        )
    
    def get_open_tickets_count(self, user_id):
        """Get count of open tickets for a user"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM tickets WHERE user_id = ? AND status = 'open'",
            (user_id,)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def cleanup_old_transcripts(self, days=30):
        """Clean up old transcript records"""
        return self.execute_query(
            "DELETE FROM transcripts WHERE created_at < datetime('now', '-{} days')".format(days)
        )
    
    def update_ticket_form_data(self, ticket_id, form_data):
        """Update ticket form data"""
        return self.execute_query(
            "UPDATE tickets SET form_data = ?, updated_at = CURRENT_TIMESTAMP WHERE ticket_id = ?",
            (form_data, ticket_id)
        )
    
    def get_guild_prefix(self, guild_id):
        """Get custom prefix for a guild"""
        result = self.execute_query(
            "SELECT prefix FROM guild_settings WHERE guild_id = ?",
            (guild_id,)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['prefix']
        return '.'  # Default prefix
    
    def set_guild_prefix(self, guild_id, prefix):
        """Set custom prefix for a guild"""
        # Try to update first
        updated = self.execute_query(
            "UPDATE guild_settings SET prefix = ?, updated_at = CURRENT_TIMESTAMP WHERE guild_id = ?",
            (prefix, guild_id)
        )
        
        # If no rows were updated, insert new record
        if updated == 0:
            return self.execute_query(
                "INSERT INTO guild_settings (guild_id, prefix) VALUES (?, ?)",
                (guild_id, prefix)
            )
        return updated
    
    def record_successful_deal(self, guild_id, staff_user_id, deal_amount):
        """Record a successful deal for staff member"""
        # Update staff profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = deals_completed + 1, 
                   deals_successful = deals_successful + 1,
                   total_amount = total_amount + ?,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (deal_amount, guild_id, staff_user_id)
        )
        
        # If no profile exists, create one
        if result == 0:
            self.execute_query(
                """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, deals_successful, total_amount)
                   VALUES (?, ?, 'staff', 1, 1, ?)""",
                (guild_id, staff_user_id, deal_amount)
            )
    
    def record_unsuccessful_deal(self, guild_id, staff_user_id):
        """Record an unsuccessful deal for staff member (unclaimed ticket)"""
        # Update staff profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = deals_completed + 1, 
                   deals_unsuccessful = deals_unsuccessful + 1,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, staff_user_id)
        )
        
        # If no profile exists, create one
        if result == 0:
            self.execute_query(
                """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, deals_unsuccessful)
                   VALUES (?, ?, 'staff', 1, 1)""",
                (guild_id, staff_user_id)
            )
    
    def get_staff_profile(self, guild_id, user_id):
        """Get staff member's profile with success rate"""
        result = self.execute_query(
            """SELECT deals_completed, deals_successful, deals_unsuccessful, total_amount, rating 
               FROM user_profiles 
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, user_id)
        )
        
        if isinstance(result, list) and len(result) > 0:
            profile = dict(result[0])
            # Calculate success rate
            if profile['deals_completed'] > 0:
                profile['success_rate'] = (profile['deals_successful'] / profile['deals_completed']) * 100
            else:
                profile['success_rate'] = 0.0
            
            # Get staff limit
            limit_result = self.execute_query(
                "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            profile['limit_amount'] = limit_result[0]['limit_amount'] if (isinstance(limit_result, list) and len(limit_result) > 0) else 0.0
            
            return profile
        else:
            # Return default profile with limit
            limit_result = self.execute_query(
                "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            return {
                'deals_completed': 0,
                'deals_successful': 0,
                'deals_unsuccessful': 0,
                'total_amount': 0.0,
                'success_rate': 0.0,
                'rating': 0.0,
                'limit_amount': limit_result[0]['limit_amount'] if limit_result else 0.0
            }
    
    def reset_staff_profile(self, guild_id, user_id):
        """Reset a staff member's profile statistics"""
        # Reset the user profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = 0, 
                   deals_successful = 0,
                   deals_unsuccessful = 0,
                   total_amount = 0.0,
                   vouches_received = 0,
                   rating = 0.0,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, user_id)
        )
        return result > 0
    
    def create_giveaway(self, guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id=None):
        """Create a new giveaway"""
        from datetime import datetime, timedelta
        ends_at = datetime.now() + timedelta(minutes=duration_minutes)
        
        return self.execute_query(
            """INSERT INTO giveaways (guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id, ends_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id, ends_at)
        )
    
    def get_giveaway(self, giveaway_id):
        """Get giveaway by ID"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE giveaway_id = ?",
            (giveaway_id,)
        )
        return dict(result[0]) if result else None
    
    def get_giveaway_by_message(self, message_id):
        """Get giveaway by message ID"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE message_id = ?",
            (message_id,)
        )
        return dict(result[0]) if result else None
    
    def update_giveaway_message_id(self, giveaway_id, message_id):
        """Update giveaway message ID"""
        return self.execute_query(
            "UPDATE giveaways SET message_id = ? WHERE giveaway_id = ?",
            (message_id, giveaway_id)
        )
    
    def add_giveaway_participant(self, giveaway_id, user_id):
        """Add participant to giveaway"""
        giveaway = self.get_giveaway(giveaway_id)
        if not giveaway:
            return False
        
        participants = json.loads(giveaway['participants'])
        if user_id not in participants:
            participants.append(user_id)
            return self.execute_query(
                "UPDATE giveaways SET participants = ? WHERE giveaway_id = ?",
                (json.dumps(participants), giveaway_id)
            )
        return False
    
    def end_giveaway(self, giveaway_id, winners_list=None):
        """End giveaway and set winners"""
        from datetime import datetime
        winners_json = json.dumps(winners_list) if winners_list else '[]'
        return self.execute_query(
            "UPDATE giveaways SET status = 'ended', ended_at = ?, winners = ? WHERE giveaway_id = ?",
            (datetime.now(), winners_json, giveaway_id)
        )
    
    def reroll_giveaway(self, giveaway_id, new_winners):
        """Reroll giveaway with new winners"""
        return self.execute_query(
            "UPDATE giveaways SET winners = ? WHERE giveaway_id = ?",
            (json.dumps(new_winners), giveaway_id)
        )
    
    def get_active_giveaways(self, guild_id):
        """Get all active giveaways for a guild"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE guild_id = ? AND status = 'active'",
            (guild_id,)
        )
        return [dict(row) for row in result] if result else []
    
    def log_giveaway_action(self, guild_id, giveaway_id, action, user_id=None, details=None):
        """Log giveaway action"""
        return self.execute_query(
            "INSERT INTO giveaway_logs (guild_id, giveaway_id, action, user_id, details) VALUES (?, ?, ?, ?, ?)",
            (guild_id, giveaway_id, action, user_id, details)
        )
    
    # Warning system methods
    def add_warning(self, guild_id, user_id, moderator_id, reason):
        """Add a warning to a user"""
        return self.execute_query(
            "INSERT INTO user_warnings (guild_id, user_id, moderator_id, reason) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, reason)
        )
    
    def get_user_warnings(self, guild_id, user_id):
        """Get all warnings for a user"""
        result = self.execute_query(
            "SELECT * FROM user_warnings WHERE guild_id = ? AND user_id = ? ORDER BY created_at DESC",
            (guild_id, user_id)
        )
        return [dict(row) for row in result] if result else []
    
    def get_warning_count(self, guild_id, user_id):
        """Get total warning count for a user"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM user_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def remove_warning(self, warning_id):
        """Remove a specific warning"""
        return self.execute_query(
            "DELETE FROM user_warnings WHERE warning_id = ?",
            (warning_id,)
        )
    
    def clear_warnings(self, guild_id, user_id):
        """Clear all warnings for a user"""
        return self.execute_query(
            "DELETE FROM user_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
    
    # Ticket claim limit methods
    def get_claimed_tickets_count(self, guild_id, user_id):
        """Get number of tickets currently claimed by a staff member"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM tickets WHERE guild_id = ? AND claimed_by = ? AND status IN ('open', 'claimed')",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def can_claim_ticket(self, guild_id, user_id, max_claims=2):
        """Check if staff member can claim another ticket (max 2 active claims)"""
        current_claims = self.get_claimed_tickets_count(guild_id, user_id)
        return current_claims < max_claims
    
    # Break logs methods
    def set_break_logs_channel(self, guild_id, channel_id):
        """Set the break logs channel for a guild"""
        try:
            self.execute_query(
                "INSERT OR REPLACE INTO break_logs_config (guild_id, logs_channel_id, updated_at) VALUES (?, ?, ?)",
                (guild_id, channel_id, datetime.now().isoformat())
            )
            return True
        except Exception as e:
            print(f"Error setting break logs channel: {e}")
            return False
    
    def get_break_logs_channel(self, guild_id):
        """Get the break logs channel for a guild"""
        try:
            result = self.execute_query(
                "SELECT logs_channel_id FROM break_logs_config WHERE guild_id = ?",
                (guild_id,)
            )
            return result[0]['logs_channel_id'] if result else None
        except Exception as e:
            print(f"Error getting break logs channel: {e}")
            return None
    
    def get_exchange_rate(self, guild_id, category):
        """Get exchange rate for a category"""
        result = self.execute_query(
            "SELECT rate_value, rate_type FROM exchange_rates WHERE guild_id = ? AND category = ?",
            (guild_id, category)
        )
        if isinstance(result, list) and len(result) > 0:
            return dict(result[0])  # Always return dict, not sqlite3.Row
        return None
    
    def set_exchange_rate(self, guild_id, category, rate_value, rate_type='fixed'):
        """Set exchange rate for a category"""
        # Try to update first
        updated = self.execute_query(
            "UPDATE exchange_rates SET rate_value = ?, rate_type = ?, updated_at = CURRENT_TIMESTAMP WHERE guild_id = ? AND category = ?",
            (rate_value, rate_type, guild_id, category)
        )
        
        # If no rows were updated, insert new record
        if updated == 0:
            return self.execute_query(
                "INSERT INTO exchange_rates (guild_id, category, rate_value, rate_type) VALUES (?, ?, ?, ?)",
                (guild_id, category, rate_value, rate_type)
            )
        return updated
    
    def record_successful_deal(self, guild_id, staff_user_id, deal_amount):
        """Record a successful deal for staff member"""
        # Update staff profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = deals_completed + 1, 
                   deals_successful = deals_successful + 1,
                   total_amount = total_amount + ?,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (deal_amount, guild_id, staff_user_id)
        )
        
        # If no profile exists, create one
        if result == 0:
            self.execute_query(
                """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, deals_successful, total_amount)
                   VALUES (?, ?, 'staff', 1, 1, ?)""",
                (guild_id, staff_user_id, deal_amount)
            )
    
    def record_unsuccessful_deal(self, guild_id, staff_user_id):
        """Record an unsuccessful deal for staff member (unclaimed ticket)"""
        # Update staff profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = deals_completed + 1, 
                   deals_unsuccessful = deals_unsuccessful + 1,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, staff_user_id)
        )
        
        # If no profile exists, create one
        if result == 0:
            self.execute_query(
                """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, deals_unsuccessful)
                   VALUES (?, ?, 'staff', 1, 1)""",
                (guild_id, staff_user_id)
            )
    
    def get_staff_profile(self, guild_id, user_id):
        """Get staff member's profile with success rate"""
        result = self.execute_query(
            """SELECT deals_completed, deals_successful, deals_unsuccessful, total_amount, rating 
               FROM user_profiles 
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, user_id)
        )
        
        if isinstance(result, list) and len(result) > 0:
            profile = dict(result[0])
            # Calculate success rate
            if profile['deals_completed'] > 0:
                profile['success_rate'] = (profile['deals_successful'] / profile['deals_completed']) * 100
            else:
                profile['success_rate'] = 0.0
            
            # Get staff limit
            limit_result = self.execute_query(
                "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            profile['limit_amount'] = limit_result[0]['limit_amount'] if (isinstance(limit_result, list) and len(limit_result) > 0) else 0.0
            
            return profile
        else:
            # Return default profile with limit
            limit_result = self.execute_query(
                "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            return {
                'deals_completed': 0,
                'deals_successful': 0,
                'deals_unsuccessful': 0,
                'total_amount': 0.0,
                'success_rate': 0.0,
                'rating': 0.0,
                'limit_amount': limit_result[0]['limit_amount'] if limit_result else 0.0
            }
    
    def reset_staff_profile(self, guild_id, user_id):
        """Reset a staff member's profile statistics"""
        # Reset the user profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = 0, 
                   deals_successful = 0,
                   deals_unsuccessful = 0,
                   total_amount = 0.0,
                   vouches_received = 0,
                   rating = 0.0,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, user_id)
        )
        return result > 0
    
    def create_giveaway(self, guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id=None):
        """Create a new giveaway"""
        from datetime import datetime, timedelta
        ends_at = datetime.now() + timedelta(minutes=duration_minutes)
        
        return self.execute_query(
            """INSERT INTO giveaways (guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id, ends_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id, ends_at)
        )
    
    def get_giveaway(self, giveaway_id):
        """Get giveaway by ID"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE giveaway_id = ?",
            (giveaway_id,)
        )
        return dict(result[0]) if result else None
    
    def get_giveaway_by_message(self, message_id):
        """Get giveaway by message ID"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE message_id = ?",
            (message_id,)
        )
        return dict(result[0]) if result else None
    
    def update_giveaway_message_id(self, giveaway_id, message_id):
        """Update giveaway message ID"""
        return self.execute_query(
            "UPDATE giveaways SET message_id = ? WHERE giveaway_id = ?",
            (message_id, giveaway_id)
        )
    
    def add_giveaway_participant(self, giveaway_id, user_id):
        """Add participant to giveaway"""
        giveaway = self.get_giveaway(giveaway_id)
        if not giveaway:
            return False
        
        participants = json.loads(giveaway['participants'])
        if user_id not in participants:
            participants.append(user_id)
            return self.execute_query(
                "UPDATE giveaways SET participants = ? WHERE giveaway_id = ?",
                (json.dumps(participants), giveaway_id)
            )
        return False
    
    def end_giveaway(self, giveaway_id, winners_list=None):
        """End giveaway and set winners"""
        from datetime import datetime
        winners_json = json.dumps(winners_list) if winners_list else '[]'
        return self.execute_query(
            "UPDATE giveaways SET status = 'ended', ended_at = ?, winners = ? WHERE giveaway_id = ?",
            (datetime.now(), winners_json, giveaway_id)
        )
    
    def reroll_giveaway(self, giveaway_id, new_winners):
        """Reroll giveaway with new winners"""
        return self.execute_query(
            "UPDATE giveaways SET winners = ? WHERE giveaway_id = ?",
            (json.dumps(new_winners), giveaway_id)
        )
    
    def get_active_giveaways(self, guild_id):
        """Get all active giveaways for a guild"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE guild_id = ? AND status = 'active'",
            (guild_id,)
        )
        return [dict(row) for row in result] if result else []
    
    def log_giveaway_action(self, guild_id, giveaway_id, action, user_id=None, details=None):
        """Log giveaway action"""
        return self.execute_query(
            "INSERT INTO giveaway_logs (guild_id, giveaway_id, action, user_id, details) VALUES (?, ?, ?, ?, ?)",
            (guild_id, giveaway_id, action, user_id, details)
        )
    
    # Warning system methods
    def add_warning(self, guild_id, user_id, moderator_id, reason):
        """Add a warning to a user"""
        return self.execute_query(
            "INSERT INTO user_warnings (guild_id, user_id, moderator_id, reason) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, reason)
        )
    
    def get_user_warnings(self, guild_id, user_id):
        """Get all warnings for a user"""
        result = self.execute_query(
            "SELECT * FROM user_warnings WHERE guild_id = ? AND user_id = ? ORDER BY created_at DESC",
            (guild_id, user_id)
        )
        return [dict(row) for row in result] if result else []
    
    def get_warning_count(self, guild_id, user_id):
        """Get total warning count for a user"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM user_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def remove_warning(self, warning_id):
        """Remove a specific warning"""
        return self.execute_query(
            "DELETE FROM user_warnings WHERE warning_id = ?",
            (warning_id,)
        )
    
    def clear_warnings(self, guild_id, user_id):
        """Clear all warnings for a user"""
        return self.execute_query(
            "DELETE FROM user_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
    
    # Ticket claim limit methods
    def get_claimed_tickets_count(self, guild_id, user_id):
        """Get number of tickets currently claimed by a staff member"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM tickets WHERE guild_id = ? AND claimed_by = ? AND status IN ('open', 'claimed')",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def can_claim_ticket(self, guild_id, user_id, max_claims=2):
        """Check if staff member can claim another ticket (max 2 active claims)"""
        current_claims = self.get_claimed_tickets_count(guild_id, user_id)
        return current_claims < max_claims
    
    # Break logs methods
    def set_break_logs_channel(self, guild_id, channel_id):
        """Set the break logs channel for a guild"""
        try:
            self.execute_query(
                "INSERT OR REPLACE INTO break_logs_config (guild_id, logs_channel_id, updated_at) VALUES (?, ?, ?)",
                (guild_id, channel_id, datetime.now().isoformat())
            )
            return True
        except Exception as e:
            print(f"Error setting break logs channel: {e}")
            return False
    
    def get_break_logs_channel(self, guild_id):
        """Get the break logs channel for a guild"""
        try:
            result = self.execute_query(
                "SELECT logs_channel_id FROM break_logs_config WHERE guild_id = ?",
                (guild_id,)
            )
            return result[0]['logs_channel_id'] if result else None
        except Exception as e:
            print(f"Error getting break logs channel: {e}")
            return None
    
    def get_all_rates(self, guild_id):
        """Get all exchange rates for a guild"""
        return self.fetch_all(
            "SELECT category, rate_value, rate_type FROM exchange_rates WHERE guild_id = ?",
            (guild_id,)
        )
    
    def get_staff_limit(self, guild_id, user_id):
        """Get staff member's limit"""
        result = self.execute_query(
            "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['limit_amount']
        return 0.0
    
    def set_staff_limit(self, guild_id, user_id, limit_amount):
        """Set staff member's limit"""
        # Try to update first
        updated = self.execute_query(
            "UPDATE staff_limits SET limit_amount = ?, updated_at = CURRENT_TIMESTAMP WHERE guild_id = ? AND user_id = ?",
            (limit_amount, guild_id, user_id)
        )
        
        # If no rows were updated, insert new record
        if updated == 0:
            return self.execute_query(
                "INSERT INTO staff_limits (guild_id, user_id, limit_amount) VALUES (?, ?, ?)",
                (guild_id, user_id, limit_amount)
            )
        return updated
    
    def record_successful_deal(self, guild_id, staff_user_id, deal_amount):
        """Record a successful deal for staff member"""
        # Update staff profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = deals_completed + 1, 
                   deals_successful = deals_successful + 1,
                   total_amount = total_amount + ?,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (deal_amount, guild_id, staff_user_id)
        )
        
        # If no profile exists, create one
        if result == 0:
            self.execute_query(
                """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, deals_successful, total_amount)
                   VALUES (?, ?, 'staff', 1, 1, ?)""",
                (guild_id, staff_user_id, deal_amount)
            )
    
    def record_unsuccessful_deal(self, guild_id, staff_user_id):
        """Record an unsuccessful deal for staff member (unclaimed ticket)"""
        # Update staff profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = deals_completed + 1, 
                   deals_unsuccessful = deals_unsuccessful + 1,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, staff_user_id)
        )
        
        # If no profile exists, create one
        if result == 0:
            self.execute_query(
                """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, deals_unsuccessful)
                   VALUES (?, ?, 'staff', 1, 1)""",
                (guild_id, staff_user_id)
            )
    
    def get_staff_profile(self, guild_id, user_id):
        """Get staff member's profile with success rate"""
        result = self.execute_query(
            """SELECT deals_completed, deals_successful, deals_unsuccessful, total_amount, rating 
               FROM user_profiles 
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, user_id)
        )
        
        if isinstance(result, list) and len(result) > 0:
            profile = dict(result[0])
            # Calculate success rate
            if profile['deals_completed'] > 0:
                profile['success_rate'] = (profile['deals_successful'] / profile['deals_completed']) * 100
            else:
                profile['success_rate'] = 0.0
            
            # Get staff limit
            limit_result = self.execute_query(
                "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            profile['limit_amount'] = limit_result[0]['limit_amount'] if (isinstance(limit_result, list) and len(limit_result) > 0) else 0.0
            
            return profile
        else:
            # Return default profile with limit
            limit_result = self.execute_query(
                "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            return {
                'deals_completed': 0,
                'deals_successful': 0,
                'deals_unsuccessful': 0,
                'total_amount': 0.0,
                'success_rate': 0.0,
                'rating': 0.0,
                'limit_amount': limit_result[0]['limit_amount'] if limit_result else 0.0
            }
    
    def reset_staff_profile(self, guild_id, user_id):
        """Reset a staff member's profile statistics"""
        # Reset the user profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = 0, 
                   deals_successful = 0,
                   deals_unsuccessful = 0,
                   total_amount = 0.0,
                   vouches_received = 0,
                   rating = 0.0,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, user_id)
        )
        return result > 0
    
    def create_giveaway(self, guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id=None):
        """Create a new giveaway"""
        from datetime import datetime, timedelta
        ends_at = datetime.now() + timedelta(minutes=duration_minutes)
        
        return self.execute_query(
            """INSERT INTO giveaways (guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id, ends_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id, ends_at)
        )
    
    def get_giveaway(self, giveaway_id):
        """Get giveaway by ID"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE giveaway_id = ?",
            (giveaway_id,)
        )
        return dict(result[0]) if result else None
    
    def get_giveaway_by_message(self, message_id):
        """Get giveaway by message ID"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE message_id = ?",
            (message_id,)
        )
        return dict(result[0]) if result else None
    
    def update_giveaway_message_id(self, giveaway_id, message_id):
        """Update giveaway message ID"""
        return self.execute_query(
            "UPDATE giveaways SET message_id = ? WHERE giveaway_id = ?",
            (message_id, giveaway_id)
        )
    
    def add_giveaway_participant(self, giveaway_id, user_id):
        """Add participant to giveaway"""
        giveaway = self.get_giveaway(giveaway_id)
        if not giveaway:
            return False
        
        participants = json.loads(giveaway['participants'])
        if user_id not in participants:
            participants.append(user_id)
            return self.execute_query(
                "UPDATE giveaways SET participants = ? WHERE giveaway_id = ?",
                (json.dumps(participants), giveaway_id)
            )
        return False
    
    def end_giveaway(self, giveaway_id, winners_list=None):
        """End giveaway and set winners"""
        from datetime import datetime
        winners_json = json.dumps(winners_list) if winners_list else '[]'
        return self.execute_query(
            "UPDATE giveaways SET status = 'ended', ended_at = ?, winners = ? WHERE giveaway_id = ?",
            (datetime.now(), winners_json, giveaway_id)
        )
    
    def reroll_giveaway(self, giveaway_id, new_winners):
        """Reroll giveaway with new winners"""
        return self.execute_query(
            "UPDATE giveaways SET winners = ? WHERE giveaway_id = ?",
            (json.dumps(new_winners), giveaway_id)
        )
    
    def get_active_giveaways(self, guild_id):
        """Get all active giveaways for a guild"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE guild_id = ? AND status = 'active'",
            (guild_id,)
        )
        return [dict(row) for row in result] if result else []
    
    def log_giveaway_action(self, guild_id, giveaway_id, action, user_id=None, details=None):
        """Log giveaway action"""
        return self.execute_query(
            "INSERT INTO giveaway_logs (guild_id, giveaway_id, action, user_id, details) VALUES (?, ?, ?, ?, ?)",
            (guild_id, giveaway_id, action, user_id, details)
        )
    
    # Warning system methods
    def add_warning(self, guild_id, user_id, moderator_id, reason):
        """Add a warning to a user"""
        return self.execute_query(
            "INSERT INTO user_warnings (guild_id, user_id, moderator_id, reason) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, reason)
        )
    
    def get_user_warnings(self, guild_id, user_id):
        """Get all warnings for a user"""
        result = self.execute_query(
            "SELECT * FROM user_warnings WHERE guild_id = ? AND user_id = ? ORDER BY created_at DESC",
            (guild_id, user_id)
        )
        return [dict(row) for row in result] if result else []
    
    def get_warning_count(self, guild_id, user_id):
        """Get total warning count for a user"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM user_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def remove_warning(self, warning_id):
        """Remove a specific warning"""
        return self.execute_query(
            "DELETE FROM user_warnings WHERE warning_id = ?",
            (warning_id,)
        )
    
    def clear_warnings(self, guild_id, user_id):
        """Clear all warnings for a user"""
        return self.execute_query(
            "DELETE FROM user_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
    
    # Ticket claim limit methods
    def get_claimed_tickets_count(self, guild_id, user_id):
        """Get number of tickets currently claimed by a staff member"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM tickets WHERE guild_id = ? AND claimed_by = ? AND status IN ('open', 'claimed')",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def can_claim_ticket(self, guild_id, user_id, max_claims=2):
        """Check if staff member can claim another ticket (max 2 active claims)"""
        current_claims = self.get_claimed_tickets_count(guild_id, user_id)
        return current_claims < max_claims
    
    # Break logs methods
    def set_break_logs_channel(self, guild_id, channel_id):
        """Set the break logs channel for a guild"""
        try:
            self.execute_query(
                "INSERT OR REPLACE INTO break_logs_config (guild_id, logs_channel_id, updated_at) VALUES (?, ?, ?)",
                (guild_id, channel_id, datetime.now().isoformat())
            )
            return True
        except Exception as e:
            print(f"Error setting break logs channel: {e}")
            return False
    
    def get_break_logs_channel(self, guild_id):
        """Get the break logs channel for a guild"""
        try:
            result = self.execute_query(
                "SELECT logs_channel_id FROM break_logs_config WHERE guild_id = ?",
                (guild_id,)
            )
            return result[0]['logs_channel_id'] if result else None
        except Exception as e:
            print(f"Error getting break logs channel: {e}")
            return None
    
    def get_custom_form(self, guild_id, category):
        """Get custom form for a category"""
        result = self.execute_query(
            "SELECT form_fields FROM custom_forms WHERE guild_id = ? AND category = ?",
            (guild_id, category)
        )
        if isinstance(result, list) and len(result) > 0:
            return json.loads(result[0]['form_fields'])
        return None
    
    def set_custom_form(self, guild_id, category, form_fields):
        """Set custom form for a category"""
        form_fields_json = json.dumps(form_fields)
        
        # Try to update first
        updated = self.execute_query(
            "UPDATE custom_forms SET form_fields = ?, updated_at = CURRENT_TIMESTAMP WHERE guild_id = ? AND category = ?",
            (form_fields_json, guild_id, category)
        )
        
        # If no rows were updated, insert new record
        if updated == 0:
            return self.execute_query(
                "INSERT INTO custom_forms (guild_id, category, form_fields) VALUES (?, ?, ?)",
                (guild_id, category, form_fields_json)
            )
        return updated
    
    def record_successful_deal(self, guild_id, staff_user_id, deal_amount):
        """Record a successful deal for staff member"""
        # Update staff profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = deals_completed + 1, 
                   deals_successful = deals_successful + 1,
                   total_amount = total_amount + ?,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (deal_amount, guild_id, staff_user_id)
        )
        
        # If no profile exists, create one
        if result == 0:
            self.execute_query(
                """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, deals_successful, total_amount)
                   VALUES (?, ?, 'staff', 1, 1, ?)""",
                (guild_id, staff_user_id, deal_amount)
            )
    
    def record_unsuccessful_deal(self, guild_id, staff_user_id):
        """Record an unsuccessful deal for staff member (unclaimed ticket)"""
        # Update staff profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = deals_completed + 1, 
                   deals_unsuccessful = deals_unsuccessful + 1,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, staff_user_id)
        )
        
        # If no profile exists, create one
        if result == 0:
            self.execute_query(
                """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, deals_unsuccessful)
                   VALUES (?, ?, 'staff', 1, 1)""",
                (guild_id, staff_user_id)
            )
    
    def get_staff_profile(self, guild_id, user_id):
        """Get staff member's profile with success rate"""
        result = self.execute_query(
            """SELECT deals_completed, deals_successful, deals_unsuccessful, total_amount, rating 
               FROM user_profiles 
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, user_id)
        )
        
        if isinstance(result, list) and len(result) > 0:
            profile = dict(result[0])
            # Calculate success rate
            if profile['deals_completed'] > 0:
                profile['success_rate'] = (profile['deals_successful'] / profile['deals_completed']) * 100
            else:
                profile['success_rate'] = 0.0
            
            # Get staff limit
            limit_result = self.execute_query(
                "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            profile['limit_amount'] = limit_result[0]['limit_amount'] if (isinstance(limit_result, list) and len(limit_result) > 0) else 0.0
            
            return profile
        else:
            # Return default profile with limit
            limit_result = self.execute_query(
                "SELECT limit_amount FROM staff_limits WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            return {
                'deals_completed': 0,
                'deals_successful': 0,
                'deals_unsuccessful': 0,
                'total_amount': 0.0,
                'success_rate': 0.0,
                'rating': 0.0,
                'limit_amount': limit_result[0]['limit_amount'] if limit_result else 0.0
            }
    
    def reset_staff_profile(self, guild_id, user_id):
        """Reset a staff member's profile statistics"""
        # Reset the user profile
        result = self.execute_query(
            """UPDATE user_profiles 
               SET deals_completed = 0, 
                   deals_successful = 0,
                   deals_unsuccessful = 0,
                   total_amount = 0.0,
                   vouches_received = 0,
                   rating = 0.0,
                   last_activity = CURRENT_TIMESTAMP
               WHERE guild_id = ? AND user_id = ? AND profile_type = 'staff'""",
            (guild_id, user_id)
        )
        return result > 0
    
    def create_giveaway(self, guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id=None):
        """Create a new giveaway"""
        from datetime import datetime, timedelta
        ends_at = datetime.now() + timedelta(minutes=duration_minutes)
        
        return self.execute_query(
            """INSERT INTO giveaways (guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id, ends_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (guild_id, channel_id, creator_id, prize, duration_minutes, winner_count, min_role_id, ends_at)
        )
    
    def get_giveaway(self, giveaway_id):
        """Get giveaway by ID"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE giveaway_id = ?",
            (giveaway_id,)
        )
        return dict(result[0]) if result else None
    
    def get_giveaway_by_message(self, message_id):
        """Get giveaway by message ID"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE message_id = ?",
            (message_id,)
        )
        return dict(result[0]) if result else None
    
    def update_giveaway_message_id(self, giveaway_id, message_id):
        """Update giveaway message ID"""
        return self.execute_query(
            "UPDATE giveaways SET message_id = ? WHERE giveaway_id = ?",
            (message_id, giveaway_id)
        )
    
    def add_giveaway_participant(self, giveaway_id, user_id):
        """Add participant to giveaway"""
        giveaway = self.get_giveaway(giveaway_id)
        if not giveaway:
            return False
        
        participants = json.loads(giveaway['participants'])
        if user_id not in participants:
            participants.append(user_id)
            return self.execute_query(
                "UPDATE giveaways SET participants = ? WHERE giveaway_id = ?",
                (json.dumps(participants), giveaway_id)
            )
        return False
    
    def end_giveaway(self, giveaway_id, winners_list=None):
        """End giveaway and set winners"""
        from datetime import datetime
        winners_json = json.dumps(winners_list) if winners_list else '[]'
        return self.execute_query(
            "UPDATE giveaways SET status = 'ended', ended_at = ?, winners = ? WHERE giveaway_id = ?",
            (datetime.now(), winners_json, giveaway_id)
        )
    
    def reroll_giveaway(self, giveaway_id, new_winners):
        """Reroll giveaway with new winners"""
        return self.execute_query(
            "UPDATE giveaways SET winners = ? WHERE giveaway_id = ?",
            (json.dumps(new_winners), giveaway_id)
        )
    
    def get_active_giveaways(self, guild_id):
        """Get all active giveaways for a guild"""
        result = self.execute_query(
            "SELECT * FROM giveaways WHERE guild_id = ? AND status = 'active'",
            (guild_id,)
        )
        return [dict(row) for row in result] if result else []
    
    def log_giveaway_action(self, guild_id, giveaway_id, action, user_id=None, details=None):
        """Log giveaway action"""
        return self.execute_query(
            "INSERT INTO giveaway_logs (guild_id, giveaway_id, action, user_id, details) VALUES (?, ?, ?, ?, ?)",
            (guild_id, giveaway_id, action, user_id, details)
        )
    
    # Warning system methods
    def add_warning(self, guild_id, user_id, moderator_id, reason):
        """Add a warning to a user"""
        return self.execute_query(
            "INSERT INTO user_warnings (guild_id, user_id, moderator_id, reason) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, reason)
        )
    
    def get_user_warnings(self, guild_id, user_id):
        """Get all warnings for a user"""
        result = self.execute_query(
            "SELECT * FROM user_warnings WHERE guild_id = ? AND user_id = ? ORDER BY created_at DESC",
            (guild_id, user_id)
        )
        return [dict(row) for row in result] if result else []
    
    def get_warning_count(self, guild_id, user_id):
        """Get total warning count for a user"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM user_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def remove_warning(self, warning_id):
        """Remove a specific warning"""
        return self.execute_query(
            "DELETE FROM user_warnings WHERE warning_id = ?",
            (warning_id,)
        )
    
    def clear_warnings(self, guild_id, user_id):
        """Clear all warnings for a user"""
        return self.execute_query(
            "DELETE FROM user_warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id)
        )
    
    # Ticket claim limit methods
    def get_claimed_tickets_count(self, guild_id, user_id):
        """Get number of tickets currently claimed by a staff member"""
        result = self.execute_query(
            "SELECT COUNT(*) as count FROM tickets WHERE guild_id = ? AND claimed_by = ? AND status IN ('open', 'claimed')",
            (guild_id, user_id)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def can_claim_ticket(self, guild_id, user_id, max_claims=2):
        """Check if staff member can claim another ticket (max 2 active claims)"""
        current_claims = self.get_claimed_tickets_count(guild_id, user_id)
        return current_claims < max_claims
    
    # Break logs methods
    def set_break_logs_channel(self, guild_id, channel_id):
        """Set the break logs channel for a guild"""
        try:
            self.execute_query(
                "INSERT OR REPLACE INTO break_logs_config (guild_id, logs_channel_id, updated_at) VALUES (?, ?, ?)",
                (guild_id, channel_id, datetime.now().isoformat())
            )
            return True
        except Exception as e:
            print(f"Error setting break logs channel: {e}")
            return False
    
    def get_break_logs_channel(self, guild_id):
        """Get the break logs channel for a guild"""
        try:
            result = self.execute_query(
                "SELECT logs_channel_id FROM break_logs_config WHERE guild_id = ?",
                (guild_id,)
            )
            return result[0]['logs_channel_id'] if result else None
        except Exception as e:
            print(f"Error getting break logs channel: {e}")
            return None

    def set_ltc_address(self, guild_id, user_id, ltc_address):
        """Save or update a user's LTC address"""
        try:
            existing = self.execute_query(
                "SELECT id FROM user_ltc_addresses WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            if existing:
                self.execute_query(
                    "UPDATE user_ltc_addresses SET ltc_address = ?, updated_at = CURRENT_TIMESTAMP WHERE guild_id = ? AND user_id = ?",
                    (ltc_address, guild_id, user_id)
                )
            else:
                self.execute_query(
                    "INSERT INTO user_ltc_addresses (guild_id, user_id, ltc_address) VALUES (?, ?, ?)",
                    (guild_id, user_id, ltc_address)
                )
            return True
        except Exception as e:
            print(f"Error saving LTC address: {e}")
            return False

    def get_ltc_address(self, guild_id, user_id):
        """Get a user's saved LTC address"""
        try:
            result = self.execute_query(
                "SELECT ltc_address FROM user_ltc_addresses WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id)
            )
            return result[0]['ltc_address'] if result else None
        except Exception as e:
            print(f"Error getting LTC address: {e}")
            return None

    def record_volume(self, guild_id, staff_user_id, client_user_id, deal_amount, category, ticket_id=None):
        """Record a confirmed deal in volume tracking"""
        try:
            self.execute_query(
                """INSERT INTO volume_tracking (guild_id, staff_user_id, client_user_id, deal_amount, category, ticket_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (guild_id, staff_user_id, client_user_id, deal_amount, category, ticket_id)
            )
            return True
        except Exception as e:
            print(f"Error recording volume: {e}")
            return False

    def get_volume_stats(self, guild_id):
        """Get volume statistics for a guild (daily/weekly/monthly/all-time)"""
        from datetime import timedelta
        now = datetime.now()
        day_ago = (now - timedelta(days=1)).isoformat()
        week_ago = (now - timedelta(weeks=1)).isoformat()
        month_ago = (now - timedelta(days=30)).isoformat()

        def get_sum(since=None):
            if since:
                result = self.execute_query(
                    "SELECT SUM(deal_amount) as total, COUNT(*) as count FROM volume_tracking WHERE guild_id = ? AND confirmed_at >= ?",
                    (guild_id, since)
                )
            else:
                result = self.execute_query(
                    "SELECT SUM(deal_amount) as total, COUNT(*) as count FROM volume_tracking WHERE guild_id = ?",
                    (guild_id,)
                )
            if result and len(result) > 0:
                row = dict(result[0])
                return row.get('total') or 0.0, row.get('count') or 0
            return 0.0, 0

        daily_amount, daily_count = get_sum(day_ago)
        weekly_amount, weekly_count = get_sum(week_ago)
        monthly_amount, monthly_count = get_sum(month_ago)
        alltime_amount, alltime_count = get_sum()

        return {
            'daily': {'amount': daily_amount, 'count': daily_count},
            'weekly': {'amount': weekly_amount, 'count': weekly_count},
            'monthly': {'amount': monthly_amount, 'count': monthly_count},
            'alltime': {'amount': alltime_amount, 'count': alltime_count},
        }

    def get_exchange_history(self, guild_id, limit=10, user_id=None):
        """Get recent exchange history for a guild or specific user"""
        try:
            if user_id:
                result = self.execute_query(
                    """SELECT * FROM volume_tracking 
                       WHERE guild_id = ? AND (staff_user_id = ? OR client_user_id = ?)
                       ORDER BY confirmed_at DESC LIMIT ?""",
                    (guild_id, user_id, user_id, limit)
                )
            else:
                result = self.execute_query(
                    "SELECT * FROM volume_tracking WHERE guild_id = ? ORDER BY confirmed_at DESC LIMIT ?",
                    (guild_id, limit)
                )
            return [dict(r) for r in result] if result else []
        except Exception as e:
            print(f"Error getting exchange history: {e}")
            return []

    def reset_guild_volume(self, guild_id):
        """Reset all volume tracking for a guild"""
        try:
            self.execute_query("DELETE FROM volume_tracking WHERE guild_id = ?", (guild_id,))
            return True
        except Exception as e:
            print(f"Error resetting guild volume: {e}")
            return False

    # ─── TAX SYSTEM ───────────────────────────────────────────────

    def get_tax_settings(self, guild_id):
        """Get tax settings for a guild"""
        try:
            result = self.execute_query(
                "SELECT * FROM tax_settings WHERE guild_id = ?", (guild_id,)
            )
            if result:
                return dict(result[0])
            return {
                'guild_id': guild_id, 'tax_rate': 5.0,
                'ltc_address': '', 'usdt_bep20_address': '',
                'logs_channel_id': 0, 'report_role_ids': '[]'
            }
        except Exception as e:
            print(f"Error getting tax settings: {e}")
            return {'guild_id': guild_id, 'tax_rate': 5.0, 'ltc_address': '', 'usdt_bep20_address': '', 'logs_channel_id': 0, 'report_role_ids': '[]'}

    def update_tax_settings(self, guild_id, **kwargs):
        """Update tax settings for a guild"""
        try:
            existing = self.execute_query("SELECT id FROM tax_settings WHERE guild_id = ?", (guild_id,))
            if existing:
                set_clause = ", ".join(f"{k} = ?" for k in kwargs)
                self.execute_query(
                    f"UPDATE tax_settings SET {set_clause}, last_updated = CURRENT_TIMESTAMP WHERE guild_id = ?",
                    list(kwargs.values()) + [guild_id]
                )
            else:
                cols = ", ".join(["guild_id"] + list(kwargs.keys()))
                placeholders = ", ".join(["?"] * (len(kwargs) + 1))
                self.execute_query(
                    f"INSERT INTO tax_settings ({cols}) VALUES ({placeholders})",
                    [guild_id] + list(kwargs.values())
                )
            return True
        except Exception as e:
            print(f"Error updating tax settings: {e}")
            return False

    def get_tax_ledger(self, guild_id, user_id):
        """Get tax ledger for a user"""
        try:
            result = self.execute_query(
                "SELECT * FROM tax_ledger WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)
            )
            if result:
                row = dict(result[0])
                row['balance'] = round(row['total_tax_due'] - row['total_tax_paid'], 2)
                return row
            return {'guild_id': guild_id, 'user_id': user_id, 'total_tax_due': 0.0, 'total_tax_paid': 0.0, 'balance': 0.0}
        except Exception as e:
            print(f"Error getting tax ledger: {e}")
            return {'total_tax_due': 0.0, 'total_tax_paid': 0.0, 'balance': 0.0}

    def add_tax_charge(self, guild_id, user_id, deal_amount_usd, i2c_rate, c2i_rate, profit_inr, tax_inr, tax_rate_used, ticket_id=None, category=None, note=''):
        """Record a new tax charge and update ledger"""
        try:
            self.execute_query(
                """INSERT INTO tax_charges (guild_id, user_id, deal_amount_usd, i2c_rate, c2i_rate, rate_gap, profit_inr, tax_inr, tax_rate_used, ticket_id, category, note)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (guild_id, user_id, deal_amount_usd, i2c_rate, c2i_rate, round(i2c_rate - c2i_rate, 4), profit_inr, tax_inr, tax_rate_used, ticket_id, category, note)
            )
            self.execute_query(
                """INSERT INTO tax_ledger (guild_id, user_id, total_tax_due, total_tax_paid)
                   VALUES (?, ?, ?, 0.0)
                   ON CONFLICT(guild_id, user_id) DO UPDATE SET
                       total_tax_due = total_tax_due + ?,
                       last_updated = CURRENT_TIMESTAMP""",
                (guild_id, user_id, tax_inr, tax_inr)
            )
            return True
        except Exception as e:
            print(f"Error adding tax charge: {e}")
            return False

    def add_tax_payment_record(self, guild_id, user_id, amount_inr, note='Manual payment'):
        """Manually mark tax as paid (owner-triggered)"""
        try:
            self.execute_query(
                """UPDATE tax_ledger SET total_tax_paid = total_tax_paid + ?, last_updated = CURRENT_TIMESTAMP
                   WHERE guild_id = ? AND user_id = ?""",
                (amount_inr, guild_id, user_id)
            )
            self.execute_query(
                """INSERT INTO tax_charges (guild_id, user_id, deal_amount_usd, profit_inr, tax_inr, tax_rate_used, note)
                   VALUES (?, ?, 0, 0, ?, 0, ?)""",
                (guild_id, user_id, -abs(amount_inr), note)
            )
            return True
        except Exception as e:
            print(f"Error adding tax payment: {e}")
            return False

    def manual_tax_add(self, guild_id, user_id, amount_inr, note='Manual tax added by owner'):
        """Manually add tax amount to user's due balance"""
        try:
            self.execute_query(
                """INSERT INTO tax_ledger (guild_id, user_id, total_tax_due, total_tax_paid)
                   VALUES (?, ?, ?, 0.0)
                   ON CONFLICT(guild_id, user_id) DO UPDATE SET
                       total_tax_due = total_tax_due + ?,
                       last_updated = CURRENT_TIMESTAMP""",
                (guild_id, user_id, amount_inr, amount_inr)
            )
            self.execute_query(
                """INSERT INTO tax_charges (guild_id, user_id, deal_amount_usd, profit_inr, tax_inr, tax_rate_used, note)
                   VALUES (?, ?, 0, 0, ?, 0, ?)""",
                (guild_id, user_id, amount_inr, note)
            )
            return True
        except Exception as e:
            print(f"Error manually adding tax: {e}")
            return False

    def manual_tax_deduct(self, guild_id, user_id, amount_inr, note='Manual deduction by owner'):
        """Manually deduct from user's tax due (doesn't count as payment)"""
        try:
            self.execute_query(
                """UPDATE tax_ledger SET total_tax_due = MAX(0, total_tax_due - ?), last_updated = CURRENT_TIMESTAMP
                   WHERE guild_id = ? AND user_id = ?""",
                (amount_inr, guild_id, user_id)
            )
            self.execute_query(
                """INSERT INTO tax_charges (guild_id, user_id, deal_amount_usd, profit_inr, tax_inr, tax_rate_used, note)
                   VALUES (?, ?, 0, 0, ?, 0, ?)""",
                (guild_id, user_id, -abs(amount_inr), note)
            )
            return True
        except Exception as e:
            print(f"Error manually deducting tax: {e}")
            return False

    def reset_user_tax(self, guild_id, user_id):
        """Reset all tax data for a user"""
        try:
            self.execute_query("DELETE FROM tax_ledger WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            self.execute_query("DELETE FROM tax_charges WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            self.execute_query("DELETE FROM tax_payments WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            return True
        except Exception as e:
            print(f"Error resetting user tax: {e}")
            return False

    def get_tax_history(self, guild_id, user_id, limit=20):
        """Get tax charge history for a user"""
        try:
            result = self.execute_query(
                """SELECT * FROM tax_charges WHERE guild_id = ? AND user_id = ?
                   ORDER BY created_at DESC LIMIT ?""",
                (guild_id, user_id, limit)
            )
            return [dict(r) for r in result] if result else []
        except Exception as e:
            print(f"Error getting tax history: {e}")
            return []

    def create_tax_payment(self, guild_id, user_id, currency, expected_crypto, expected_inr, wallet_address):
        """Create a pending tax payment record"""
        try:
            self.execute_query(
                """INSERT INTO tax_payments (guild_id, user_id, currency, expected_amount_crypto, expected_inr, wallet_address, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'pending')""",
                (guild_id, user_id, currency, expected_crypto, expected_inr, wallet_address)
            )
            result = self.execute_query(
                "SELECT id FROM tax_payments WHERE guild_id = ? AND user_id = ? ORDER BY id DESC LIMIT 1",
                (guild_id, user_id)
            )
            return dict(result[0])['id'] if result else None
        except Exception as e:
            print(f"Error creating tax payment: {e}")
            return None

    def update_tax_payment(self, payment_id, **kwargs):
        """Update a tax payment record"""
        try:
            set_clause = ", ".join(f"{k} = ?" for k in kwargs)
            self.execute_query(
                f"UPDATE tax_payments SET {set_clause} WHERE id = ?",
                list(kwargs.values()) + [payment_id]
            )
            return True
        except Exception as e:
            print(f"Error updating tax payment: {e}")
            return False

    def get_pending_tax_payments(self):
        """Get all pending tax payments (for background monitoring)"""
        try:
            result = self.execute_query(
                "SELECT * FROM tax_payments WHERE status = 'pending' ORDER BY created_at ASC"
            )
            return [dict(r) for r in result] if result else []
        except Exception as e:
            print(f"Error getting pending tax payments: {e}")
            return []

    def confirm_tax_payment(self, payment_id, guild_id, user_id, txid, amount_inr):
        """Confirm a tax payment and update ledger"""
        try:
            self.execute_query(
                "UPDATE tax_payments SET status = 'confirmed', txid = ?, confirmed_at = CURRENT_TIMESTAMP WHERE id = ?",
                (txid, payment_id)
            )
            self.execute_query(
                """UPDATE tax_ledger SET total_tax_paid = total_tax_paid + ?, last_updated = CURRENT_TIMESTAMP
                   WHERE guild_id = ? AND user_id = ?""",
                (amount_inr, guild_id, user_id)
            )
            return True
        except Exception as e:
            print(f"Error confirming tax payment: {e}")
            return False

    def get_all_tax_ledgers(self, guild_id):
        """Get all tax ledger entries for a guild (for .tax panel overview)"""
        try:
            result = self.execute_query(
                """SELECT tl.*, (tl.total_tax_due - tl.total_tax_paid) as balance
                   FROM tax_ledger tl WHERE tl.guild_id = ?
                   ORDER BY balance DESC""",
                (guild_id,)
            )
            return [dict(r) for r in result] if result else []
        except Exception as e:
            print(f"Error getting all tax ledgers: {e}")
            return []

    def get_tax_stats(self, guild_id, user_id):
        """Get detailed tax stats for .tax command (all-time, monthly, weekly, daily)"""
        import datetime
        now = datetime.datetime.utcnow()
        day_ago = (now - datetime.timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')
        week_ago = (now - datetime.timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S')
        month_ago = (now - datetime.timedelta(days=30)).strftime('%Y-%m-%d %H:%M:%S')

        def get_period_tax(since=None):
            if since:
                r = self.execute_query(
                    "SELECT COALESCE(SUM(tax_inr), 0) as total FROM tax_charges WHERE guild_id = ? AND user_id = ? AND tax_inr > 0 AND created_at >= ?",
                    (guild_id, user_id, since)
                )
            else:
                r = self.execute_query(
                    "SELECT COALESCE(SUM(tax_inr), 0) as total FROM tax_charges WHERE guild_id = ? AND user_id = ? AND tax_inr > 0",
                    (guild_id, user_id)
                )
            return round(dict(r[0])['total'], 2) if r else 0.0

        ledger = self.get_tax_ledger(guild_id, user_id)
        return {
            'ledger': ledger,
            'daily_charged': get_period_tax(day_ago),
            'weekly_charged': get_period_tax(week_ago),
            'monthly_charged': get_period_tax(month_ago),
            'alltime_charged': get_period_tax(),
        }

    # ═══════════════════════════════════════════════════════════════
    #  FINE SYSTEM METHODS
    # ═══════════════════════════════════════════════════════════════

    def get_fine_settings(self, guild_id):
        """Get fine system settings for a guild"""
        try:
            result = self.fetch_one("SELECT * FROM fine_settings WHERE guild_id = ?", (guild_id,))
            if result:
                return result
            return {'guild_id': guild_id, 'ltc_address': '', 'usdt_bep20_address': '', 'logs_channel_id': 0, 'report_role_ids': '[]'}
        except Exception as e:
            print(f"Error getting fine settings: {e}")
            return {'guild_id': guild_id, 'ltc_address': '', 'usdt_bep20_address': '', 'logs_channel_id': 0, 'report_role_ids': '[]'}

    def update_fine_settings(self, guild_id, **kwargs):
        """Update fine system settings"""
        try:
            existing = self.fetch_one("SELECT id FROM fine_settings WHERE guild_id = ?", (guild_id,))
            if existing:
                set_clause = ", ".join(f"{k} = ?" for k in kwargs)
                values = list(kwargs.values()) + [guild_id]
                self.execute_query(f"UPDATE fine_settings SET {set_clause}, last_updated = CURRENT_TIMESTAMP WHERE guild_id = ?", values)
            else:
                self.execute_query("INSERT INTO fine_settings (guild_id) VALUES (?)", (guild_id,))
                if kwargs:
                    set_clause = ", ".join(f"{k} = ?" for k in kwargs)
                    values = list(kwargs.values()) + [guild_id]
                    self.execute_query(f"UPDATE fine_settings SET {set_clause} WHERE guild_id = ?", values)
            return True
        except Exception as e:
            print(f"Error updating fine settings: {e}")
            return False

    def get_fine_ledger(self, guild_id, user_id):
        """Get fine ledger for a user"""
        try:
            result = self.execute_query(
                "SELECT * FROM fine_ledger WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)
            )
            if result:
                row = dict(result[0])
                row['balance'] = round(row['total_fine_due'] - row['total_fine_paid'], 2)
                return row
            return {'guild_id': guild_id, 'user_id': user_id, 'total_fine_due': 0.0, 'total_fine_paid': 0.0, 'balance': 0.0}
        except Exception as e:
            print(f"Error getting fine ledger: {e}")
            return {'total_fine_due': 0.0, 'total_fine_paid': 0.0, 'balance': 0.0}

    def add_fine(self, guild_id, user_id, issued_by, amount_usd, reason=''):
        """Add a fine to a user (admin/owner only)"""
        try:
            self.execute_query(
                "INSERT INTO fine_charges (guild_id, user_id, issued_by, amount_usd, reason) VALUES (?, ?, ?, ?, ?)",
                (guild_id, user_id, issued_by, amount_usd, reason)
            )
            self.execute_query(
                """INSERT INTO fine_ledger (guild_id, user_id, total_fine_due, total_fine_paid)
                   VALUES (?, ?, ?, 0.0)
                   ON CONFLICT(guild_id, user_id) DO UPDATE SET
                       total_fine_due = total_fine_due + ?,
                       last_updated = CURRENT_TIMESTAMP""",
                (guild_id, user_id, amount_usd, amount_usd)
            )
            return True
        except Exception as e:
            print(f"Error adding fine: {e}")
            return False

    def get_all_fine_ledgers(self, guild_id):
        """Get all fine ledger entries for a guild"""
        try:
            result = self.execute_query(
                """SELECT fl.*, (fl.total_fine_due - fl.total_fine_paid) as balance
                   FROM fine_ledger fl WHERE fl.guild_id = ?
                   ORDER BY balance DESC""",
                (guild_id,)
            )
            return [dict(r) for r in result] if result else []
        except Exception as e:
            print(f"Error getting all fine ledgers: {e}")
            return []

    def get_fine_history(self, guild_id, user_id, limit=15):
        """Get fine charge history for a user"""
        try:
            result = self.execute_query(
                "SELECT * FROM fine_charges WHERE guild_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT ?",
                (guild_id, user_id, limit)
            )
            return [dict(r) for r in result] if result else []
        except Exception as e:
            print(f"Error getting fine history: {e}")
            return []

    def create_fine_payment(self, guild_id, user_id, currency, expected_crypto, expected_usd, wallet_address):
        """Create a pending fine payment record"""
        try:
            self.execute_query(
                """INSERT INTO fine_payments (guild_id, user_id, currency, expected_amount_crypto, expected_usd, wallet_address, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'pending')""",
                (guild_id, user_id, currency, expected_crypto, expected_usd, wallet_address)
            )
            result = self.execute_query(
                "SELECT id FROM fine_payments WHERE guild_id = ? AND user_id = ? ORDER BY id DESC LIMIT 1",
                (guild_id, user_id)
            )
            return dict(result[0])['id'] if result else None
        except Exception as e:
            print(f"Error creating fine payment: {e}")
            return None

    def confirm_fine_payment(self, payment_id, guild_id, user_id, amount_usd):
        """Confirm a fine payment and update ledger"""
        try:
            self.execute_query(
                "UPDATE fine_payments SET status = 'confirmed', confirmed_at = CURRENT_TIMESTAMP WHERE id = ?",
                (payment_id,)
            )
            self.execute_query(
                """UPDATE fine_ledger SET total_fine_paid = total_fine_paid + ?, last_updated = CURRENT_TIMESTAMP
                   WHERE guild_id = ? AND user_id = ?""",
                (amount_usd, guild_id, user_id)
            )
            return True
        except Exception as e:
            print(f"Error confirming fine payment: {e}")
            return False

    def mark_fine_paid(self, guild_id, user_id, amount_usd):
        """Manually mark fine as paid (owner-triggered)"""
        try:
            self.execute_query(
                """UPDATE fine_ledger SET total_fine_paid = total_fine_paid + ?, last_updated = CURRENT_TIMESTAMP
                   WHERE guild_id = ? AND user_id = ?""",
                (amount_usd, guild_id, user_id)
            )
            return True
        except Exception as e:
            print(f"Error marking fine as paid: {e}")
            return False

    def add_fine_manual(self, guild_id, user_id, issued_by, amount_usd, reason='Manual fine added by owner'):
        """Manually add a fine charge without issuing DM (owner-triggered)"""
        try:
            self.execute_query(
                "INSERT INTO fine_charges (guild_id, user_id, issued_by, amount_usd, reason) VALUES (?, ?, ?, ?, ?)",
                (guild_id, user_id, issued_by, amount_usd, reason)
            )
            self.execute_query(
                """INSERT INTO fine_ledger (guild_id, user_id, total_fine_due, total_fine_paid)
                   VALUES (?, ?, ?, 0.0)
                   ON CONFLICT(guild_id, user_id) DO UPDATE SET
                       total_fine_due = total_fine_due + ?,
                       last_updated = CURRENT_TIMESTAMP""",
                (guild_id, user_id, amount_usd, amount_usd)
            )
            return True
        except Exception as e:
            print(f"Error adding manual fine: {e}")
            return False

    def deduct_fine_manual(self, guild_id, user_id, amount_usd, reason='Manual deduction by owner'):
        """Manually deduct from fine due (not fine paid) — owner-triggered"""
        try:
            self.execute_query(
                """UPDATE fine_ledger SET total_fine_due = MAX(0, total_fine_due - ?), last_updated = CURRENT_TIMESTAMP
                   WHERE guild_id = ? AND user_id = ?""",
                (amount_usd, guild_id, user_id)
            )
            return True
        except Exception as e:
            print(f"Error deducting manual fine: {e}")
            return False

    def reset_user_fine(self, guild_id, user_id):
        """Reset all fine data for a user"""
        try:
            self.execute_query("DELETE FROM fine_ledger WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            self.execute_query("DELETE FROM fine_charges WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            self.execute_query("DELETE FROM fine_payments WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
            return True
        except Exception as e:
            print(f"Error resetting user fine: {e}")
            return False

    # ═══════════════════════════════════════════════════════════════
    #  MASTER LOG SYSTEM METHODS
    # ═══════════════════════════════════════════════════════════════

    def set_master_log_channel(self, guild_id, channel_id):
        """Set the master log channel for a guild"""
        try:
            self.execute_query(
                """INSERT INTO master_log_config (guild_id, channel_id)
                   VALUES (?, ?)
                   ON CONFLICT(guild_id) DO UPDATE SET channel_id = ?""",
                (guild_id, channel_id, channel_id)
            )
            return True
        except Exception as e:
            print(f"Error setting master log channel: {e}")
            return False

    def get_master_log_channel(self, guild_id):
        """Get master log channel for a guild"""
        try:
            result = self.fetch_one("SELECT channel_id FROM master_log_config WHERE guild_id = ?", (guild_id,))
            return result['channel_id'] if result else None
        except Exception as e:
            print(f"Error getting master log channel: {e}")
            return None

    def add_master_log(self, guild_id, event_type, user_id=None, target_id=None, channel_id=None, ticket_id=None, extra=''):
        """Add a master log entry"""
        try:
            self.execute_query(
                "INSERT INTO master_logs (guild_id, event_type, user_id, target_id, channel_id, ticket_id, extra) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (guild_id, event_type, user_id, target_id, channel_id, ticket_id, extra)
            )
            return True
        except Exception as e:
            print(f"Error adding master log: {e}")
            return False

    def get_master_logs(self, guild_id, limit=50):
        """Get recent master log entries"""
        try:
            result = self.execute_query(
                "SELECT * FROM master_logs WHERE guild_id = ? ORDER BY created_at DESC LIMIT ?",
                (guild_id, limit)
            )
            return [dict(r) for r in result] if result else []
        except Exception as e:
            print(f"Error getting master logs: {e}")
            return []

    # ═══════════════════════════════════════════════════════════════
    #  RECOVERY TOKEN PERSISTENT STORAGE
    # ═══════════════════════════════════════════════════════════════

    def store_recovery_token(self, token, guild_id, user_id, roles, generated_by):
        """Store a recovery token in the database"""
        try:
            self.execute_query(
                """INSERT INTO recovery_tokens (token, guild_id, user_id, roles, generated_by)
                   VALUES (?, ?, ?, ?, ?)""",
                (token, guild_id, user_id, json.dumps(roles), generated_by)
            )
            return True
        except Exception as e:
            print(f"Error storing recovery token: {e}")
            return False

    def get_recovery_token(self, token):
        """Get a recovery token record"""
        try:
            return self.fetch_one("SELECT * FROM recovery_tokens WHERE token = ?", (token,))
        except Exception as e:
            print(f"Error getting recovery token: {e}")
            return None

    def mark_recovery_token_used(self, token, used_by):
        """Mark a recovery token as used"""
        try:
            self.execute_query(
                "UPDATE recovery_tokens SET used = 1, used_at = CURRENT_TIMESTAMP, used_by = ? WHERE token = ?",
                (used_by, token)
            )
            return True
        except Exception as e:
            print(f"Error marking recovery token as used: {e}")
            return False

    def expire_user_recovery_tokens(self, guild_id, user_id):
        """Expire all active (unused) recovery tokens for a user — call before issuing a new one"""
        try:
            self.execute_query(
                "UPDATE recovery_tokens SET used = 1, used_at = CURRENT_TIMESTAMP WHERE guild_id = ? AND user_id = ? AND used = 0",
                (guild_id, user_id)
            )
            return True
        except Exception as e:
            print(f"Error expiring recovery tokens: {e}")
            return False
