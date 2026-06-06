import discord
from discord.ext import commands
from datetime import datetime, timezone
# Define colors locally to avoid circular imports
EMBED_COLORS = {
    'success': 0x00ff00,
    'error': 0xff0000,
    'warning': 0xffaa00,
    'info': 0x0099ff
}
from antinuke_system import AntiNukeSystem

class AntiNukeEvents(commands.Cog):
    def __init__(self, bot, db):
        self.bot = bot
        self.db = db
        self.antinuke = AntiNukeSystem(bot, db)
    
    @commands.Cog.listener()
    async def on_member_ban(self, guild, user):
        """Monitor ban events"""
        # Get audit log entry
        async for entry in guild.audit_logs(action=discord.AuditLogAction.ban, limit=1):
            if entry.target == user:
                await self.antinuke.check_action_limit(guild.id, entry.user.id, 'ban')
                break
    
    @commands.Cog.listener()
    async def on_member_remove(self, member):
        """Monitor kick events"""
        guild = member.guild
        
        # Check if it's a kick (not a leave)
        async for entry in guild.audit_logs(action=discord.AuditLogAction.kick, limit=1):
            if entry.target == member:
                await self.antinuke.check_action_limit(guild.id, entry.user.id, 'kick')
                break
    
    @commands.Cog.listener()
    async def on_message_delete(self, message):
        """Monitor message deletion"""
        if message.author.bot:
            return
            
        guild = message.guild
        if not guild:
            return
        
        # Check audit logs for bulk delete
        async for entry in guild.audit_logs(action=discord.AuditLogAction.message_bulk_delete, limit=1):
            # Check if this happened recently (within last 5 seconds)
            if (datetime.now(timezone.utc) - entry.created_at).total_seconds() < 5:
                await self.antinuke.check_action_limit(guild.id, entry.user.id, 'delete')
                break
    
    @commands.Cog.listener()
    async def on_guild_role_create(self, role):
        """Monitor role creation"""
        guild = role.guild
        
        async for entry in guild.audit_logs(action=discord.AuditLogAction.role_create, limit=1):
            if entry.target == role:
                await self.antinuke.check_action_limit(guild.id, entry.user.id, 'role_create')
                break
    
    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        """Monitor channel creation"""
        guild = channel.guild
        
        async for entry in guild.audit_logs(action=discord.AuditLogAction.channel_create, limit=1):
            if entry.target == channel:
                await self.antinuke.check_action_limit(guild.id, entry.user.id, 'channel_create')
                break

