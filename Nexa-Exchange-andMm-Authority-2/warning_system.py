import discord
from discord.ext import commands
from datetime import datetime
# Define colors locally to avoid circular imports
EMBED_COLORS = {
    'success': 0x00ff00,
    'error': 0xff0000,
    'warning': 0xffaa00,
    'info': 0x0099ff
}

class WarningSystem:
    def __init__(self, bot, db):
        self.bot = bot
        self.db = db
        self.warn_log_channel = 1406670855660109874
    
    async def log_warning(self, guild, moderator, target, reason, warning_count, warning_id=None):
        """Log warning to the warning log channel"""
        log_channel = guild.get_channel(self.warn_log_channel)
        
        if log_channel:
            embed = discord.Embed(
                title="⚠️ User Warned",
                color=EMBED_COLORS['warning'],
                timestamp=datetime.utcnow()
            )
            
            embed.add_field(name="Moderator", value=f"{moderator.mention} ({moderator.id})", inline=True)
            embed.add_field(name="Target", value=f"{target.mention} ({target.id})", inline=True)
            if warning_id:
                embed.add_field(name="Warning ID", value=f"#{warning_id}", inline=True)
            embed.add_field(name="Warning Count", value=str(warning_count), inline=True)
            embed.add_field(name="Reason", value=reason, inline=False)
            
            embed.set_thumbnail(url=target.display_avatar.url)
            embed.set_footer(text="Warning System - Regards Team Nexus")
            await log_channel.send(embed=embed)
    
    @staticmethod
    def has_permissions():
        """Check if user has moderation permissions (Mod or above only)"""
        async def predicate(ctx):
            # Administrator permission
            if ctx.author.guild_permissions.administrator:
                return True
            
            # God Father access - full permissions
            if ctx.author.id == 1370365588383465700:
                return True
            
            # Check for specific moderator roles (mod and above)
            mod_roles = [
                1404453425692803255,  # Staff role
                1404453493531742239,  # Mod role
                1406569234896781342   # Admin role
            ]
            
            user_role_ids = [role.id for role in ctx.author.roles]
            if any(role_id in user_role_ids for role_id in mod_roles):
                return True
                
            # Check by role hierarchy (mod and above)
            for role in ctx.author.roles:
                if role.id >= 1404453493531742239:  # Mod role ID or higher
                    return True
                    
            return False
        
        return commands.check(predicate)

