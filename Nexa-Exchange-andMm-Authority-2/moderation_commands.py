import discord
from discord.ext import commands
import asyncio
from datetime import datetime, timedelta, timezone
# Define colors locally to avoid circular imports
EMBED_COLORS = {
    'success': 0x00ff00,
    'error': 0xff0000,
    'warning': 0xffaa00,
    'info': 0x0099ff
}
from antinuke_system import AntiNukeSystem, extend_database_with_warnings

class ModerationCog(commands.Cog):
    def __init__(self, bot, db):
        self.bot = bot
        self.db = db
        self.antinuke = AntiNukeSystem(bot, db)
        
        # Extend database with warning and antinuke methods
        extend_database_with_warnings(db.__class__)
        
        # Log channels
        self.mod_log_channel = 1412680331403858011
        self.warn_log_channel = 1412682151870074880
    
    async def log_action(self, guild, action, moderator, target, reason=None, channel_type='mod'):
        """Log moderation actions"""
        channel_id = self.warn_log_channel if channel_type == 'warn' else self.mod_log_channel
        log_channel = guild.get_channel(channel_id)
        
        if log_channel:
            embed = discord.Embed(
                title=f"🛡️ {action.title()}",
                color=EMBED_COLORS['warning'],
                timestamp=datetime.utcnow()
            )
            
            embed.add_field(name="Moderator", value=f"{moderator.mention} ({moderator.id})", inline=True)
            embed.add_field(name="Target", value=f"{target.mention} ({target.id})", inline=True)
            
            if reason:
                embed.add_field(name="Reason", value=reason, inline=False)
            
            embed.set_thumbnail(url=target.display_avatar.url)
            await log_channel.send(embed=embed)
    
    def has_permissions():
        """Check if user has moderation permissions"""
        async def predicate(ctx):
            # God father always has permission
            if ctx.author.id == 1370365588383465704:
                return True
            # Check if user has administrator permission or specific roles
            if ctx.author.guild_permissions.administrator:
                return True
            
            # Add role-based permission checking here if needed
            staff_roles = ["Staff", "Moderator", "Admin"]  # Add your staff role names
            user_roles = [role.name for role in ctx.author.roles]
            
            return any(role in staff_roles for role in user_roles)
        
        return commands.check(predicate)

