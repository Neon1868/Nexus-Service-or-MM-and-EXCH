import discord
from discord.ext import commands
import asyncio
import json
from datetime import datetime, timedelta

class AntiNukeSystem:
    def __init__(self, bot, db):
        self.bot = bot
        self.db = db
        self.action_tracking = {}
        
    async def check_action_limit(self, guild_id, user_id, action_type):
        """Check if user has exceeded action limits"""
        settings = self.db.get_antinuke_settings(guild_id)
        if not settings or not settings['enabled']:
            return False
            
        # Check if user is whitelisted
        if user_id in settings['whitelist_users']:
            return False
            
        # Get action limit based on type
        limit_map = {
            'ban': settings['max_bans_per_minute'],
            'kick': settings['max_kicks_per_minute'],
            'delete': settings['max_deletes_per_minute'],
            'role_create': settings['max_role_creates_per_minute'],
            'channel_create': settings['max_channel_creates_per_minute']
        }
        
        limit = limit_map.get(action_type, 5)
        
        # Log the action (only for non-whitelisted users)
        self.db.log_antinuke_action(guild_id, user_id, action_type)
        
        # Check recent actions
        recent_count = self.db.get_recent_actions(guild_id, user_id, action_type, 1)
        
        if recent_count >= limit:
            await self.punish_user(guild_id, user_id, action_type, recent_count)
            return True
            
        return False
    
    async def punish_user(self, guild_id, user_id, action_type, count):
        """Punish user for exceeding limits"""
        guild = self.bot.get_guild(guild_id)
        if not guild:
            return
            
        user = guild.get_member(user_id)
        if not user:
            return
            
        settings = self.db.get_antinuke_settings(guild_id)
        punishment = settings.get('punishment_type', 'ban')
        
        try:
            if punishment == 'ban':
                await user.ban(reason=f"AntiNuke: Exceeded {action_type} limit ({count} actions)")
            elif punishment == 'kick':
                await user.kick(reason=f"AntiNuke: Exceeded {action_type} limit ({count} actions)")
                
            # Mark user as punished
            self.db.mark_user_punished(guild_id, user_id)
            
            # Log to channel
            await self.log_punishment(guild, user, action_type, count, punishment)
            
        except Exception as e:
            print(f"Failed to punish user {user_id}: {e}")
    
    async def log_punishment(self, guild, user, action_type, count, punishment):
        """Log punishment to the antinuke log channel"""
        log_channel_id = 1412680331403858011
        log_channel = guild.get_channel(log_channel_id)
        
        if log_channel:
            embed = discord.Embed(
                title="🛡️ AntiNuke Action",
                description=f"**User:** {user.mention} ({user.id})\n**Action:** {action_type}\n**Count:** {count}\n**Punishment:** {punishment.title()}",
                color=0xff0000,  # Red color
                timestamp=datetime.utcnow()
            )
            embed.set_thumbnail(url=user.display_avatar.url)
            await log_channel.send(embed=embed)

# Warning System Methods for Database
def extend_database_with_warnings(db_class):
    """Extend the database class with warning methods"""
    
    def add_warning(self, guild_id, user_id, moderator_id, reason):
        """Add a warning to a user"""
        return self.execute_query(
            "INSERT INTO user_warnings (guild_id, user_id, moderator_id, reason) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, reason)
        )
    
    def get_user_warnings(self, guild_id, user_id):
        """Get all warnings for a user"""
        return self.execute_query(
            "SELECT * FROM user_warnings WHERE guild_id = ? AND user_id = ? ORDER BY created_at DESC",
            (guild_id, user_id)
        )
    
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
    
    # Antinuke System Methods
    def get_antinuke_settings(self, guild_id):
        """Get antinuke settings for a guild"""
        result = self.execute_query(
            "SELECT * FROM antinuke_settings WHERE guild_id = ?",
            (guild_id,)
        )
        if isinstance(result, list) and len(result) > 0:
            settings = dict(result[0])
            settings['whitelist_users'] = json.loads(settings['whitelist_users'])
            return settings
        return {
            'enabled': True,
            'max_bans_per_minute': 3,
            'max_kicks_per_minute': 5,
            'max_deletes_per_minute': 10,
            'max_role_creates_per_minute': 3,
            'max_channel_creates_per_minute': 5,
            'whitelist_users': [],
            'punishment_type': 'ban'
        }
    
    def set_antinuke_settings(self, guild_id, **kwargs):
        """Set antinuke settings for a guild"""
        # Convert whitelist to JSON if provided
        if 'whitelist_users' in kwargs:
            kwargs['whitelist_users'] = json.dumps(kwargs['whitelist_users'])
        
        # Build dynamic query
        fields = list(kwargs.keys())
        values = list(kwargs.values())
        values.append(guild_id)
        
        set_clause = ", ".join([f"{field} = ?" for field in fields])
        
        # Try to update first
        updated = self.execute_query(
            f"UPDATE antinuke_settings SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE guild_id = ?",
            values
        )
        
        # If no rows were updated, insert new record
        if updated == 0:
            fields.append('guild_id')
            values[-1] = guild_id
            placeholders = ", ".join(["?" for _ in fields])
            field_names = ", ".join(fields)
            
            return self.execute_query(
                f"INSERT INTO antinuke_settings ({field_names}) VALUES ({placeholders})",
                values
            )
        return updated
    
    def log_antinuke_action(self, guild_id, user_id, action_type):
        """Log an antinuke action"""
        return self.execute_query(
            "INSERT INTO antinuke_logs (guild_id, user_id, action_type) VALUES (?, ?, ?)",
            (guild_id, user_id, action_type)
        )
    
    def get_recent_actions(self, guild_id, user_id, action_type, minutes=1):
        """Get recent actions by a user"""
        result = self.execute_query(
            f"""SELECT COUNT(*) as count FROM antinuke_logs 
               WHERE guild_id = ? AND user_id = ? AND action_type = ? 
               AND timestamp > datetime('now', '-{minutes} minutes')""",
            (guild_id, user_id, action_type)
        )
        if isinstance(result, list) and len(result) > 0:
            return result[0]['count']
        return 0
    
    def mark_user_punished(self, guild_id, user_id):
        """Mark user as punished in recent logs"""
        return self.execute_query(
            """UPDATE antinuke_logs SET punished = 1 
               WHERE guild_id = ? AND user_id = ? AND timestamp > datetime('now', '-1 hour')""",
            (guild_id, user_id)
        )
    
    # Add methods to class
    db_class.add_warning = add_warning
    db_class.get_user_warnings = get_user_warnings
    db_class.get_warning_count = get_warning_count
    db_class.remove_warning = remove_warning
    db_class.clear_warnings = clear_warnings
    db_class.get_antinuke_settings = get_antinuke_settings
    db_class.set_antinuke_settings = set_antinuke_settings
    db_class.log_antinuke_action = log_antinuke_action
    db_class.get_recent_actions = get_recent_actions
    db_class.mark_user_punished = mark_user_punished