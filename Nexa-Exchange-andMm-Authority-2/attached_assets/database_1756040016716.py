import sqlite3
import asyncio
from datetime import datetime
import json
from config import DATABASE_PATH

class DatabaseManager:
    def __init__(self):
        self.db_path = DATABASE_PATH
        self.init_database()
    
    def init_database(self):
        """Initialize the database with required tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Tickets table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                status TEXT DEFAULT 'open',
                claimed_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                closed_at TIMESTAMP,
                form_data TEXT,
                panel_id TEXT
            )
        ''')
        
        # Panels table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS panels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                panel_name TEXT UNIQUE NOT NULL,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER,
                message_id INTEGER,
                categories TEXT,
                support_roles TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        ''')
        
        # User limits table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_limits (
                user_id INTEGER PRIMARY KEY,
                open_tickets INTEGER DEFAULT 0,
                total_tickets INTEGER DEFAULT 0
            )
        ''')
        
        # Transcripts table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS transcripts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT NOT NULL,
                file_path TEXT NOT NULL,
                generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def execute_query(self, query, params=None):
        """Execute a query and return results"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            
            if query.strip().upper().startswith('SELECT'):
                result = cursor.fetchall()
            else:
                conn.commit()
                result = cursor.rowcount
            
            return result
        finally:
            conn.close()
    
    def create_ticket(self, ticket_id, user_id, channel_id, category, form_data=None, panel_id=None):
        """Create a new ticket record"""
        query = '''
            INSERT INTO tickets (ticket_id, user_id, channel_id, category, form_data, panel_id)
            VALUES (?, ?, ?, ?, ?, ?)
        '''
        form_json = json.dumps(form_data) if form_data else None
        return self.execute_query(query, (ticket_id, user_id, channel_id, category, form_json, panel_id))
    
    def get_ticket(self, ticket_id=None, channel_id=None):
        """Get ticket by ID or channel ID"""
        if ticket_id:
            query = 'SELECT * FROM tickets WHERE ticket_id = ?'
            params = (ticket_id,)
        elif channel_id:
            query = 'SELECT * FROM tickets WHERE channel_id = ?'
            params = (channel_id,)
        else:
            return None
        
        result = self.execute_query(query, params)
        return dict(result[0]) if isinstance(result, list) and len(result) > 0 else None
    
    def claim_ticket(self, ticket_id, claimer_id):
        """Claim a ticket"""
        query = 'UPDATE tickets SET claimed_by = ? WHERE ticket_id = ?'
        return self.execute_query(query, (claimer_id, ticket_id))
    
    def unclaim_ticket(self, ticket_id):
        """Unclaim a ticket"""
        query = 'UPDATE tickets SET claimed_by = NULL WHERE ticket_id = ?'
        return self.execute_query(query, (ticket_id,))
    
    def close_ticket(self, ticket_id):
        """Close a ticket"""
        query = '''
            UPDATE tickets 
            SET status = 'closed', closed_at = CURRENT_TIMESTAMP 
            WHERE ticket_id = ?
        '''
        return self.execute_query(query, (ticket_id,))
    
    def get_user_tickets(self, user_id, status='open'):
        """Get user's tickets by status"""
        query = 'SELECT * FROM tickets WHERE user_id = ? AND status = ?'
        result = self.execute_query(query, (user_id, status))
        return [dict(row) for row in result] if isinstance(result, list) else []
    
    def update_user_limits(self, user_id, increment_open=0, increment_total=0):
        """Update user ticket limits"""
        # First, ensure user exists in limits table
        query = '''
            INSERT OR IGNORE INTO user_limits (user_id, open_tickets, total_tickets)
            VALUES (?, 0, 0)
        '''
        self.execute_query(query, (user_id,))
        
        # Then update the limits
        query = '''
            UPDATE user_limits 
            SET open_tickets = open_tickets + ?, total_tickets = total_tickets + ?
            WHERE user_id = ?
        '''
        return self.execute_query(query, (increment_open, increment_total, user_id))
    
    def get_user_limits(self, user_id):
        """Get user's current ticket limits"""
        query = 'SELECT * FROM user_limits WHERE user_id = ?'
        result = self.execute_query(query, (user_id,))
        if isinstance(result, list) and len(result) > 0:
            return dict(result[0])
        else:
            # Create entry if doesn't exist
            self.update_user_limits(user_id, 0, 0)
            return {'user_id': user_id, 'open_tickets': 0, 'total_tickets': 0}
    
    def create_panel(self, panel_name, guild_id, categories=None, support_roles=None):
        """Create a new ticket panel"""
        query = '''
            INSERT INTO panels (panel_name, guild_id, categories, support_roles)
            VALUES (?, ?, ?, ?)
        '''
        categories_json = json.dumps(categories) if categories else None
        roles_json = json.dumps(support_roles) if support_roles else None
        return self.execute_query(query, (panel_name, guild_id, categories_json, roles_json))
    
    def get_panel(self, panel_name, guild_id=None):
        """Get panel by name"""
        if guild_id:
            query = 'SELECT * FROM panels WHERE panel_name = ? AND guild_id = ?'
            params = (panel_name, guild_id)
        else:
            query = 'SELECT * FROM panels WHERE panel_name = ?'
            params = (panel_name,)
        
        result = self.execute_query(query, params)
        return dict(result[0]) if isinstance(result, list) and len(result) > 0 else None
    
    def update_panel_message(self, panel_name, guild_id, channel_id, message_id):
        """Update panel's deployed message info"""
        query = '''
            UPDATE panels 
            SET channel_id = ?, message_id = ?
            WHERE panel_name = ? AND guild_id = ?
        '''
        return self.execute_query(query, (channel_id, message_id, panel_name, guild_id))
    
    def add_panel_category(self, panel_name, guild_id, category):
        """Add category to panel"""
        panel = self.get_panel(panel_name, guild_id)
        if not panel:
            return False
        
        categories = json.loads(panel['categories']) if panel['categories'] else []
        if category not in categories:
            categories.append(category)
            
        query = 'UPDATE panels SET categories = ? WHERE panel_name = ? AND guild_id = ?'
        categories_json = json.dumps(categories)
        return self.execute_query(query, (categories_json, panel_name, guild_id))
    
    def add_panel_support_role(self, panel_name, guild_id, role_id):
        """Add support role to panel"""
        panel = self.get_panel(panel_name, guild_id)
        if not panel:
            return False
        
        roles = json.loads(panel['support_roles']) if panel['support_roles'] else []
        if role_id not in roles:
            roles.append(role_id)
            
        query = 'UPDATE panels SET support_roles = ? WHERE panel_name = ? AND guild_id = ?'
        roles_json = json.dumps(roles)
        return self.execute_query(query, (roles_json, panel_name, guild_id))
    
    def save_transcript(self, ticket_id, file_path):
        """Save transcript record"""
        query = '''
            INSERT INTO transcripts (ticket_id, file_path)
            VALUES (?, ?)
        '''
        return self.execute_query(query, (ticket_id, file_path))