# Warning Commands
async def setup_warning_commands(bot, db):
    """Set up warning system commands"""
    print("🔧 Setting up warning commands...")
    
    @bot.command(name='warn')
    @WarningSystem.has_permissions()
    async def warn_user(ctx, user: discord.Member, *, reason="No reason provided"):
        """Warn a user with advanced tracking"""
        if user == ctx.author:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot warn yourself!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if user.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot warn someone with a higher or equal role!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            # Add warning to database and get the warning ID
            warning_id = db.add_warning(ctx.guild.id, user.id, ctx.author.id, reason)
            
            # Get updated warning count
            warning_count = db.get_warning_count(ctx.guild.id, user.id)
            
            # Create warning embed
            embed = discord.Embed(
                title="⚠️ User Warned",
                description=f"**{user.mention}** has been warned by {ctx.author.mention}",
                color=EMBED_COLORS['warning']
            )
            
            embed.add_field(name="User", value=f"{user.mention} ({user.id})", inline=True)
            embed.add_field(name="Moderator", value=f"{ctx.author.mention} ({ctx.author.id})", inline=True)
            embed.add_field(name="Warning ID", value=f"#{warning_id}", inline=True)
            embed.add_field(name="Warning Count", value=str(warning_count), inline=True)
            embed.add_field(name="Reason", value=reason, inline=False)
            embed.set_thumbnail(url=user.display_avatar.url)
            embed.timestamp = datetime.utcnow()
            embed.set_footer(text=f"Total warnings for this user: {warning_count}")
            
            await ctx.send(embed=embed)
            
            # Log to warning channel
            warning_system = WarningSystem(bot, db)
            await warning_system.log_warning(ctx.guild, ctx.author, user, reason, warning_count, warning_id)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to warn user: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='warnings', aliases=['warns'])
    @WarningSystem.has_permissions()
    async def view_warnings(ctx, user: discord.Member = None):
        """View warnings for a user"""
        target_user = user if user is not None else ctx.author
        
        warnings = db.get_user_warnings(ctx.guild.id, target_user.id)
        warning_count = db.get_warning_count(ctx.guild.id, target_user.id)
        
        if warning_count == 0:
            embed = discord.Embed(
                title="✅ No Warnings",
                description=f"**{target_user.display_name}** has no warnings!",
                color=EMBED_COLORS['success']
            )
            await ctx.send(embed=embed)
            return
        
        embed = discord.Embed(
            title=f"⚠️ Warnings for {target_user.display_name}",
            description=f"Total warnings: **{warning_count}**",
            color=EMBED_COLORS['warning']
        )
        
        embed.set_thumbnail(url=target_user.display_avatar.url)
        
        # Show recent warnings (up to 10)
        recent_warnings = warnings[:10] if warnings else []
        
        for i, warning in enumerate(recent_warnings, 1):
            moderator = ctx.guild.get_member(warning['moderator_id'])
            mod_name = moderator.display_name if moderator else "Unknown Moderator"
            
            # Parse datetime
            warn_time = datetime.fromisoformat(warning['created_at'].replace('Z', '+00:00'))
            time_str = warn_time.strftime("%Y-%m-%d %H:%M")
            
            embed.add_field(
                name=f"Warning #{warning['warning_id']}",
                value=f"**Moderator:** {mod_name}\n**Reason:** {warning['reason']}\n**Date:** {time_str}",
                inline=False
            )
        
        if len(warnings) > 10:
            embed.set_footer(text=f"Showing 10 most recent warnings out of {warning_count} total")
        
        await ctx.send(embed=embed)
    
    @bot.command(name='removewarn', aliases=['deletewarn'])
    @WarningSystem.has_permissions()
    async def remove_warning(ctx, warning_id: int):
        """Remove a specific warning by ID"""
        try:
            success = db.remove_warning(warning_id)
            
            if success:
                embed = discord.Embed(
                    title="✅ Warning Removed",
                    description=f"Successfully removed warning #{warning_id}",
                    color=EMBED_COLORS['success']
                )
                embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            else:
                embed = discord.Embed(
                    title="❌ Error",
                    description=f"Warning #{warning_id} not found or already removed.",
                    color=EMBED_COLORS['error']
                )
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to remove warning: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='clearwarns', aliases=['resetwarns'])
    @WarningSystem.has_permissions()
    async def clear_warnings(ctx, user: discord.Member):
        """Clear all warnings for a user"""
        warning_count = db.get_warning_count(ctx.guild.id, user.id)
        
        if warning_count == 0:
            embed = discord.Embed(
                title="❌ Error",
                description=f"**{user.display_name}** has no warnings to clear!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Confirmation
        embed = discord.Embed(
            title="⚠️ Clear Warnings Confirmation",
            description=f"Are you sure you want to clear all **{warning_count}** warnings for **{user.display_name}**?\n\nReact with ✅ to confirm or ❌ to cancel.",
            color=EMBED_COLORS['warning']
        )
        
        confirmation = await ctx.send(embed=embed)
        await confirmation.add_reaction('✅')
        await confirmation.add_reaction('❌')
        
        def check(reaction, reaction_user):
            return reaction_user == ctx.author and str(reaction.emoji) in ['✅', '❌'] and reaction.message.id == confirmation.id
        
        try:
            reaction, reaction_user = await bot.wait_for('reaction_add', timeout=30.0, check=check)
            
            if str(reaction.emoji) == '❌':
                embed = discord.Embed(
                    title="❌ Cancelled",
                    description="Warning clear cancelled.",
                    color=EMBED_COLORS['error']
                )
                await confirmation.edit(embed=embed)
                return
            
            # Clear warnings
            db.clear_warnings(ctx.guild.id, user.id)
            
            embed = discord.Embed(
                title="✅ Warnings Cleared",
                description=f"Successfully cleared all **{warning_count}** warnings for **{user.mention}**",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            embed.add_field(name="Cleared Count", value=str(warning_count), inline=True)
            
            await confirmation.edit(embed=embed)
            
            # Log action
            warning_system = WarningSystem(bot, db)
            await warning_system.log_warning(ctx.guild, ctx.author, user, f"CLEARED ALL WARNINGS ({warning_count} total)", 0, None)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to clear warnings: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await confirmation.edit(embed=embed)