# Antinuke Configuration Commands
async def setup_antinuke_commands(bot, db):
    """Set up antinuke configuration commands"""
    
    @bot.command(name='antinuke')
    async def antinuke_config(ctx, action=None, *, value=None):
        # Owner only — not just any admin
        STRICT_OWNERS = [1370365588383465700, 1370365588383465704, 1343231116806590525]
        if ctx.author.id not in STRICT_OWNERS:
            await ctx.send("❌ Only the bot owner can configure anti-nuke settings.")
            return
        """Configure antinuke settings"""
        if action is None:
            # Show current settings
            settings = db.get_antinuke_settings(ctx.guild.id)
            
            embed = discord.Embed(
                title="🛡️ AntiNuke Configuration",
                color=EMBED_COLORS['info']
            )
            
            embed.add_field(name="Status", value="✅ Enabled" if settings['enabled'] else "❌ Disabled", inline=True)
            embed.add_field(name="Max Bans/Min", value=settings['max_bans_per_minute'], inline=True)
            embed.add_field(name="Max Kicks/Min", value=settings['max_kicks_per_minute'], inline=True)
            embed.add_field(name="Max Deletes/Min", value=settings['max_deletes_per_minute'], inline=True)
            embed.add_field(name="Max Roles/Min", value=settings['max_role_creates_per_minute'], inline=True)
            embed.add_field(name="Max Channels/Min", value=settings['max_channel_creates_per_minute'], inline=True)
            embed.add_field(name="Punishment", value=settings['punishment_type'].title(), inline=True)
            
            whitelist_text = "\n".join([f"<@{uid}>" for uid in settings['whitelist_users'][:10]]) or "None"
            if len(settings['whitelist_users']) > 10:
                whitelist_text += f"\n... and {len(settings['whitelist_users']) - 10} more"
            
            embed.add_field(name="Whitelisted Users", value=whitelist_text, inline=False)
            
            await ctx.send(embed=embed)
            return
        
        action = action.lower()
        
        if action == 'enable':
            db.set_antinuke_settings(ctx.guild.id, enabled=True)
            embed = discord.Embed(
                title="✅ AntiNuke Enabled",
                description="AntiNuke protection has been enabled!",
                color=EMBED_COLORS['success']
            )
            await ctx.send(embed=embed)
            
        elif action == 'disable':
            db.set_antinuke_settings(ctx.guild.id, enabled=False)
            embed = discord.Embed(
                title="❌ AntiNuke Disabled", 
                description="AntiNuke protection has been disabled!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            
        elif action == 'whitelist':
            if not value:
                embed = discord.Embed(
                    title="❌ Error",
                    description="Please provide a user to whitelist! Usage: `.antinuke whitelist @user`",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
                return
            
            try:
                user = await commands.MemberConverter().convert(ctx, value)
                settings = db.get_antinuke_settings(ctx.guild.id)
                whitelist = settings['whitelist_users']
                
                if user.id in whitelist:
                    embed = discord.Embed(
                        title="❌ Error",
                        description=f"{user.mention} is already whitelisted!",
                        color=EMBED_COLORS['error']
                    )
                    await ctx.send(embed=embed)
                    return
                
                whitelist.append(user.id)
                db.set_antinuke_settings(ctx.guild.id, whitelist_users=whitelist)
                
                embed = discord.Embed(
                    title="✅ User Whitelisted",
                    description=f"**{user.mention}** has been added to the AntiNuke whitelist!",
                    color=EMBED_COLORS['success']
                )
                await ctx.send(embed=embed)
                
            except commands.BadArgument:
                embed = discord.Embed(
                    title="❌ Error",
                    description="Invalid user! Please mention a valid user.",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
        
        elif action == 'unwhitelist':
            if not value:
                embed = discord.Embed(
                    title="❌ Error", 
                    description="Please provide a user to unwhitelist! Usage: `.antinuke unwhitelist @user`",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
                return
            
            try:
                user = await commands.MemberConverter().convert(ctx, value)
                settings = db.get_antinuke_settings(ctx.guild.id)
                whitelist = settings['whitelist_users']
                
                if user.id not in whitelist:
                    embed = discord.Embed(
                        title="❌ Error",
                        description=f"{user.mention} is not whitelisted!",
                        color=EMBED_COLORS['error']
                    )
                    await ctx.send(embed=embed)
                    return
                
                whitelist.remove(user.id)
                db.set_antinuke_settings(ctx.guild.id, whitelist_users=whitelist)
                
                embed = discord.Embed(
                    title="✅ User Unwhitelisted",
                    description=f"**{user.mention}** has been removed from the AntiNuke whitelist!",
                    color=EMBED_COLORS['success']
                )
                await ctx.send(embed=embed)
                
            except commands.BadArgument:
                embed = discord.Embed(
                    title="❌ Error",
                    description="Invalid user! Please mention a valid user.",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
        
        elif action in ['punishment', 'punish']:
            if not value or value.lower() not in ['ban', 'kick']:
                embed = discord.Embed(
                    title="❌ Error",
                    description="Please specify punishment type: `ban` or `kick`",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
                return
            
            db.set_antinuke_settings(ctx.guild.id, punishment_type=value.lower())
            embed = discord.Embed(
                title="✅ Punishment Updated",
                description=f"AntiNuke punishment has been set to **{value.lower()}**!",
                color=EMBED_COLORS['success']
            )
            await ctx.send(embed=embed)
        
        else:
            embed = discord.Embed(
                title="❌ Invalid Action",
                description="Valid actions: `enable`, `disable`, `whitelist`, `unwhitelist`, `punishment`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)