# Moderation Commands
async def setup_moderation_commands(bot, db):
    """Set up all moderation commands"""
    
    @bot.command(name='ban')
    @ModerationCog.has_permissions()
    async def ban_user(ctx, user: discord.Member, *, reason="No reason provided"):
        """Ban a user from the server"""
        if user == ctx.author:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot ban yourself!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if user.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot ban someone with a higher or equal role!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            # Check antinuke before banning
            antinuke = AntiNukeSystem(bot, db)
            if await antinuke.check_action_limit(ctx.guild.id, ctx.author.id, 'ban'):
                return
            
            await user.ban(reason=f"Banned by {ctx.author}: {reason}")
            
            embed = discord.Embed(
                title="🔨 User Banned",
                description=f"**{user.mention}** has been banned from the server.",
                color=EMBED_COLORS['error']
            )
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            
            await ctx.send(embed=embed)
            
            # Log action
            mod_cog = ModerationCog(bot, db)
            await mod_cog.log_action(ctx.guild, "Ban", ctx.author, user, reason)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to ban user: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='kick')
    @ModerationCog.has_permissions()
    async def kick_user(ctx, user: discord.Member, *, reason="No reason provided"):
        """Kick a user from the server"""
        if user == ctx.author:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot kick yourself!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if user.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot kick someone with a higher or equal role!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            # Check antinuke before kicking
            antinuke = AntiNukeSystem(bot, db)
            if await antinuke.check_action_limit(ctx.guild.id, ctx.author.id, 'kick'):
                return
            
            await user.kick(reason=f"Kicked by {ctx.author}: {reason}")
            
            embed = discord.Embed(
                title="👢 User Kicked",
                description=f"**{user.mention}** has been kicked from the server.",
                color=EMBED_COLORS['warning']
            )
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            
            await ctx.send(embed=embed)
            
            # Log action
            mod_cog = ModerationCog(bot, db)
            await mod_cog.log_action(ctx.guild, "Kick", ctx.author, user, reason)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to kick user: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='unban')
    @ModerationCog.has_permissions()
    async def unban_user(ctx, user_id: int, *, reason="No reason provided"):
        """Unban a user from the server"""
        try:
            user = await bot.fetch_user(user_id)
            await ctx.guild.unban(user, reason=f"Unbanned by {ctx.author}: {reason}")
            
            embed = discord.Embed(
                title="✅ User Unbanned",
                description=f"**{user.mention}** has been unbanned from the server.",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            
            await ctx.send(embed=embed)
            
            # Log action
            mod_cog = ModerationCog(bot, db)
            await mod_cog.log_action(ctx.guild, "Unban", ctx.author, user, reason)
            
        except discord.NotFound:
            embed = discord.Embed(
                title="❌ Error",
                description="User not found or not banned.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to unban user: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='mute')
    @ModerationCog.has_permissions()
    async def mute_user(ctx, user: discord.Member, duration: str = "1h", *, reason="No reason provided"):
        """Mute a user (timeout)"""
        if user == ctx.author:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot mute yourself!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if user.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot mute someone with a higher or equal role!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Parse duration
        try:
            # Check if bot has timeout permissions
            if not ctx.guild.me.guild_permissions.moderate_members:
                embed = discord.Embed(
                    title="❌ Missing Permissions",
                    description="I don't have the 'Timeout Members' permission. Please contact an administrator.",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
                return
            
            # Check if user can be muted (bot role hierarchy)
            if user.top_role >= ctx.guild.me.top_role:
                embed = discord.Embed(
                    title="❌ Role Hierarchy Error",
                    description="I cannot mute this user because their highest role is higher than or equal to mine.",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
                return
            
            duration_seconds = 0
            if 'm' in duration:
                duration_seconds = int(duration.replace('m', '')) * 60
            elif 'h' in duration:
                duration_seconds = int(duration.replace('h', '')) * 3600
            elif 'd' in duration:
                duration_seconds = int(duration.replace('d', '')) * 86400
            else:
                duration_seconds = int(duration) * 60  # Default to minutes
            
            # Max timeout is 28 days
            if duration_seconds > 28 * 24 * 3600:
                duration_seconds = 28 * 24 * 3600
                duration = "28d (max)"
            
            until = datetime.now(timezone.utc) + timedelta(seconds=duration_seconds)
            
            await user.timeout(until, reason=f"Muted by {ctx.author}: {reason}")
            
            embed = discord.Embed(
                title="🔇 User Muted",
                description=f"**{user.mention}** has been muted for {duration}.",
                color=EMBED_COLORS['warning']
            )
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            embed.add_field(name="Duration", value=duration, inline=True)
            
            await ctx.send(embed=embed)
            
            # Log action
            mod_cog = ModerationCog(bot, db)
            await mod_cog.log_action(ctx.guild, "Mute", ctx.author, user, f"{reason} (Duration: {duration})")
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to mute user: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='unmute')
    @ModerationCog.has_permissions()
    async def unmute_user(ctx, user: discord.Member, *, reason="No reason provided"):
        """Unmute a user"""
        try:
            await user.timeout(None, reason=f"Unmuted by {ctx.author}: {reason}")
            
            embed = discord.Embed(
                title="🔊 User Unmuted",
                description=f"**{user.mention}** has been unmuted.",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            
            await ctx.send(embed=embed)
            
            # Log action
            mod_cog = ModerationCog(bot, db)
            await mod_cog.log_action(ctx.guild, "Unmute", ctx.author, user, reason)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to unmute user: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='nick', aliases=['nickname'])
    @ModerationCog.has_permissions()
    async def set_nickname(ctx, user: discord.Member, *, nickname=None):
        """Set a user's nickname"""
        if user.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot change the nickname of someone with a higher or equal role!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            old_nick = user.display_name
            await user.edit(nick=nickname)
            
            embed = discord.Embed(
                title="📝 Nickname Changed",
                description=f"Changed **{user.mention}**'s nickname.",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Old Nickname", value=old_nick or "None", inline=True)
            embed.add_field(name="New Nickname", value=nickname or "None", inline=True)
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            
            await ctx.send(embed=embed)
            
            # Log action
            mod_cog = ModerationCog(bot, db)
            await mod_cog.log_action(ctx.guild, "Nickname Change", ctx.author, user, 
                                   f"From: {old_nick or 'None'} → To: {nickname or 'None'}")
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to change nickname: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)