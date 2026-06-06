import discord
from discord.ext import commands
import asyncio
from datetime import datetime
# Define colors locally to avoid circular imports
EMBED_COLORS = {
    'success': 0x00ff00,
    'error': 0xff0000,
    'warning': 0xffaa00,
    'info': 0x0099ff
}
from antinuke_system import AntiNukeSystem

class RoleAndUtilityCog(commands.Cog):
    def __init__(self, bot, db):
        self.bot = bot
        self.db = db
        self.antinuke = AntiNukeSystem(bot, db)
        self.mod_log_channel = 1412680331403858011
    
    async def log_action(self, guild, action, moderator, target, reason=None):
        """Log actions to mod channel"""
        log_channel = guild.get_channel(self.mod_log_channel)
        
        if log_channel:
            embed = discord.Embed(
                title=f"🛡️ {action.title()}",
                color=EMBED_COLORS['info'],
                timestamp=datetime.utcnow()
            )
            
            embed.add_field(name="Moderator", value=f"{moderator.mention} ({moderator.id})", inline=True)
            embed.add_field(name="Target", value=f"{target.mention} ({target.id})", inline=True)
            
            if reason:
                embed.add_field(name="Details", value=reason, inline=False)
            
            embed.set_thumbnail(url=target.display_avatar.url)
            await log_channel.send(embed=embed)
    
    def has_permissions():
        """Check if user has moderation permissions"""
        async def predicate(ctx):
            # God father always has permission
            if ctx.author.id == 1370365588383465704:
                return True
            if ctx.author.guild_permissions.administrator:
                return True
            
            staff_roles = ["Staff", "Moderator", "Admin"]
            user_roles = [role.name for role in ctx.author.roles]
            return any(role in staff_roles for role in user_roles)
        
        return commands.check(predicate)

# Role and Utility Commands
async def setup_role_utility_commands(bot, db):
    """Set up role management and utility commands"""
    
    @bot.command(name='giverole', aliases=['addrole'])
    @RoleAndUtilityCog.has_permissions()
    async def give_role(ctx, user: discord.Member, *, role_name):
        """Give a role to a user"""
        # Find role by name (case insensitive)
        role = discord.utils.get(ctx.guild.roles, name=role_name)
        if not role:
            # Try to find by ID if name doesn't work
            try:
                role = ctx.guild.get_role(int(role_name))
            except ValueError:
                pass
        
        if not role:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Role `{role_name}` not found!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot assign a role higher than or equal to your highest role!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if role in user.roles:
            embed = discord.Embed(
                title="❌ Error",
                description=f"**{user.display_name}** already has the role `{role.name}`!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            await user.add_roles(role, reason=f"Role added by {ctx.author}")
            
            embed = discord.Embed(
                title="✅ Role Added",
                description=f"Successfully gave **{user.mention}** the role `{role.name}`",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            embed.add_field(name="Role", value=role.mention, inline=True)
            
            await ctx.send(embed=embed)
            
            # Log action
            role_cog = RoleAndUtilityCog(bot, db)
            await role_cog.log_action(ctx.guild, "Role Added", ctx.author, user, f"Role: {role.name}")
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to give role: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='takerole', aliases=['removerole'])
    @RoleAndUtilityCog.has_permissions()
    async def take_role(ctx, user: discord.Member, *, role_name):
        """Remove a role from a user"""
        # Find role by name (case insensitive)
        role = discord.utils.get(ctx.guild.roles, name=role_name)
        if not role:
            # Try to find by ID if name doesn't work
            try:
                role = ctx.guild.get_role(int(role_name))
            except ValueError:
                pass
        
        if not role:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Role `{role_name}` not found!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
            embed = discord.Embed(
                title="❌ Error",
                description="You cannot remove a role higher than or equal to your highest role!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if role not in user.roles:
            embed = discord.Embed(
                title="❌ Error",
                description=f"**{user.display_name}** doesn't have the role `{role.name}`!",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            await user.remove_roles(role, reason=f"Role removed by {ctx.author}")
            
            embed = discord.Embed(
                title="✅ Role Removed",
                description=f"Successfully removed the role `{role.name}` from **{user.mention}**",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Moderator", value=ctx.author.mention, inline=True)
            embed.add_field(name="Role", value=role.mention, inline=True)
            
            await ctx.send(embed=embed)
            
            # Log action
            role_cog = RoleAndUtilityCog(bot, db)
            await role_cog.log_action(ctx.guild, "Role Removed", ctx.author, user, f"Role: {role.name}")
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to remove role: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    @bot.command(name='nuke')
    @RoleAndUtilityCog.has_permissions()
    async def nuke_channel(ctx):
        """Delete and recreate a channel (nuke)"""
        # Confirmation
        embed = discord.Embed(
            title="⚠️ Channel Nuke Confirmation",
            description="Are you sure you want to nuke this channel? This will delete all messages and recreate the channel.\n\nReact with ✅ to confirm or ❌ to cancel.",
            color=EMBED_COLORS['warning']
        )
        
        confirmation = await ctx.send(embed=embed)
        await confirmation.add_reaction('✅')
        await confirmation.add_reaction('❌')
        
        def check(reaction, user):
            return user == ctx.author and str(reaction.emoji) in ['✅', '❌'] and reaction.message.id == confirmation.id
        
        try:
            reaction, user = await bot.wait_for('reaction_add', timeout=30.0, check=check)
            
            if str(reaction.emoji) == '❌':
                embed = discord.Embed(
                    title="❌ Cancelled",
                    description="Channel nuke cancelled.",
                    color=EMBED_COLORS['error']
                )
                await confirmation.edit(embed=embed)
                return
            
            # Check antinuke before nuking
            antinuke = AntiNukeSystem(bot, db)
            if await antinuke.check_action_limit(ctx.guild.id, ctx.author.id, 'delete'):
                return
            
            # Store channel info
            channel = ctx.channel
            channel_name = channel.name
            channel_category = channel.category
            channel_position = channel.position
            channel_topic = getattr(channel, 'topic', None)
            channel_slowmode = getattr(channel, 'slowmode_delay', 0)
            
            # Store permissions
            overwrites = channel.overwrites
            
            # Delete and recreate
            await channel.delete(reason=f"Channel nuked by {ctx.author}")
            
            new_channel = await ctx.guild.create_text_channel(
                name=channel_name,
                category=channel_category,
                position=channel_position,
                topic=channel_topic,
                slowmode_delay=channel_slowmode,
                overwrites=overwrites,
                reason=f"Channel nuked by {ctx.author}"
            )
            
            embed = discord.Embed(
                title="💥 Channel Nuked",
                description=f"Channel has been successfully nuked by {ctx.author.mention}!",
                color=EMBED_COLORS['success']
            )
            embed.set_footer(text="All previous messages have been deleted.")
            
            await new_channel.send(embed=embed)
            
            # Log action
            role_cog = RoleAndUtilityCog(bot, db)
            await role_cog.log_action(ctx.guild, "Channel Nuke", ctx.author, new_channel, f"Channel: {channel_name}")
            
        except asyncio.TimeoutError:
            embed = discord.Embed(
                title="⏰ Timeout",
                description="Confirmation timed out. Channel nuke cancelled.",
                color=EMBED_COLORS['error']
            )
            await confirmation.edit(embed=embed)
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to nuke channel: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    # Purge command removed - duplicate exists in main.py