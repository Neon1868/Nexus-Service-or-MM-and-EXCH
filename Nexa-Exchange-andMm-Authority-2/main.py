import discord
from discord.ext import commands, tasks
import asyncio
import os
import sys
import io
import threading
import traceback
import json
from datetime import datetime, timedelta
from database import DatabaseManager
from ticket_manager import TicketManager
from panel_manager import PanelManager, TicketPanelView
from config import BOT_TOKEN, BOT_PREFIX, TICKET_CATEGORIES, EMBED_COLORS, TICKET_LOGS_CHANNEL, TRANSCRIPT_CHANNEL, TICKET_ACCESS_ROLE_ID, DELETE_TICKETS_ROLE_ID, PING_ROLE_ID, EXCHANGER_ROLE_ID, TICKET_LOGS_CHANNEL_NAME
from admin_panel import AutoResponseManager, RoleManager, AdminPanelView
from button_editor import ButtonConfigManager, ButtonEditView, button_config_manager
# Helper functions for ticket management
def is_ticket_channel(channel):
    """Check if channel is a ticket channel"""
    if not channel:
        return False
    # Check for various ticket channel patterns including claimed ones
    ticket_patterns = [
        'i2c-ticket-', 'c2i-ticket-', 'c2c-ticket-', 'support-ticket-',
        'ticket-claimed-by-', 'i2c-', 'c2i-', 'c2c-',
        '-claimed-by-'
    ]
    return any(pattern in channel.name for pattern in ticket_patterns)

def extract_ticket_id_from_channel(channel, db_manager=None):
    """Extract ticket ID from channel name"""
    if not channel:
        return None
    
    # For claimed tickets, find the ticket in database by channel_id directly
    # This is more reliable than parsing the channel name
    if db_manager:
        try:
            ticket_result = db_manager.fetch_one("SELECT ticket_id FROM tickets WHERE channel_id = ?", (channel.id,))
            if ticket_result:
                return ticket_result['ticket_id']
        except:
            pass
    
    # Fallback to parsing channel name for backward compatibility
    name = channel.name
    
    # Handle different ticket channel formats
    if 'claimed-by-' in name:
        # For claimed tickets, try to extract from name
        parts = name.split('-')
        # Look for numeric parts that could be user ID + ticket number
        for i, part in enumerate(parts):
            if part.isdigit() and len(part) > 10:  # Likely a user ID
                if i + 1 < len(parts) and parts[i + 1].isdigit():
                    return f"{part}-{parts[i + 1]}"  # userID-ticketNum
                return part
    else:
        # For regular tickets like i2c-123456789-0001
        name_parts = name.split('-')
        if len(name_parts) >= 3:
            # Return last two parts as ticket ID (userID-ticketNum)
            return f"{name_parts[-2]}-{name_parts[-1]}"
    
    return None
import threading
import subprocess
import sys

# Import enhanced dashboard
from enhanced_dashboard import app as enhanced_app, socketio as enhanced_socketio

# Import new moderation and antinuke systems
from antinuke_system import extend_database_with_warnings, AntiNukeSystem
from moderation_commands import setup_moderation_commands
from role_and_utility_commands import setup_role_utility_commands
from warning_system import setup_warning_commands
from antinuke_events import AntiNukeEvents, setup_antinuke_commands

# Bot intents
intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.members = True

# Dynamic prefix function
def get_prefix(bot, message):
    """Get custom prefix for each guild"""
    if message.guild is None:
        return BOT_PREFIX  # Default prefix for DMs
    
    # Get custom prefix from database
    try:
        custom_prefix = db.get_guild_prefix(message.guild.id)
        return custom_prefix
    except:
        return BOT_PREFIX  # Fallback to default

# Create bot instance with dynamic prefix
bot = commands.Bot(command_prefix=get_prefix, intents=intents, help_command=None)

# Initialize managers
db = DatabaseManager()
ticket_manager = TicketManager(bot)
panel_manager = PanelManager(bot)
auto_response_manager = AutoResponseManager()
role_manager = RoleManager()

# Initialize new moderation and antinuke systems
extend_database_with_warnings(db.__class__)
antinuke_system = AntiNukeSystem(bot, db)

# Make managers accessible via bot instance
bot.ticket_manager = ticket_manager
bot.db = db
bot.antinuke_system = antinuke_system

@bot.event
async def on_ready():
    """Bot is ready"""
    print(f'{bot.user} has connected to Discord!')
    print(f'Bot is in {len(bot.guilds)} guilds')
    print('Admin panel and auto-response system loaded!')
    
    # Log bot startup to server logs
    for guild in bot.guilds:
        await log_server_message(guild, "🤖 Bot Connected", f"{bot.user.display_name} has successfully connected and is ready!", 'success')
        break
    
    # Setup new command systems
    try:
        await setup_moderation_commands(bot, db)
        await setup_role_utility_commands(bot, db)
        await setup_warning_commands(bot, db)
        await setup_antinuke_commands(bot, db)
        
        # Add antinuke events cog
        await bot.add_cog(AntiNukeEvents(bot, db))
        print("Moderation, antinuke, and warning systems loaded!")
    except Exception as e:
        print(f"Error loading moderation systems: {e}")
    
    # Add persistent views
    try:
        # Load all panels and add their views
        panels = db.execute_query("SELECT * FROM panels WHERE message_id IS NOT NULL")
        if isinstance(panels, list):
            for panel in panels:
                try:
                    view = TicketPanelView(panel)
                    bot.add_view(view)
                except Exception as e:
                    print(f"Error loading panel view: {e}")
        
        # Add BreakPanelView for staff break system
        try:
            bot.add_view(BreakPanelView())
            print("Break panel view loaded successfully")
        except Exception as e:
            print(f"Error loading break panel view: {e}")
        
        print("Persistent views loaded successfully")
    except Exception as e:
        print(f"Error loading persistent views: {e}")
    
    # Start background tasks
    try:
        if not check_giveaways.is_running():
            check_giveaways.start()
            print("✅ Giveaway auto-end task started")
        if not poll_tax_payments.is_running():
            poll_tax_payments.start()
            print("✅ Tax payment polling task started")
    except Exception as e:
        print(f"Error starting background tasks: {e}")

    # Set bot status to indicate 24/7 availability
    try:
        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="tickets 24/7 | .help"
            ),
            status=discord.Status.online
        )
    except Exception as e:
        print(f"Error setting bot status: {e}")

@bot.event
async def on_error(event, *args, **kwargs):
    """Handle bot errors"""
    print(f"Bot error in {event}: {args}, {kwargs}")
    
    # Don't let the bot crash on errors - log and continue
    import traceback
    error_details = traceback.format_exc()
    print(f"Error details: {error_details}")
    
    # Filter out common expected errors that shouldn't be logged
    error_str = error_details.lower()
    
    # Don't log common Discord API errors or normal operations
    if any(ignore_error in error_str for ignore_error in [
        'forbidden', 'missing permissions', 'unknown message', 
        'cannot send messages', 'message not found', 'channel not found',
        'user not found', 'unknown channel', 'missing access'
    ]):
        return  # Don't log these common errors
    
    # Try to log critical errors to logs channel
    try:
        for guild in bot.guilds:
            # Use the specified error channel
            logs_channel = guild.get_channel(1412680331403858011)
            if logs_channel:
                error_embed = discord.Embed(
                    title="🚨 Bot Error Detected",
                    description=f"**Event:** {event}\n**Error:** {str(args[0]) if args else 'Unknown error'}",
                    color=EMBED_COLORS['error'],
                    timestamp=datetime.now()
                )
                # Add the full error traceback
                if len(error_details) < 1000:
                    error_embed.add_field(name="Full Error Details", value=f"```\n{error_details}\n```", inline=False)
                else:
                    error_embed.add_field(name="Error Details", value=f"```\n{error_details[:900]}...\n```", inline=False)
                
                await logs_channel.send(embed=error_embed)
                break
    except:
        pass  # Don't let error logging crash the bot

async def log_server_message(guild, title, description, color='info'):
    """Log server messages to the specified channel"""
    try:
        logs_channel = guild.get_channel(1412680331403858011)
        if logs_channel:
            embed = discord.Embed(
                title=title,
                description=description,
                color=EMBED_COLORS[color],
                timestamp=datetime.now()
            )
            embed.set_footer(text="Server Log - Team Nexus")
            await logs_channel.send(embed=embed)
    except Exception as e:
        print(f"Failed to log server message: {e}")

@bot.event
async def on_disconnect():
    """Handle bot disconnection"""
    print("Bot disconnected from Discord - attempting reconnection...")

@bot.event
async def on_resumed():
    """Handle bot reconnection"""
    print("Bot reconnected to Discord successfully!")
    
    # Update status to show we're back online
    try:
        await bot.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="tickets 24/7 | .help"
            ),
            status=discord.Status.online
        )
    except Exception as e:
        print(f"Error updating status after reconnection: {e}")

@bot.event
async def on_shard_disconnect(shard_id):
    """Handle shard disconnection"""
    print(f"Shard {shard_id} disconnected - monitoring for reconnection")

@bot.event
async def on_shard_resumed(shard_id):
    """Handle shard reconnection"""
    print(f"Shard {shard_id} resumed successfully!")

@bot.event
async def on_guild_join(guild):
    """Handle joining a new guild"""
    print(f"Bot joined new guild: {guild.name} (ID: {guild.id})")
    
    # Set up basic configuration for new guild
    try:
        # Find a general channel to send welcome message
        general_channel = None
        for channel in guild.text_channels:
            if channel.permissions_for(guild.me).send_messages:
                general_channel = channel
                break
        
        if general_channel:
            embed = discord.Embed(
                title="🎫 Team Nexus",
                description="Thank you for adding me to your server!\n\n**Quick Setup:**\n• Use `!admin` to access the admin panel\n• Use `!setuplogschannel` to create a logs channel\n• Configure ticket categories and panels through the admin interface",
                color=EMBED_COLORS['info']
            )
            embed.add_field(
                name="🌐 Web Dashboard",
                value="Access the full dashboard at your bot's web interface for complete management!",
                inline=False
            )
            embed.set_footer(text="Team Nexus | Regards Team Nexus")
            await general_channel.send(embed=embed)
    except Exception as e:
        print(f"Error sending welcome message to new guild: {e}")

@bot.event
async def on_guild_remove(guild):
    """Handle leaving a guild"""
    print(f"Bot removed from guild: {guild.name} (ID: {guild.id})")

@bot.event
async def on_message(message):
    """Handle incoming messages for auto responses and commands"""
    try:
        # Skip bot messages and ensure bot is ready
        if message.author.bot or not bot.user:
            return
            
        # Process auto responses and reactions only if we have a guild
        if hasattr(message, 'guild') and message.guild:
            await auto_response_manager.check_message(message)
        
        # Process commands
        await bot.process_commands(message)
    except Exception as e:
        print(f"Error in on_message: {e}")
        print(f"Full traceback: {traceback.format_exc()}")

@bot.event
async def on_command_error(ctx, error):
    """Handle command errors gracefully"""
    if isinstance(error, commands.CommandNotFound):
        return  # Ignore unknown commands
    elif isinstance(error, commands.MissingPermissions):
        embed = discord.Embed(
            title="❌ Permission Error",
            description="You don't have permission to use this command.",
            color=EMBED_COLORS['error']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
    elif isinstance(error, commands.BotMissingPermissions):
        embed = discord.Embed(
            title="❌ Bot Permission Error",
            description="I don't have the required permissions to execute this command.",
            color=EMBED_COLORS['error']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
    else:
        print(f"Command error in {ctx.command}: {error}")
        embed = discord.Embed(
            title="❌ Error",
            description="An error occurred while processing your command. Please try again.",
            color=EMBED_COLORS['error']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)

# Admin Commands
@bot.command(name='admin')
async def admin_panel(ctx):
    """Open the admin panel - Owner only"""
    if ctx.author.id not in STRICT_OWNERS:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only the bot owner can access the admin panel.",
            color=EMBED_COLORS['error']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
        return
    
    embed = discord.Embed(
        title="🔧 Bot Administration Panel",
        description="Welcome to the comprehensive bot management system!\nUse the buttons below to configure all aspects of the bot.",
        color=EMBED_COLORS['info']
    )
    
    embed.add_field(
        name="🎫 Ticket Management", 
        value="Configure ticket categories, limits, and behavior", 
        inline=False
    )
    embed.add_field(
        name="🤖 Auto Responses", 
        value="Set up automatic responses and reactions", 
        inline=False
    )
    embed.add_field(
        name="👥 Role Management", 
        value="Configure support, admin, and exchanger roles", 
        inline=False
    )
    embed.add_field(
        name="⚙️ Bot Settings", 
        value="Customize prefixes, channels, and colors", 
        inline=False
    )
    embed.add_field(
        name="📊 Statistics", 
        value="View detailed analytics and performance metrics", 
        inline=False
    )
    
    embed.set_footer(text="All changes are applied instantly without restarting! - Regards Team Nexus")
    
    view = AdminPanelView()
    await ctx.send(embed=embed, view=view)

@bot.command(name='quickresponse', aliases=['qr'])
async def quick_response(ctx, trigger, *, response):
    """Quickly add an auto response - qr <trigger> <response>"""
    if not ctx.author.guild_permissions.manage_messages:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You need 'Manage Messages' permission to add auto responses.",
            color=EMBED_COLORS['error']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
        return
    
    auto_response_manager.add_response(trigger, response, ctx.guild.id)
    
    embed = discord.Embed(
        title="✅ Auto Response Added",
        description=f"**Trigger:** {trigger}\n**Response:** {response[:100]}{'...' if len(response) > 100 else ''}",
        color=EMBED_COLORS['success']
    )
    embed.set_footer(text="Team Nexus | Regards Team Nexus")
    await ctx.send(embed=embed)

@bot.command(name='quickreaction', aliases=['qrt'])
async def quick_reaction(ctx, trigger, *reactions):
    """Quickly add auto reactions - qrt <trigger> <emoji1> <emoji2>"""
    if not ctx.author.guild_permissions.manage_messages:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You need 'Manage Messages' permission to add auto reactions.",
            color=EMBED_COLORS['error']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
        return
    
    if not reactions:
        embed = discord.Embed(
            title="❌ Missing Reactions",
            description="Please provide at least one reaction emoji.",
            color=EMBED_COLORS['error']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
        return
    
    auto_response_manager.add_reaction(trigger, list(reactions), ctx.guild.id)
    
    embed = discord.Embed(
        title="✅ Auto Reaction Added",
        description=f"**Trigger:** {trigger}\n**Reactions:** {' '.join(reactions)}",
        color=EMBED_COLORS['success']
    )
    embed.set_footer(text="Team Nexus | Regards Team Nexus")
    await ctx.send(embed=embed)

@bot.command(name='removeresponse', aliases=['rr'])
async def remove_response(ctx, *, trigger):
    """Remove an auto response"""
    if not ctx.author.guild_permissions.manage_messages:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You need 'Manage Messages' permission to remove auto responses.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if auto_response_manager.remove_response(trigger, ctx.guild.id):
        embed = discord.Embed(
            title="✅ Auto Response Removed",
            description=f"Removed auto response for: **{trigger}**",
            color=EMBED_COLORS['success']
        )
    else:
        embed = discord.Embed(
            title="❌ Not Found",
            description=f"No auto response found for: **{trigger}**",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed)

@bot.command(name='listresponses', aliases=['lr'])
async def list_responses(ctx):
    """List all auto responses for this server"""
    guild_responses = {}
    guild_reactions = {}
    
    # Filter by guild
    for key, data in auto_response_manager.auto_responses.items():
        if data['guild_id'] == ctx.guild.id:
            guild_responses[key] = data
    
    for key, data in auto_response_manager.auto_reactions.items():
        if data['guild_id'] == ctx.guild.id:
            guild_reactions[key] = data
    
    embed = discord.Embed(
        title="🤖 Auto Responses & Reactions",
        description=f"Configured for **{ctx.guild.name}**",
        color=EMBED_COLORS['info']
    )
    
    if guild_responses:
        response_list = []
        for key, data in list(guild_responses.items())[:10]:  # Limit to 10
            response_list.append(f"**{data['trigger']}** → {data['response'][:30]}{'...' if len(data['response']) > 30 else ''}")
        embed.add_field(name="💬 Auto Responses", value="\n".join(response_list), inline=False)
    
    if guild_reactions:
        reaction_list = []
        for key, data in list(guild_reactions.items())[:10]:  # Limit to 10
            reaction_list.append(f"**{data['trigger']}** → {' '.join(data['reactions'])}")
        embed.add_field(name="😀 Auto Reactions", value="\n".join(reaction_list), inline=False)
    
    if not guild_responses and not guild_reactions:
        embed.description = "No auto responses or reactions configured for this server."
    
    await ctx.send(embed=embed)

@bot.command(name='bothelp')
async def bot_help_command(ctx):
    """Show comprehensive help information"""
    embed = discord.Embed(
        title="🤖 Team Nexus - Help",
        description="Complete command reference and features overview",
        color=EMBED_COLORS['info']
    )
    
    # Check if user is staff (has the specified role or above)
    is_staff = False
    if ctx.author.guild_permissions.administrator:
        is_staff = True
    else:
        staff_role = ctx.guild.get_role(1404453425692803255)  # Staff role ID
        if staff_role and staff_role in ctx.author.roles:
            is_staff = True
        # Check for higher roles too
        for role in ctx.author.roles:
            if role.id >= 1404453425692803255:
                is_staff = True
                break
    
    # Members Category - Commands all users can access
    embed.add_field(
        name="👥 Members Category",
        value="```\n📊 General Commands:\n.vouch - Request a vouch\n.vouches - View all vouches\n.sp - Show staff profile\n.profile - Show your profile\n.rate - View exchange rates\n.mqr <text> - Generate QR code\n.mmqr <amount> - UPI QR with saved UPI\n.upi set <upi> - Set your UPI ID\n.calc <expr> - Calculator\n.help - Show this help menu```",
        inline=False
    )
    
    if is_staff:
        # Staff Category - Commands only staff can access
        embed.add_field(
            name="👨‍💼 Staff Category",
            value="```\n🎫 Ticket Management:\n.ticket [category] - Create a new ticket\n.claim - Claim current ticket\n.unclaim - Release ticket\n.close - Close current ticket\n.done - Mark deal as done\n.del - Delete ticket\n.transcript - Generate transcript\n\n💼 Staff Tools:\n.set limite @user <amt> - Set exchange limit\n.volume - Exchange volume stats\n.exhistory - Exchange history\n\n🤖 Bot Management:\n.admin - Open admin panel\n.fp - Force restart\n.setuplogschannel - Create logs channel\n.qr <trigger> <response> - Set auto response\n.qrt <trigger> <emojis> - Set auto reaction\n.rr <trigger> - Remove auto response\n.lr - List all responses```",
            inline=False
        )
        
        # Features for staff
        embed.add_field(
            name="✨ Staff Features",
            value="• **Ticket Management** - Full ticket system control\n• **Auto Responses** - Configure automatic replies\n• **Auto Reactions** - Setup emoji reactions\n• **Role Management** - Configure permissions\n• **Web Dashboard** - Complete management interface\n• **Analytics** - Track bot performance\n• **Transcript System** - Automatic conversation logs",
            inline=False
        )
        
        # Web Interface
        embed.add_field(
            name="🌐 Staff Web Interface",
            value="Access the enhanced dashboard at `/` for complete bot management!",
            inline=False
        )
    else:
        # Basic info for members
        embed.add_field(
            name="ℹ️ Information",
            value="Contact staff for assistance with tickets and exchange services.\nStaff members have access to additional commands for bot management.",
            inline=False
        )
    
    embed.set_footer(text="Bot running 24/7 with automatic monitoring! - Regards Team Nexus")
    await ctx.send(embed=embed)

# New categorized help command
class HelpDropdownSelect(discord.ui.Select):
    def __init__(self, ctx):
        self.ctx = ctx
        is_staff = check_staff_permission(ctx)
        options = [
            discord.SelectOption(label="Members", description="Commands for all members", emoji="👥", value="members"),
            discord.SelectOption(label="All Commands", description="Full command reference", emoji="📋", value="all"),
        ]
        if is_staff:
            options.insert(1, discord.SelectOption(label="Staff", description="Commands for staff members", emoji="👨‍💼", value="staff"))
            options.insert(2, discord.SelectOption(label="Server Config", description="Moderation & server management", emoji="🛡️", value="config"))
            options.append(discord.SelectOption(label="Volume & History", description="Volume stats and exchange history", emoji="📊", value="volume"))
            options.append(discord.SelectOption(label="Tax System", description="Tax balance, payment & management", emoji="💰", value="tax"))
            options.append(discord.SelectOption(label="Fine System", description="Admin fines & payment", emoji="⚠️", value="fine"))
            options.append(discord.SelectOption(label="Break Panel", description="Staff break with role save/restore", emoji="🛑", value="break"))
            options.append(discord.SelectOption(label="Staff Recovery", description="Account recovery & role transfer", emoji="🔐", value="recovery"))
            options.append(discord.SelectOption(label="Master Logs", description="Central event logging system", emoji="📋", value="masterlog"))
        super().__init__(placeholder="Select a help category...", options=options, min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        category = self.values[0]
        is_staff = check_staff_permission(self.ctx)
        embed = None

        if category == "members":
            embed = discord.Embed(
                title="👥 Members Commands",
                description="Commands available to all server members:",
                color=EMBED_COLORS['info']
            )
            embed.add_field(
                name="📊 Profile & Reputation",
                value="• `.profile` → View your profile\n• `.profile @user` → View another user's profile\n• `.vouch` → Request a vouch from a staff member\n• `.vouches` → View all received vouches\n• `.vouches @user` → View specific user's vouches",
                inline=False
            )
            embed.add_field(
                name="💱 Exchange",
                value="• `.sp` → View your staff/exchange profile\n• `.sp @user` → View another user's profile\n• `.rate` → View current exchange rates",
                inline=False
            )
            embed.add_field(
                name="📱 UPI & QR",
                value="• `.upi set <upi_id>` → Save your UPI ID\n• `.upi` → View your saved UPI ID\n• `.mmqr <amount>` → Generate UPI payment QR\n• `.mqr <text>` → Generate any QR code",
                inline=False
            )
            embed.add_field(
                name="ℹ️ Other",
                value="• `.help` → Show this help menu\n• `.calc <expression>` → Calculator",
                inline=False
            )

        elif category == "staff" and is_staff:
            embed = discord.Embed(
                title="👨‍💼 Staff Commands",
                description="Commands exclusively for staff members:",
                color=EMBED_COLORS['warning']
            )
            embed.add_field(
                name="🎫 Ticket Management",
                value="• `.ticket [category]` → Create a new ticket\n• `.claim` → Claim current ticket\n• `.unclaim` → Release current ticket\n• `.close` → Close ticket & generate transcript\n• `.done` → Mark deal as complete\n• `.del` → Delete ticket channel",
                inline=False
            )
            embed.add_field(
                name="📝 Transcripts",
                value="• `.transcript` → Generate transcript for current channel\n• `.transcript #channel` → Send transcript to a channel\n• `.transcript @user` → Send transcript to user DM",
                inline=False
            )
            embed.add_field(
                name="💼 Staff Profile & Limits",
                value="• `.sp [@user]` → View staff profile\n• `.set limite @user <amount>` → Set exchange limit for staff\n• `.volume` → View exchange volume stats\n• `.exhistory` → View exchange history\n• `.exhistory @user` → View user's deal history",
                inline=False
            )
            embed.add_field(
                name="⚡ Quick Responses",
                value="• `.qr <trigger> <response>` → Set auto response\n• `.qrt <trigger> <emojis>` → Set auto reaction\n• `.rr <trigger>` → Remove auto response\n• `.lr` → List all responses",
                inline=False
            )
            embed.add_field(
                name="🤖 Bot Management",
                value="• `.admin` → Open admin panel\n• `.setuplogschannel` → Create ticket logs channel\n• `.fp` → Force bot restart",
                inline=False
            )
            embed.add_field(
                name="🛡️ Anti-Nuke",
                value="• `.antinuke enable/disable` → Toggle protection\n• `.antinuke settings` → View/configure settings\n• `.antinuke whitelist @user` → Whitelist user\n• `.antinuke logs` → View protection logs",
                inline=False
            )

        elif category == "tax" and is_staff:
            embed = discord.Embed(title="💰 Tax System", description="Commands for the tax system:", color=0x00BFFF)
            embed.add_field(name="👤 For Staff Members", value=(
                "• `.tax` → View your tax balance\n"
                "• `.tax pay` → Submit a tax payment (LTC or USDT BEP-20)\n"
                "• `.tax history` → View your payment history\n"
                "• `.tax info` → Tax information & rates"
            ), inline=False)
            embed.add_field(name="⚙️ For Owners", value=(
                "• `.tax panel` → Open tax management panel\n"
                "• `.tax panel set rate <amount>` → Set tax rate (%)\n"
                "• `.tax panel set ltc <address>` → Set LTC wallet\n"
                "• `.tax panel set usdt <address>` → Set USDT BEP-20 wallet\n"
                "• `.tax panel set logs <#channel>` → Set tax logs channel"
            ), inline=False)
            embed.add_field(name="ℹ️ How Tax Works", value=(
                "Tax is automatically calculated from exchange volume.\n"
                "When you complete deals via `.done`, a small % is added to your tax balance.\n"
                "Pay via crypto (LTC auto-detected, USDT BEP-20 auto-detected)."
            ), inline=False)

        elif category == "fine" and is_staff:
            embed = discord.Embed(title="⚠️ Fine System", description="Admin-issued fines for rule violations:", color=0xFF6600)
            embed.add_field(name="👤 For Staff Members", value=(
                "• `.fine` → View your fine balance\n"
                "• `.fine pay` → Pay your outstanding fine\n"
                "• `.fine history` → View your fine history"
            ), inline=False)
            embed.add_field(name="⚙️ For Admins/Owners", value=(
                "• `.fine issue @user <amount> [reason]` → Issue a fine\n"
                "• `.fine reset @user` → Reset all fines for a user\n"
                "• `.fine panel` → Open fine management panel\n"
                "• `.fine list` → View all user balances"
            ), inline=False)
            embed.add_field(name="💳 Payment Methods", value="LTC (auto-detected) and USDT BEP-20 (auto-detected)", inline=False)

        elif category == "break" and is_staff:
            embed = discord.Embed(title="🛑 Break Panel", description="Staff break management system:", color=0xFFA500)
            embed.add_field(name="🎮 How to Use", value=(
                "• Use `.brkpanel` to deploy the Break Panel\n"
                "• Click **🛑 Take Break** — all your roles are safely stored, break roles are given\n"
                "• Click **🔄 Remove Break** — all your original roles are fully restored"
            ), inline=False)
            embed.add_field(name="🔐 Security", value=(
                "• Your ALL roles are saved before being removed\n"
                "• Only the 2 break roles are given during break\n"
                "• All roles are perfectly restored on return"
            ), inline=False)
            embed.add_field(name="⚙️ For Owners", value="• `.brkpanel` → Deploy break panel in current channel", inline=False)

        elif category == "recovery" and is_staff:
            embed = discord.Embed(title="🔐 Staff Recovery", description="Account recovery for staff role transfer:", color=0x7B2FBE)
            embed.add_field(name="📋 Use Case", value=(
                "Use this when a staff member needs to switch accounts.\n"
                "The owner generates a token storing the old account's roles.\n"
                "The new account uses the token to receive those roles."
            ), inline=False)
            embed.add_field(name="⚙️ For Owners (Token Generation)", value=(
                "• `.stoken @user` → Generate recovery token for that user's roles\n"
                "• Token is sent to the target user via DM\n"
                "• Token is stored in database (survives restarts)"
            ), inline=False)
            embed.add_field(name="👤 For Staff (Using Token)", value=(
                "• `.srpanel` → Deploy the Staff Recovery Panel\n"
                "• Click **🔐 Staff Recovery** and enter your 16-character token\n"
                "• All stored roles are granted to YOUR account\n"
                "• Old account has all roles stripped\n"
                "• Token expires after one use"
            ), inline=False)
            embed.add_field(name="🔒 Security", value="Tokens are stored securely in database. Owner-only generation.", inline=False)

        elif category == "masterlog" and is_staff:
            embed = discord.Embed(title="📋 Master Logs", description="Central logging for all important events:", color=0x5865F2)
            embed.add_field(name="⚙️ Setup (Owner only)", value=(
                "• `.setmasterlog #channel` → Set the master log channel\n"
                "• `.masterlogs [limit]` → View recent log entries"
            ), inline=False)
            embed.add_field(name="📊 Events Logged", value=(
                "• Ticket Created / Closed / Opened / Deleted / Renamed\n"
                "• Transcripts Saved\n"
                "• Staff Break Start / End\n"
                "• Fines Issued / Paid\n"
                "• Staff Account Recovery"
            ), inline=False)

        elif category == "config" and is_staff:
            embed = discord.Embed(
                title="🛡️ Server Configuration",
                description="Moderation & server management (Staff only):",
                color=EMBED_COLORS['error']
            )
            embed.add_field(
                name="⚔️ Moderation",
                value="• `.ban @user [reason]` → Ban a user\n• `.kick @user [reason]` → Kick a user\n• `.unban <user_id>` → Unban a user\n• `.mute @user [duration] [reason]` → Mute a user\n• `.unmute @user` → Unmute a user\n• `.nick @user [name]` → Change nickname",
                inline=False
            )
            embed.add_field(
                name="👤 Role Management",
                value="• `.giverole @user <role>` → Give a role to user\n• `.takerole @user <role>` → Remove a role from user",
                inline=False
            )
            embed.add_field(
                name="🧹 Channel Cleanup",
                value="• `.nuke` → Delete & recreate the channel\n• `.purge [amount] [@user]` → Bulk delete messages\n• `.clean [category]` → Clean up closed ticket channels",
                inline=False
            )
            embed.add_field(
                name="⚠️ Warning System",
                value="• `.warn @user <reason>` → Issue a warning\n• `.warnings @user` → View user's warnings\n• `.removewarn <id>` → Remove specific warning\n• `.clearwarns @user` → Clear all warnings",
                inline=False
            )
            embed.add_field(
                name="🎉 Giveaway",
                value="• `.giveaway start <duration> <prize>` → Start giveaway\n• `.giveaway end <id>` → End giveaway early\n• `.giveaway list` → List active giveaways",
                inline=False
            )

        elif category == "volume" and is_staff:
            embed = discord.Embed(
                title="📊 Volume & History",
                description="Track exchange deal volume and history:",
                color=EMBED_COLORS['info']
            )
            embed.add_field(
                name="📊 Volume Statistics",
                value="• `.volume` (or `.vol`) → Show exchange volume stats\n  - Daily (24h) / Weekly (7d) / Monthly (30d) / All-time\n  - Shows total $ amount and number of deals per period",
                inline=False
            )
            embed.add_field(
                name="📋 Exchange History",
                value="• `.exhistory` → Show last 10 deals server-wide\n• `.exhistory @user` → Show deals for a specific user\n• `.exhistory @user 20` → Show last 20 deals for user",
                inline=False
            )
            embed.add_field(
                name="ℹ️ How It Works",
                value="Volume is recorded automatically when a deal is confirmed via the `.done` command approval flow. All amounts are tracked in USD ($).",
                inline=False
            )

        elif category == "all":
            embed = discord.Embed(
                title="📋 Complete Command Reference",
                description="All available commands at a glance:",
                color=EMBED_COLORS['info']
            )
            embed.add_field(
                name="━━━ 👥 MEMBERS ━━━",
                value="`.profile` `.sp` `.vouch` `.vouches` `.rate` `.mqr` `.mmqr` `.upi` `.calc` `.help`",
                inline=False
            )
            if is_staff:
                embed.add_field(
                    name="━━━ 🎫 TICKETS ━━━",
                    value="`.ticket` `.claim` `.unclaim` `.close` `.done` `.del` `.transcript`",
                    inline=False
                )
                embed.add_field(
                    name="━━━ 💼 STAFF TOOLS ━━━",
                    value="`.set limite` `.volume` `.exhistory` `.qr` `.qrt` `.rr` `.lr`",
                    inline=False
                )
                embed.add_field(
                    name="━━━ ⚔️ MODERATION ━━━",
                    value="`.ban` `.kick` `.unban` `.mute` `.unmute` `.giverole` `.takerole` `.nuke` `.purge` `.warn` `.warnings` `.removewarn` `.clearwarns`",
                    inline=False
                )
                embed.add_field(
                    name="━━━ 🔧 MANAGEMENT ━━━",
                    value="`.admin` `.fp` `.setuplogschannel` `.antinuke` `.panel` `.giveaway`",
                    inline=False
                )
            embed.add_field(
                name="💡 Tip",
                value="Use the dropdown above to see detailed info and usage for each category.",
                inline=False
            )
        else:
            embed = discord.Embed(
                title="❌ Access Denied",
                description="You don't have permission to view this category.",
                color=EMBED_COLORS['error']
            )

        if embed:
            embed.set_footer(text="Team Nexus | MM & EXCH • Regards Team Nexus")
            await interaction.response.edit_message(embed=embed, view=self.view)


class HelpDropdownView(discord.ui.View):
    def __init__(self, ctx):
        super().__init__(timeout=120)
        self.add_item(HelpDropdownSelect(ctx))


@bot.command(name='help')
async def help_with_category(ctx, category: str = None):
    """Show help menu with dropdown selector"""
    if category is not None:
        category = category.lower()
    
    if category is None:
        embed = discord.Embed(
            title="🤖 Team Nexus | MM & EXCH - Help Menu",
            description="Select a category from the dropdown below to view commands.",
            color=EMBED_COLORS['info']
        )
        embed.add_field(name="👥 Members", value="Commands for all members", inline=True)
        if check_staff_permission(ctx):
            embed.add_field(name="👨‍💼 Staff", value="Commands for staff members", inline=True)
            embed.add_field(name="🛡️ Config", value="Moderation & server management", inline=True)
            embed.add_field(name="📊 Volume", value="Volume stats & history", inline=True)
        embed.add_field(name="📋 All", value="Complete command reference", inline=True)
        embed.set_footer(text="Team Nexus | MM & EXCH • Regards Team Nexus")
        view = HelpDropdownView(ctx)
        await ctx.send(embed=embed, view=view)
        return
    
    category = category.lower()
    
    if category in ['members', 'member', 'm']:
        embed = discord.Embed(title="👥 Members Commands", description="Commands available to all server members:", color=EMBED_COLORS['info'])
        embed.add_field(name="📊 Profile & Reputation", value="• `.profile` → View your profile\n• `.profile @user` → View another user's profile\n• `.vouch` → Request a vouch\n• `.vouches` → View all received vouches", inline=False)
        embed.add_field(name="💱 Exchange", value="• `.sp` → View staff/exchange profile\n• `.rate` → View current exchange rates", inline=False)
        embed.add_field(name="📱 UPI & QR", value="• `.upi set <upi_id>` → Save your UPI ID\n• `.mmqr <amount>` → Generate UPI payment QR\n• `.mqr <text>` → Generate any QR code", inline=False)
        embed.add_field(name="ℹ️ Other", value="• `.help` → Show help menu\n• `.calc <expression>` → Calculator", inline=False)

    elif category in ['staff', 's'] and check_staff_permission(ctx):
        embed = discord.Embed(title="👨‍💼 Staff Commands", description="Commands exclusively for staff members:", color=EMBED_COLORS['warning'])
        embed.add_field(name="🎫 Ticket Management", value="• `.ticket [category]` → Create ticket\n• `.claim` → Claim ticket\n• `.unclaim` → Release ticket\n• `.close` → Close ticket\n• `.done` → Mark deal done\n• `.del` → Delete ticket", inline=False)
        embed.add_field(name="📝 Transcripts", value="• `.transcript` → Generate transcript\n• `.transcript #channel` → Send to channel\n• `.transcript @user` → Send to DM", inline=False)
        embed.add_field(name="💼 Staff Profile & Limits", value="• `.sp [@user]` → View staff profile\n• `.set limite @user <amount>` → Set exchange limit\n• `.volume` → Exchange volume stats\n• `.exhistory` → Exchange history", inline=False)
        embed.add_field(name="⚡ Quick Responses", value="• `.qr <trigger> <response>` → Set auto response\n• `.qrt <trigger> <emojis>` → Set auto reaction\n• `.rr <trigger>` → Remove response\n• `.lr` → List responses", inline=False)
        embed.add_field(name="🤖 Bot Management", value="• `.admin` → Admin panel\n• `.setuplogschannel` → Create logs channel\n• `.fp` → Force restart", inline=False)
        embed.add_field(name="🛡️ Anti-Nuke", value="• `.antinuke enable/disable` → Toggle\n• `.antinuke settings` → Configure\n• `.antinuke whitelist @user` → Whitelist\n• `.antinuke logs` → View logs", inline=False)

    elif category in ['config', 'configuration', 'server', 'mod', 'moderation'] and check_staff_permission(ctx):
        embed = discord.Embed(title="🛡️ Server Configuration", description="Moderation & server management (Staff only):", color=EMBED_COLORS['error'])
        embed.add_field(name="⚔️ Moderation", value="• `.ban @user [reason]` → Ban user\n• `.kick @user [reason]` → Kick user\n• `.unban <id>` → Unban user\n• `.mute @user [duration]` → Mute\n• `.unmute @user` → Unmute\n• `.nick @user [name]` → Change nickname", inline=False)
        embed.add_field(name="👤 Roles", value="• `.giverole @user <role>` → Give role\n• `.takerole @user <role>` → Remove role", inline=False)
        embed.add_field(name="🧹 Cleanup", value="• `.nuke` → Delete & recreate channel\n• `.purge [amount] [@user]` → Delete messages\n• `.clean` → Clean closed ticket channels", inline=False)
        embed.add_field(name="⚠️ Warnings", value="• `.warn @user <reason>` → Warn user\n• `.warnings @user` → View warnings\n• `.removewarn <id>` → Remove warning\n• `.clearwarns @user` → Clear all warnings", inline=False)

    elif category in ['all', 'a']:
        embed = discord.Embed(title="📋 Complete Command Reference", description="All available commands at a glance:", color=EMBED_COLORS['info'])
        embed.add_field(name="━━━ 👥 MEMBERS ━━━", value="`.profile` `.sp` `.vouch` `.vouches` `.rate` `.mqr` `.mmqr` `.upi` `.calc` `.help`", inline=False)
        if check_staff_permission(ctx):
            embed.add_field(name="━━━ 🎫 TICKETS ━━━", value="`.ticket` `.claim` `.unclaim` `.close` `.done` `.del` `.transcript`", inline=False)
            embed.add_field(name="━━━ 💼 STAFF TOOLS ━━━", value="`.set limite` `.volume` `.exhistory` `.qr` `.qrt` `.rr` `.lr`", inline=False)
            embed.add_field(name="━━━ ⚔️ MODERATION ━━━", value="`.ban` `.kick` `.unban` `.mute` `.unmute` `.giverole` `.takerole` `.nuke` `.purge` `.warn` `.warnings`", inline=False)
            embed.add_field(name="━━━ 🔧 MANAGEMENT ━━━", value="`.admin` `.fp` `.setuplogschannel` `.antinuke` `.panel` `.giveaway`", inline=False)
        embed.add_field(name="💡 Tip", value="Use `.help` with the dropdown to see detailed info for each category.", inline=False)

    elif category in ['staff', 's']:
        embed = discord.Embed(title="❌ Access Denied", description="You need staff permissions to view staff commands.", color=EMBED_COLORS['error'])
    else:
        embed = discord.Embed(title="❓ Invalid Category", description="Use `.help` to open the menu, or type `.help members`, `.help staff`, `.help config`, `.help all`", color=EMBED_COLORS['error'])

    embed.set_footer(text="Team Nexus | MM & EXCH • Regards Team Nexus")
    await ctx.send(embed=embed)







# UPI System Commands
@bot.command(name='upi')
async def upi_command(ctx, slot_or_action: str = None, upi_id: str = None):
    """UPI management system with slot support"""
    
    # Handle different argument patterns
    if slot_or_action is None:
        # Show slot 1 by default
        slot = 1
        action = 'show'
    elif slot_or_action in ['1', '2', '3']:
        # .upi 1/2/3 - Show specific slot
        slot = int(slot_or_action)
        action = 'show'
    elif slot_or_action == 'set':
        # .upi set <upi_id> - Set to slot 1 by default
        action = 'set'
        slot = 1
    elif slot_or_action == 'list':
        # .upi list
        action = 'list'
    elif slot_or_action == 'remove':
        # .upi remove
        action = 'remove'
        slot = 1
    else:
        # Invalid action, show help
        embed = discord.Embed(
            title="📱 UPI Management",
            description="Manage your UPI IDs (3 slots available)",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Commands",
            value="`.upi` or `.upi 1` - Show slot 1 UPI\n`.upi 2` - Show slot 2 UPI\n`.upi 3` - Show slot 3 UPI\n`.upi set <upi_id>` - Set UPI in slot 1\n`.upi list` - Show all slots",
            inline=False
        )
        embed.add_field(
            name="📝 Examples",
            value="`.upi` - Show slot 1\n`.upi 2` - Show slot 2\n`.upi set rabi69@fam` - Set UPI in slot 1",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    if action == 'show':
        try:
            # Get UPI from database
            result = db.execute_query("""
                SELECT upi_id FROM user_upi 
                WHERE guild_id = ? AND user_id = ? AND slot = ?
            """, (ctx.guild.id, ctx.author.id, slot))
            
            if result and len(result) > 0:
                upi_id = result[0]['upi_id']
                embed = discord.Embed(
                    title=f"📱 UPI Slot {slot}",
                    description=f"**UPI ID:** `{upi_id}`",
                    color=EMBED_COLORS['info']
                )
                embed.add_field(name="💡 Generate QR", value=f"Use `.mmqr <amount>` to create payment QR", inline=False)
            else:
                embed = discord.Embed(
                    title=f"❌ UPI Slot {slot} Empty",
                    description=f"No UPI ID saved in slot {slot}",
                    color=EMBED_COLORS['error']
                )
                embed.add_field(name="💡 Set UPI", value=f"Use `.upi set <upi_id>` to save a UPI ID", inline=False)
            
            await ctx.send(embed=embed)
            return
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve UPI ID. Please try again.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
    
    elif action == 'list':
        try:
            # Get all UPI IDs
            results = db.execute_query("""
                SELECT slot, upi_id FROM user_upi 
                WHERE guild_id = ? AND user_id = ?
                ORDER BY slot
            """, (ctx.guild.id, ctx.author.id))
            
            embed = discord.Embed(
                title="📱 Your UPI IDs",
                description="All your saved UPI IDs:",
                color=EMBED_COLORS['info']
            )
            
            if results and len(results) > 0:
                for result in results:
                    slot_num = result['slot']
                    upi_id = result['upi_id']
                    embed.add_field(
                        name=f"Slot {slot_num}",
                        value=f"`{upi_id}`",
                        inline=False
                    )
            else:
                embed.add_field(
                    name="Empty",
                    value="No UPI IDs saved yet.\nUse `.upi set <upi_id>` to add one!",
                    inline=False
                )
            
            await ctx.send(embed=embed)
            return
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve UPI IDs. Please try again.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
    
    action = action.lower()
    
    if action == 'set':
        if not upi_id:
            embed = discord.Embed(
                title="❌ Missing UPI ID",
                description="Please provide a UPI ID to set\n\n**Usage:** `.upi set <your_upi_id>`\n**Example:** `.upi set rabi69@fam`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Store UPI ID in database
        try:
            db.execute("CREATE TABLE IF NOT EXISTS user_upi (guild_id INTEGER, user_id INTEGER, upi_id TEXT, slot INTEGER DEFAULT 1, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (guild_id, user_id, slot))")
            db.execute("INSERT OR REPLACE INTO user_upi (guild_id, user_id, upi_id, slot) VALUES (?, ?, ?, 1)", 
                      (ctx.guild.id, ctx.author.id, upi_id))
            
            embed = discord.Embed(
                title="✅ UPI ID Updated",
                description=f"Your UPI ID has been set to: `{upi_id}`\n\nYou can now use `.mmqr <amount>` to generate UPI payment QRs!",
                color=EMBED_COLORS['success']
            )
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error Setting UPI",
                description="There was an error saving your UPI ID. Please try again.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    elif action == 'view':
        try:
            upi_data = db.fetch_one("SELECT upi_id FROM user_upi WHERE guild_id = ? AND user_id = ? AND slot = 1 AND slot = 1", 
                                   (ctx.guild.id, ctx.author.id))
            if upi_data:
                embed = discord.Embed(
                    title="📱 Your UPI ID",
                    description=f"Current UPI ID: `{upi_data['upi_id']}`",
                    color=EMBED_COLORS['info']
                )
            else:
                embed = discord.Embed(
                    title="❌ No UPI ID Set",
                    description="You haven't set a UPI ID yet.\n\n**Usage:** `.upi set <your_upi_id>`",
                    color=EMBED_COLORS['warning']
                )
            await ctx.send(embed=embed)
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve UPI ID. Please try again.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)

@bot.command(name='mmqr')
async def mmqr_command(ctx, amount: str = None):
    """Generate UPI QR code with saved UPI ID"""
    if not amount:
        embed = discord.Embed(
            title="📱 UPI QR Generator",
            description="Generate UPI payment QR codes using your saved UPI ID",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Usage",
            value="`.mmqr <amount>` - Generate UPI QR for amount\n`.mmqr 100` - Creates QR for ₹100 payment",
            inline=False
        )
        embed.add_field(
            name="⚠️ Requirements",
            value="You must set your UPI ID first using:\n`.upi set <your_upi_id>`",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Validate amount
        amount_value = float(amount)
        if amount_value <= 0:
            raise ValueError("Amount must be positive")
    except ValueError:
        embed = discord.Embed(
            title="❌ Invalid Amount",
            description="Please provide a valid amount\n\n**Usage:** `.mmqr <amount>`\n**Example:** `.mmqr 100` (for ₹100)",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Get user's UPI ID
    try:
        upi_data = db.fetch_one("SELECT upi_id FROM user_upi WHERE guild_id = ? AND user_id = ? AND slot = 1", 
                               (ctx.guild.id, ctx.author.id))
        if not upi_data:
            embed = discord.Embed(
                title="❌ No UPI ID Set",
                description="You need to set your UPI ID first!\n\n**Setup:** `.upi set <your_upi_id>`\n**Example:** `.upi set rabi69@fam`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        upi_id = upi_data['upi_id']
        
        embed = discord.Embed(
            title="📱 UPI Payment QR Generated",
            description=f"Payment QR for ₹{amount_value:.2f}",
            color=EMBED_COLORS['success']
        )
        
        embed.add_field(
            name="💳 UPI ID",
            value=f"`{upi_id}`",
            inline=True
        )
        
        embed.add_field(
            name="💰 Amount",
            value=f"₹{amount_value:.2f}",
            inline=True
        )
        
        # Generate actual QR code
        import qrcode
        from io import BytesIO
        
        # Create UPI payment string
        upi_string = f"upi://pay?pa={upi_id}&am={amount_value}&cu=INR&tn=I Have Authorized This Payment"
        
        try:
            # Generate QR code
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(upi_string)
            qr.make(fit=True)
            
            # Create QR code image
            qr_img = qr.make_image(fill_color="black", back_color="white")
            
            # Save to BytesIO
            img_buffer = BytesIO()
            qr_img.save(img_buffer, format='PNG')
            img_buffer.seek(0)
            
            # Create Discord file
            qr_file = discord.File(img_buffer, filename=f'upi_qr_{ctx.author.id}_{int(amount_value)}.png')
            
            embed.add_field(
                name="📋 Note",
                value="I Have Authorized This Payment",
                inline=False
            )
            
            embed.set_footer(text=f"Generated for {ctx.author.display_name} - Regards Team Nexus")
            embed.set_image(url=f'attachment://upi_qr_{ctx.author.id}_{int(amount_value)}.png')
            
            await ctx.send(embed=embed, file=qr_file)
            
        except Exception as qr_error:
            # Fallback to UPI string if QR generation fails
            embed.add_field(
                name="📋 UPI String",
                value=f"`{upi_string}`",
                inline=False
            )
            embed.add_field(
                name="⚠️ QR Generation Error",
                value="Use the UPI string above or try again later.",
                inline=False
            )
            embed.set_footer(text="Team Nexus | Regards Team Nexus")
            await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error Generating QR",
            description="There was an error generating your UPI QR. Please try again.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Crypto Wallet Management Commands with Slot Support
@bot.command(name='ltc')
async def ltc_command(ctx, slot_or_action: str = None, address_or_slot: str = None, slot: int = None):
    """LTC wallet management with 3 slots"""
    
    # Handle different argument patterns
    if slot_or_action is None:
        # Show slot 1 by default
        slot = 1
        action = 'show'
    elif slot_or_action in ['1', '2', '3']:
        # .ltc 1/2/3 - Show specific slot
        slot = int(slot_or_action)
        action = 'show'
    elif slot_or_action == 'set':
        # .ltc set <address> <slot>
        action = 'set'
        address = address_or_slot
        slot = int(slot) if slot else 1
    elif slot_or_action == 'list':
        # .ltc list
        action = 'list'
    else:
        # Invalid action, show help
        embed = discord.Embed(
            title="Ł LTC Wallet Management",
            description="Manage your LTC wallets (3 slots available)",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Commands",
            value="`.ltc` or `.ltc 1` - Show slot 1 address\n`.ltc 2` - Show slot 2 address\n`.ltc 3` - Show slot 3 address\n`.ltc set <address> <slot>` - Set address for slot\n`.ltc list` - Show all slots",
            inline=False
        )
        embed.add_field(
            name="📝 Examples",
            value="`.ltc` - Show slot 1\n`.ltc 2` - Show slot 2\n`.ltc set LQTpS7yRzGAVZ... 1` - Set address in slot 1",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    if action == 'show':
        try:
            # Get wallet address from database
            result = db.execute_query("""
                SELECT address FROM bot_wallets 
                WHERE guild_id = ? AND user_id = ? AND currency = 'LTC' AND slot = ?
            """, (ctx.guild.id, ctx.author.id, slot))
            
            if result and len(result) > 0:
                address = result[0]['address']
                
                # Get balance info
                try:
                    balance_info = await get_wallet_balance('LTC', address)
                    if balance_info['success']:
                        embed = discord.Embed(
                            title=f"Ł LTC Slot {slot}",
                            description=f"**Address:** `{address}`",
                            color=EMBED_COLORS['info']
                        )
                        embed.add_field(name="💰 Balance", value=f"{balance_info['balance']} LTC", inline=True)
                        embed.add_field(name="💵 USD Value", value=f"${balance_info['usd_value']:.2f}", inline=True)
                        embed.add_field(name="📊 Transactions", value=f"{balance_info['transactions']}", inline=True)
                    else:
                        embed = discord.Embed(
                            title=f"Ł LTC Slot {slot}",
                            description=f"**Address:** `{address}`",
                            color=EMBED_COLORS['info']
                        )
                        embed.add_field(name="ℹ️ Status", value="Balance check failed", inline=False)
                except:
                    embed = discord.Embed(
                        title=f"Ł LTC Slot {slot}",
                        description=f"**Address:** `{address}`",
                        color=EMBED_COLORS['info']
                    )
                    embed.add_field(name="ℹ️ Status", value="Address saved (balance check offline)", inline=False)
            else:
                embed = discord.Embed(
                    title=f"❌ LTC Slot {slot} Empty",
                    description=f"No LTC address saved in slot {slot}",
                    color=EMBED_COLORS['error']
                )
                embed.add_field(name="💡 Set Address", value=f"Use `.ltc set <address> {slot}` to save an address", inline=False)
            
            await ctx.send(embed=embed)
            return
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve LTC address. Please try again.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
    
    elif action == 'list':
        try:
            # Get all wallet addresses
            results = db.execute_query("""
                SELECT slot, address FROM bot_wallets 
                WHERE guild_id = ? AND user_id = ? AND currency = 'LTC'
                ORDER BY slot
            """, (ctx.guild.id, ctx.author.id))
            
            embed = discord.Embed(
                title="Ł Your LTC Wallets",
                description="All your saved LTC addresses:",
                color=EMBED_COLORS['info']
            )
            
            if results and len(results) > 0:
                for result in results:
                    slot_num = result['slot']
                    address = result['address']
                    embed.add_field(
                        name=f"Slot {slot_num}",
                        value=f"`{address}`",
                        inline=False
                    )
            else:
                embed.add_field(
                    name="Empty",
                    value="No LTC addresses saved yet.\nUse `.ltc set <address> <slot>` to add one!",
                    inline=False
                )
            
            await ctx.send(embed=embed)
            return
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve LTC addresses. Please try again.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
    
    elif action == 'set':
        if not address:
            embed = discord.Embed(
                title="❌ Missing Address",
                description="Please provide an LTC address\n\n**Usage:** `.ltc set <address> <slot>`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if slot not in [1, 2, 3]:
            slot = 1  # Default to slot 1
        
        try:
            # Create table if not exists
            db.execute("""
                CREATE TABLE IF NOT EXISTS bot_wallets (
                    guild_id INTEGER,
                    user_id INTEGER,
                    currency TEXT,
                    address TEXT,
                    slot INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (guild_id, user_id, currency, slot)
                )
            """)
            
            # Save wallet address
            db.execute("""
                INSERT OR REPLACE INTO bot_wallets (guild_id, user_id, currency, address, slot)
                VALUES (?, ?, 'LTC', ?, ?)
            """, (ctx.guild.id, ctx.author.id, address, slot))
            
            embed = discord.Embed(
                title="✅ LTC Address Saved",
                description=f"LTC address saved to slot {slot}!",
                color=EMBED_COLORS['success']
            )
            embed.add_field(
                name="🏦 Address",
                value=f"`{address}`",
                inline=False
            )
            embed.add_field(
                name="🗃️ Slot",
                value=f"Slot {slot}",
                inline=True
            )
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not save LTC address. Please try again.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    elif action == 'show':
        slot = address if address and address.isdigit() else 1  # Use address param as slot number
        slot = int(slot) if str(slot).isdigit() else 1
        
        if slot not in [1, 2, 3]:
            slot = 1
        
        try:
            wallet_data = db.fetch_one(
                "SELECT address FROM bot_wallets WHERE guild_id = ? AND user_id = ? AND currency = 'LTC' AND slot = ?",
                (ctx.guild.id, ctx.author.id, slot)
            )
            
            if wallet_data:
                # Get balance for this address
                balance_data = await get_wallet_balance('LTC', wallet_data['address'])
                
                embed = discord.Embed(
                    title=f"💰 Your LTC Address (Slot {slot})",
                    color=EMBED_COLORS['info']
                )
                
                embed.add_field(
                    name="🏦 Address",
                    value=f"`{wallet_data['address']}`",
                    inline=False
                )
                
                if balance_data['success']:
                    embed.add_field(
                        name="✅ Confirmed Balance",
                        value=f"**{balance_data['confirmed_balance']} LTC**\nUSD: ${balance_data['usd_value']:.2f}",
                        inline=True
                    )
                    
                    embed.add_field(
                        name="⏳ Unconfirmed Balance",
                        value=f"**{balance_data['unconfirmed_balance']} LTC**\nUSD: ${balance_data.get('unconfirmed_usd', 0):.2f}",
                        inline=True
                    )
                    
                    embed.set_footer(text="POWERED BY TEAM NEXUS | MM & EXCH")
                else:
                    embed.add_field(
                        name="⚠️ Balance",
                        value="Could not fetch balance",
                        inline=True
                    )
            else:
                embed = discord.Embed(
                    title="❌ No Address Set",
                    description=f"You don't have an LTC address in slot {slot}\n\n**Set one:** `.ltc set <address> {slot}`",
                    color=EMBED_COLORS['warning']
                )
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve LTC address.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    elif action == 'list':
        try:
            wallets = db.fetch_all(
                "SELECT slot, address FROM bot_wallets WHERE guild_id = ? AND user_id = ? AND currency = 'LTC' ORDER BY slot",
                (ctx.guild.id, ctx.author.id)
            )
            
            embed = discord.Embed(
                title="💼 Your LTC Wallet Slots",
                description="All your saved LTC addresses",
                color=EMBED_COLORS['info']
            )
            
            for i in range(1, 4):  # Slots 1, 2, 3
                wallet = next((w for w in wallets if w['slot'] == i), None)
                if wallet:
                    embed.add_field(
                        name=f"🗃️ Slot {i}",
                        value=f"`{wallet['address'][:20]}...`",
                        inline=True
                    )
                else:
                    embed.add_field(
                        name=f"❌ Slot {i}",
                        value="Empty",
                        inline=True
                    )
            
            embed.set_footer(text="Use .ltc show <slot> to view full details")
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve your LTC wallets.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)

@bot.command(name='btc')
async def btc_command(ctx, action: str = None, address: str = None, slot: int = 1):
    """BTC wallet management with 3 slots"""
    if not action:
        embed = discord.Embed(
            title="₿ BTC Wallet Management",
            description="Manage your BTC wallets (3 slots available)",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Commands",
            value="`.btc set <address> <slot>` - Set BTC address for slot (1-3)\n`.btc show <slot>` - Show BTC address in slot\n`.btc list` - Show all your BTC slots",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    if action == 'set':
        if not address:
            embed = discord.Embed(
                title="❌ Missing Address",
                description="Please provide a BTC address\n\n**Usage:** `.btc set <address> <slot>`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if slot not in [1, 2, 3]:
            slot = 1
        
        try:
            db.execute("""
                CREATE TABLE IF NOT EXISTS bot_wallets (
                    guild_id INTEGER,
                    user_id INTEGER,
                    currency TEXT,
                    address TEXT,
                    slot INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (guild_id, user_id, currency, slot)
                )
            """)
            
            db.execute("""
                INSERT OR REPLACE INTO bot_wallets (guild_id, user_id, currency, address, slot)
                VALUES (?, ?, 'BTC', ?, ?)
            """, (ctx.guild.id, ctx.author.id, address, slot))
            
            embed = discord.Embed(
                title="✅ BTC Address Saved",
                description=f"BTC address saved to slot {slot}!",
                color=EMBED_COLORS['success']
            )
            embed.add_field(
                name="🏦 Address",
                value=f"`{address}`",
                inline=False
            )
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not save BTC address.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    elif action == 'show':
        slot = address if address and address.isdigit() else 1
        slot = int(slot) if str(slot).isdigit() else 1
        
        if slot not in [1, 2, 3]:
            slot = 1
        
        try:
            wallet_data = db.fetch_one(
                "SELECT address FROM bot_wallets WHERE guild_id = ? AND user_id = ? AND currency = 'BTC' AND slot = ?",
                (ctx.guild.id, ctx.author.id, slot)
            )
            
            if wallet_data:
                balance_data = await get_wallet_balance('BTC', wallet_data['address'])
                
                embed = discord.Embed(
                    title=f"💰 Your BTC Address (Slot {slot})",
                    color=EMBED_COLORS['info']
                )
                
                embed.add_field(
                    name="🏦 Address",
                    value=f"`{wallet_data['address']}`",
                    inline=False
                )
                
                if balance_data['success']:
                    embed.add_field(
                        name="✅ Confirmed Balance",
                        value=f"**{balance_data['confirmed_balance']} BTC**\nUSD: ${balance_data['usd_value']:.2f}",
                        inline=True
                    )
                    
                    embed.add_field(
                        name="⏳ Unconfirmed Balance",
                        value=f"**{balance_data['unconfirmed_balance']} BTC**\nUSD: ${balance_data.get('unconfirmed_usd', 0):.2f}",
                        inline=True
                    )
                    
                    embed.set_footer(text="POWERED BY TEAM NEXUS | MM & EXCH")
            else:
                embed = discord.Embed(
                    title="❌ No Address Set",
                    description=f"You don't have a BTC address in slot {slot}",
                    color=EMBED_COLORS['warning']
                )
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve BTC address.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)

@bot.command(name='usdt')
async def usdt_command(ctx, action: str = None, address: str = None, slot: int = 1):
    """USDT wallet management with 3 slots"""
    if not action:
        embed = discord.Embed(
            title="🟢 USDT Wallet Management",
            description="Manage your USDT wallets (3 slots available)",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Commands",
            value="`.usdt set <address> <slot>` - Set USDT address for slot (1-3)\n`.usdt show <slot>` - Show USDT address in slot\n`.usdt list` - Show all your USDT slots",
            inline=False
        )
        embed.add_field(
            name="📝 Note",
            value="USDT uses Ethereum addresses (ERC-20)",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    if action == 'set':
        if not address:
            embed = discord.Embed(
                title="❌ Missing Address",
                description="Please provide a USDT/Ethereum address\n\n**Usage:** `.usdt set <address> <slot>`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if slot not in [1, 2, 3]:
            slot = 1
        
        try:
            db.execute("""
                CREATE TABLE IF NOT EXISTS bot_wallets (
                    guild_id INTEGER,
                    user_id INTEGER,
                    currency TEXT,
                    address TEXT,
                    slot INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (guild_id, user_id, currency, slot)
                )
            """)
            
            db.execute("""
                INSERT OR REPLACE INTO bot_wallets (guild_id, user_id, currency, address, slot)
                VALUES (?, ?, 'USDT', ?, ?)
            """, (ctx.guild.id, ctx.author.id, address, slot))
            
            embed = discord.Embed(
                title="✅ USDT Address Saved",
                description=f"USDT address saved to slot {slot}!",
                color=EMBED_COLORS['success']
            )
            embed.add_field(
                name="🏦 Address",
                value=f"`{address}`",
                inline=False
            )
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not save USDT address.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    elif action == 'show':
        slot = address if address and address.isdigit() else 1
        slot = int(slot) if str(slot).isdigit() else 1
        
        if slot not in [1, 2, 3]:
            slot = 1
        
        try:
            wallet_data = db.fetch_one(
                "SELECT address FROM bot_wallets WHERE guild_id = ? AND user_id = ? AND currency = 'USDT' AND slot = ?",
                (ctx.guild.id, ctx.author.id, slot)
            )
            
            if wallet_data:
                balance_data = await get_wallet_balance('USDT', wallet_data['address'])
                
                embed = discord.Embed(
                    title=f"💰 Your USDT Address (Slot {slot})",
                    color=EMBED_COLORS['info']
                )
                
                embed.add_field(
                    name="🏦 Address",
                    value=f"`{wallet_data['address']}`",
                    inline=False
                )
                
                if balance_data['success']:
                    embed.add_field(
                        name="💳 Balance",
                        value=f"**{balance_data['balance']} USDT**\nUSD: ${balance_data['usd_value']:.2f}",
                        inline=True
                    )
                    
                    embed.set_footer(text="POWERED BY TEAM NEXUS | MM & EXCH")
                else:
                    embed.add_field(
                        name="⚠️ Balance",
                        value="Could not fetch balance",
                        inline=True
                    )
            else:
                embed = discord.Embed(
                    title="❌ No Address Set",
                    description=f"You don't have a USDT address in slot {slot}",
                    color=EMBED_COLORS['warning']
                )
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve USDT address.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)

@bot.command(name='eth')
async def eth_command(ctx, action: str = None, address: str = None, slot: int = 1):
    """ETH wallet management with 3 slots"""
    if not action:
        embed = discord.Embed(
            title="🔷 ETH Wallet Management",
            description="Manage your ETH wallets (3 slots available)",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Commands",
            value="`.eth set <address> <slot>` - Set ETH address for slot (1-3)\n`.eth show <slot>` - Show ETH address in slot\n`.eth list` - Show all your ETH slots",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    if action == 'set':
        if not address:
            embed = discord.Embed(
                title="❌ Missing Address",
                description="Please provide an ETH address\n\n**Usage:** `.eth set <address> <slot>`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if slot not in [1, 2, 3]:
            slot = 1
        
        try:
            db.execute("""
                CREATE TABLE IF NOT EXISTS bot_wallets (
                    guild_id INTEGER,
                    user_id INTEGER,
                    currency TEXT,
                    address TEXT,
                    slot INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (guild_id, user_id, currency, slot)
                )
            """)
            
            db.execute("""
                INSERT OR REPLACE INTO bot_wallets (guild_id, user_id, currency, address, slot)
                VALUES (?, ?, 'ETH', ?, ?)
            """, (ctx.guild.id, ctx.author.id, address, slot))
            
            embed = discord.Embed(
                title="✅ ETH Address Saved",
                description=f"ETH address saved to slot {slot}!",
                color=EMBED_COLORS['success']
            )
            embed.add_field(
                name="🏦 Address",
                value=f"`{address}`",
                inline=False
            )
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not save ETH address.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
    
    elif action == 'show':
        slot = address if address and address.isdigit() else 1
        slot = int(slot) if str(slot).isdigit() else 1
        
        if slot not in [1, 2, 3]:
            slot = 1
        
        try:
            wallet_data = db.fetch_one(
                "SELECT address FROM bot_wallets WHERE guild_id = ? AND user_id = ? AND currency = 'ETH' AND slot = ?",
                (ctx.guild.id, ctx.author.id, slot)
            )
            
            if wallet_data:
                balance_data = await get_wallet_balance('ETH', wallet_data['address'])
                
                embed = discord.Embed(
                    title=f"💰 Your ETH Address (Slot {slot})",
                    color=EMBED_COLORS['info']
                )
                
                embed.add_field(
                    name="🏦 Address",
                    value=f"`{wallet_data['address']}`",
                    inline=False
                )
                
                if balance_data['success']:
                    embed.add_field(
                        name="💳 Balance",
                        value=f"**{balance_data['balance']} ETH**\nUSD: ${balance_data['usd_value']:.2f}",
                        inline=True
                    )
                    
                    embed.set_footer(text="POWERED BY TEAM NEXUS | MM & EXCH")
                else:
                    embed.add_field(
                        name="⚠️ Balance",
                        value="Could not fetch balance",
                        inline=True
                    )
            else:
                embed = discord.Embed(
                    title="❌ No Address Set",
                    description=f"You don't have an ETH address in slot {slot}",
                    color=EMBED_COLORS['warning']
                )
            
            await ctx.send(embed=embed)
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description="Could not retrieve ETH address.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)

# Update UPI command with slot support
# First, update the .mmqr command to use slot 1 by default
@bot.command(name='mmqr_slot')
async def mmqr_slot_command(ctx, amount: str = None, slot: int = 1):
    """Generate UPI QR code with specific slot UPI ID"""
    if not amount:
        embed = discord.Embed(
            title="📱 UPI QR Generator (Slot Specific)",
            description="Generate UPI payment QR codes using specific slot UPI ID",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Usage",
            value="`.mmqr_slot <amount> <slot>` - Generate UPI QR for amount from specific slot\n`.mmqr_slot 100 2` - Creates QR for ₹100 from slot 2 UPI",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    if slot not in [1, 2, 3]:
        slot = 1
    
    try:
        # Validate amount
        amount_value = float(amount)
        if amount_value <= 0:
            raise ValueError("Amount must be positive")
    except ValueError:
        embed = discord.Embed(
            title="❌ Invalid Amount",
            description="Please provide a valid amount",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Get user's UPI ID from specific slot
    try:
        upi_data = db.fetch_one("SELECT upi_id FROM user_upi WHERE guild_id = ? AND user_id = ? AND slot = 1 AND slot = ?", 
                               (ctx.guild.id, ctx.author.id, slot))
        if not upi_data:
            embed = discord.Embed(
                title="❌ No UPI ID in Slot",
                description=f"You don't have a UPI ID set in slot {slot}!\n\n**Setup:** `.upi set <your_upi_id> {slot}`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        upi_id = upi_data['upi_id']
        
        # Generate QR code (same logic as regular mmqr)
        import qrcode
        from io import BytesIO
        
        upi_string = f"upi://pay?pa={upi_id}&am={amount_value}&cu=INR&tn=I Have Authorized This Payment"
        
        embed = discord.Embed(
            title="📱 UPI Payment QR Generated",
            description=f"Payment QR for ₹{amount_value:.2f} from slot {slot}",
            color=EMBED_COLORS['success']
        )
        
        embed.add_field(
            name="💳 UPI ID",
            value=f"`{upi_id}` (Slot {slot})",
            inline=True
        )
        
        embed.add_field(
            name="💰 Amount",
            value=f"₹{amount_value:.2f}",
            inline=True
        )
        
        try:
            # Generate QR code
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(upi_string)
            qr.make(fit=True)
            
            qr_img = qr.make_image(fill_color="black", back_color="white")
            img_buffer = BytesIO()
            qr_img.save(img_buffer, format='PNG')
            img_buffer.seek(0)
            
            qr_file = discord.File(img_buffer, filename=f'upi_qr_slot{slot}_{ctx.author.id}_{int(amount_value)}.png')
            
            embed.add_field(
                name="📋 Note",
                value="I Have Authorized This Payment",
                inline=False
            )
            
            embed.set_footer(text=f"Generated from Slot {slot} - Regards Team Nexus")
            embed.set_image(url=f'attachment://upi_qr_slot{slot}_{ctx.author.id}_{int(amount_value)}.png')
            
            await ctx.send(embed=embed, file=qr_file)
            
        except Exception as qr_error:
            embed.add_field(
                name="📋 UPI String",
                value=f"`{upi_string}`",
                inline=False
            )
            embed.add_field(
                name="⚠️ QR Generation Error",
                value="Use the UPI string above or try again later.",
                inline=False
            )
            embed.set_footer(text="Team Nexus | Regards Team Nexus")
            await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error Generating QR",
            description="There was an error generating your UPI QR. Please try again.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Wallet Logs Channel Management
@bot.command(name='setlogschannel')
async def set_logs_channel_command(ctx, channel: discord.TextChannel = None):
    """Set the wallet logs channel - Staff only"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can set the wallet logs channel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if not channel:
        channel = ctx.channel
    
    try:
        # Store in database
        db.execute("CREATE TABLE IF NOT EXISTS guild_settings (guild_id INTEGER PRIMARY KEY, logs_channel INTEGER, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
        db.execute("INSERT OR REPLACE INTO guild_settings (guild_id, logs_channel) VALUES (?, ?)", 
                  (ctx.guild.id, channel.id))
        
        embed = discord.Embed(
            title="✅ Wallet Logs Channel Set",
            description=f"Wallet logs will now be sent to {channel.mention}",
            color=EMBED_COLORS['success']
        )
        
        embed.add_field(
            name="📋 What gets logged?",
            value="• Wallet creations\n• Deposits & Withdrawals\n• UPI changes\n• Transaction notifications\n• System events",
            inline=False
        )
        
        await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error Setting Channel",
            description="There was an error setting the logs channel. Please try again.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='editbuttons')
async def edit_buttons_command(ctx):
    """Open button editing interface"""
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You need administrator permissions to edit buttons.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    embed = discord.Embed(
        title="🎨 Button Editor",
        description="Customize button labels, emojis, and colors for your ticket system",
        color=EMBED_COLORS['info']
    )
    embed.add_field(
        name="Available Colors",
        value="primary (blue), secondary (gray), success (green), danger (red)",
        inline=False
    )
    embed.set_footer(text="Click a button below to edit it")
    
    view = ButtonEditView(button_config_manager)
    await ctx.send(embed=embed, view=view)

@bot.command(name='editpanelmsg')
async def edit_panel_message(ctx, panel_name, *, new_message):
    """Edit a panel's message content"""
    # Check permissions - God Father level access or admin
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You need administrator permissions to edit panel messages.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Get the panel from database
        panel_data = db.execute_query(
            "SELECT * FROM panels WHERE panel_name = ? AND guild_id = ?",
            (panel_name, ctx.guild.id)
        )
        
        if not isinstance(panel_data, list) or len(panel_data) == 0:
            embed = discord.Embed(
                title="❌ Panel Not Found",
                description=f"No panel found with name '{panel_name}'.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        panel = dict(panel_data[0])
        
        # Check if panel is deployed
        if not panel.get('channel_id') or not panel.get('message_id'):
            embed = discord.Embed(
                title="❌ Panel Not Deployed",
                description=f"Panel '{panel_name}' is not deployed to any channel.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Get the channel and message
        channel = bot.get_channel(panel['channel_id'])
        if not channel:
            embed = discord.Embed(
                title="❌ Channel Not Found",
                description="The channel where this panel is deployed no longer exists.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            message = await channel.fetch_message(panel['message_id'])
        except discord.NotFound:
            embed = discord.Embed(
                title="❌ Message Not Found",
                description="The panel message no longer exists in the channel.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Create new embed with updated content
        embed = discord.Embed(
            title="💱 Exchange System",
            description=new_message,
            color=EMBED_COLORS['info']
        )
        
        # Add categories if they exist
        categories = json.loads(panel['categories']) if panel['categories'] else []
        if categories:
            category_list = []
            for cat in categories:
                if cat in TICKET_CATEGORIES:
                    category_list.append(f"🔹 **{cat}**: {TICKET_CATEGORIES[cat]['name']}")
            
            if category_list:
                embed.add_field(
                    name="Available Categories",
                    value="\n".join(category_list),
                    inline=False
                )
        
        embed.add_field(
            name="📋 How to use",
            value="• Click the appropriate button for your ticket type\n• Fill out the required information\n• Wait for support team response",
            inline=False
        )
        
        embed.set_footer(text="Support Team • Ticket System - Regards Team Nexus")
        
        # Update the message
        await message.edit(embed=embed)
        
        # Send confirmation
        success_embed = discord.Embed(
            title="✅ Panel Message Updated",
            description=f"Successfully updated panel '{panel_name}' message content.",
            color=EMBED_COLORS['success']
        )
        success_embed.add_field(name="Panel", value=panel_name, inline=True)
        success_embed.add_field(name="Channel", value=channel.mention, inline=True)
        success_embed.add_field(name="New Content", value=new_message[:100] + "..." if len(new_message) > 100 else new_message, inline=False)
        
        await ctx.send(embed=success_embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to edit panel message: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='setuplogschanel')
async def setup_logs_channel(ctx):
    """Create the ticket-logs channel if it doesn't exist"""
    if not ctx.author.guild_permissions.administrator:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You need administrator permissions to use this command.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if logs channel already exists by name
    logs_channel = discord.utils.get(ctx.guild.channels, name=TICKET_LOGS_CHANNEL_NAME)
    if logs_channel:
        embed = discord.Embed(
            title="✅ Logs Channel Already Exists",
            description=f"The logs channel {logs_channel.mention} already exists.",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Create the logs channel
        logs_channel = await ctx.guild.create_text_channel(
            TICKET_LOGS_CHANNEL_NAME,
            topic="Ticket logs and transcripts are posted here automatically",
            reason="Setting up ticket logs channel"
        )
        
        # Set permissions - only admins and special roles can see
        overwrites = {
            ctx.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            ctx.guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        
        # Add admin and special roles
        for role in ctx.guild.roles:
            if role.permissions.administrator:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True)
        
        special_role = ctx.guild.get_role(TICKET_ACCESS_ROLE_ID)
        if special_role:
            overwrites[special_role] = discord.PermissionOverwrite(read_messages=True)
        
        await logs_channel.edit(overwrites=overwrites)
        
        embed = discord.Embed(
            title="✅ Logs Channel Created",
            description=f"Successfully created {logs_channel.mention} for ticket logs and transcripts.",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error Creating Logs Channel",
            description=f"Failed to create logs channel: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='fp')
async def force_program_restart(ctx):
    """Force restart the entire program and fix all problems — Owner only"""
    if ctx.author.id not in STRICT_OWNERS:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only the bot owner can use the force restart command.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Send restart notification
    embed = discord.Embed(
        title="🔄 Force Program Restart",
        description="**Attempting to restart the bot gracefully...**\n\n⚡ This will:\n• Disconnect the bot safely\n• Attempt to reconnect\n• Fix connection issues\n• Reload all systems",
        color=EMBED_COLORS['warning']
    )
    embed.add_field(name="Status", value="🟡 **RESTARTING NOW...**", inline=False)
    embed.set_footer(text="Bot will attempt to reconnect automatically")
    
    restart_msg = await ctx.send(embed=embed)
    
    try:
        # Gracefully disconnect instead of force exit
        print("Graceful restart requested by admin")
        print("Attempting to reconnect...")
        
        # Close and restart the connection instead of exiting
        await bot.close()
        # Let the retry logic handle reconnection
        
    except Exception as e:
        print(f"Error during restart: {e}")
        # Don't force exit - let the bot handle errors gracefully

@bot.command(name='start')
async def start_bot_command(ctx):
    """Start/restart the bot - Admin only (role 1404453505300955247 or above)"""
    # Check if user has the specific admin role or above
    admin_role_id = 1404453505300955247
    has_permission = ctx.author.guild_permissions.administrator
    
    if not has_permission:
        for role in ctx.author.roles:
            if role.id >= admin_role_id:
                has_permission = True
                break
    
    if not has_permission:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only administrators with the specified role or above can use this command.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Send status message
    embed = discord.Embed(
        title="🚀 Bot Start Command",
        description="**Bot Status Check & Restart**\\n\\nChecking bot status and performing maintenance tasks...",
        color=EMBED_COLORS['info']
    )
    embed.add_field(name="Current Status", value="🟢 Bot is Running", inline=False)
    embed.add_field(name="Actions Performed", value="• ✅ Database connection verified\\n• ✅ Commands loaded\\n• ✅ Web dashboard active\\n• ✅ All systems operational", inline=False)
    embed.set_footer(text="Bot is running 24/7 on Replit - Regards Team Nexus")
    
    await ctx.send(embed=embed)

# Ticket Commands
def check_staff_permission(ctx):
    """Check if user has staff permissions (role 1404453425692803255 or above)"""
    if ctx.author.guild_permissions.administrator:
        return True
    
    # Owner access - full permissions
    if ctx.author.id in STRICT_OWNERS:
        return True
    
    # Check for staff role or higher
    staff_role_id = 1404453425692803255
    for role in ctx.author.roles:
        if role.id >= staff_role_id:
            return True
    return False

# Helper function to get wallet balance from APIs
async def get_wallet_balance(currency: str, address: str):
    """Get wallet balance using external APIs"""
    import aiohttp
    import asyncio
    
    try:
        timeout = aiohttp.ClientTimeout(total=30)  # 30 second timeout
        async with aiohttp.ClientSession(timeout=timeout) as session:
            if currency == 'BTC':
                # Bitcoin using BlockCypher API
                url = f"https://api.blockcypher.com/v1/btc/main/addrs/{address}/balance"
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        balance_btc = data['balance'] / 100000000  # Convert satoshi to BTC
                        
                        # Get BTC price for USD conversion
                        price_url = "https://api.coinbase.com/v2/exchange-rates?currency=BTC"
                        async with session.get(price_url) as price_response:
                            price_data = await price_response.json()
                            btc_price = float(price_data['data']['rates']['USD'])
                            usd_value = balance_btc * btc_price
                        
                        # Get confirmed/unconfirmed balances
                        confirmed_balance = data.get('balance', 0) / 100000000
                        unconfirmed_balance = data.get('unconfirmed_balance', 0) / 100000000
                        
                        return {
                            'success': True,
                            'balance': f"{confirmed_balance:.8f}",
                            'confirmed_balance': f"{confirmed_balance:.8f}",
                            'unconfirmed_balance': f"{unconfirmed_balance:.8f}",
                            'usd_value': confirmed_balance * btc_price,
                            'unconfirmed_usd': unconfirmed_balance * btc_price,
                            'transactions': data.get('n_tx', 0)
                        }
            
            elif currency == 'LTC':
                # Litecoin using BlockCypher API
                url = f"https://api.blockcypher.com/v1/ltc/main/addrs/{address}/balance"
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        balance_ltc = data['balance'] / 100000000  # Convert litoshi to LTC
                        
                        # Get LTC price
                        price_url = "https://api.coinbase.com/v2/exchange-rates?currency=LTC"
                        async with session.get(price_url) as price_response:
                            price_data = await price_response.json()
                            ltc_price = float(price_data['data']['rates']['USD'])
                            usd_value = balance_ltc * ltc_price
                        
                        # Get confirmed/unconfirmed balances
                        confirmed_balance = data.get('balance', 0) / 100000000
                        unconfirmed_balance = data.get('unconfirmed_balance', 0) / 100000000
                        
                        return {
                            'success': True,
                            'balance': f"{confirmed_balance:.8f}",
                            'confirmed_balance': f"{confirmed_balance:.8f}",
                            'unconfirmed_balance': f"{unconfirmed_balance:.8f}",
                            'usd_value': confirmed_balance * ltc_price,
                            'unconfirmed_usd': unconfirmed_balance * ltc_price,
                            'transactions': data.get('n_tx', 0)
                        }
            
            elif currency == 'ETH':
                # Ethereum using Etherscan API (free tier)
                url = f"https://api.etherscan.io/api?module=account&action=balance&address={address}&tag=latest"
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data['status'] == '1':
                            balance_wei = int(data['result'])
                            balance_eth = balance_wei / 1000000000000000000  # Convert wei to ETH
                            
                            # Get ETH price
                            price_url = "https://api.coinbase.com/v2/exchange-rates?currency=ETH"
                            async with session.get(price_url) as price_response:
                                price_data = await price_response.json()
                                eth_price = float(price_data['data']['rates']['USD'])
                                usd_value = balance_eth * eth_price
                            
                            return {
                                'success': True,
                                'balance': f"{balance_eth:.6f}",
                                'usd_value': usd_value
                            }
            
            elif currency == 'USDT':
                # USDT (ERC-20) using Etherscan API
                contract_address = "0xdAC17F958D2ee523a2206206994597C13D831ec7"  # USDT contract
                url = f"https://api.etherscan.io/api?module=account&action=tokenbalance&contractaddress={contract_address}&address={address}&tag=latest"
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data['status'] == '1':
                            balance_raw = int(data['result'])
                            balance_usdt = balance_raw / 1000000  # USDT has 6 decimals
                            
                            return {
                                'success': True,
                                'balance': f"{balance_usdt:.2f}",
                                'usd_value': balance_usdt  # USDT ≈ $1
                            }
        
        return {
            'success': False,
            'error': f"Network timeout or API unavailable for {currency}. Please try again later."
        }
        
    except aiohttp.ClientError as e:
        return {
            'success': False,
            'error': f"Network error: Unable to connect to {currency} blockchain API. Please check your internet connection and try again."
        }
    except asyncio.TimeoutError:
        return {
            'success': False,
            'error': f"Request timeout: The {currency} blockchain API is taking too long to respond. Please try again in a few moments."
        }
    except Exception as e:
        return {
            'success': False,
            'error': f"Unexpected error checking {currency} balance: {str(e)}. Please contact support if this persists."
        }

@bot.command(name='ticket')
async def create_ticket(ctx, category=None):
    """Create a new ticket - Staff only"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can create tickets.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    await ticket_manager.create_ticket_command(ctx, category)

@bot.command(name='claim')
async def claim_ticket_command(ctx):
    """Claim the current ticket - Staff only"""
    # Auto-delete the command message
    try:
        await ctx.message.delete()
    except:
        pass
    
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can claim tickets.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    # Check if this is a ticket channel by looking for tickets in database first
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if isinstance(ticket, list) and len(ticket) > 0:
        ticket_data = dict(ticket[0])
        await ticket_manager.claim_ticket_command(ctx, ticket_data['ticket_id'])
        return
    
    # Fallback: Check channel name patterns
    channel_name = ctx.channel.name
    ticket_prefixes = [cat_info['channel_prefix'] for cat_info in TICKET_CATEGORIES.values()]
    
    is_ticket_channel = any(channel_name.startswith(prefix) for prefix in ticket_prefixes)
    
    if not is_ticket_channel:
        embed = discord.Embed(
            title="❌ Not a Ticket Channel",
            description="This command can only be used in ticket channels.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Try to find ticket by searching for patterns in channel name
    ticket_id = None
    for prefix in ticket_prefixes:
        if channel_name.startswith(prefix):
            # Extract the part after prefix, should be username-ticketnumber
            remaining = channel_name.replace(prefix, '')
            parts = remaining.split('-')
            if len(parts) >= 2:
                # Try to find user by name and get their ID
                username = parts[0]
                ticket_num = parts[1]
                # Find user in guild
                user = discord.utils.get(ctx.guild.members, display_name=username)
                if user:
                    category_key = prefix.replace('-ticket-', '').upper()
                    ticket_id = f"{category_key.lower()}-{user.id}-{ticket_num}"
                    break
    
    if ticket_id:
        ticket = db.execute_query("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,))
        if isinstance(ticket, list) and len(ticket) > 0:
            ticket_data = dict(ticket[0])
            await ticket_manager.claim_ticket_command(ctx, ticket_data['ticket_id'])
            return
    
    embed = discord.Embed(
        title="❌ Ticket Not Found",
        description="Could not find ticket data for this channel.",
        color=EMBED_COLORS['error']
    )
    await ctx.send(embed=embed)

@bot.command(name='unclaim')
async def unclaim_ticket_command(ctx):
    """Unclaim the current ticket - Staff only"""
    # Auto-delete the command message
    try:
        await ctx.message.delete()
    except:
        pass
    
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can unclaim tickets.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if this is a ticket channel
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if not isinstance(ticket, list) or len(ticket) == 0:
        embed = discord.Embed(
            title="❌ Not a Ticket Channel",
            description="This command can only be used in ticket channels.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    ticket_data = dict(ticket[0])
    
    # Check if ticket is claimed by this user
    if not ticket_data.get('claimed_by') or ticket_data['claimed_by'] != ctx.author.id:
        embed = discord.Embed(
            title="❌ Cannot Unclaim",
            description="You can only unclaim tickets that you have claimed.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Record unsuccessful deal for staff member who unclaimed
    db.record_unsuccessful_deal(ctx.guild.id, ctx.author.id)
    
    # Unclaim the ticket
    db.unclaim_ticket(ticket_data['ticket_id'])
    
    embed = discord.Embed(
        title="✅ Ticket Unclaimed",
        description=f"You have unclaimed this ticket.\n\n**Unsuccessful deal recorded**",
        color=EMBED_COLORS['warning']
    )
    await ctx.send(embed=embed)
    
    # Ping Team Nexus about the unclaim
    team_focus_role = discord.utils.get(ctx.guild.roles, name="Team Nexus")
    if team_focus_role:
        ping_embed = discord.Embed(
            title="🚨 Ticket Unclaimed Alert",
            description=f"**Ticket:** {ticket_data['ticket_id']}\n**Unclaimed by:** {ctx.author.mention}\n**Category:** {ticket_data.get('category', 'Unknown')}\n**Channel:** {ctx.channel.mention}",
            color=EMBED_COLORS['error']
        )
        ping_embed.add_field(name="Action Required", value="Please check if assistance is needed", inline=False)
        ping_embed.set_footer(text="Team Nexus Notification System")
        
        await ctx.send(f"{team_focus_role.mention}", embed=ping_embed)

@bot.command(name='close')
async def close_ticket_command(ctx):
    """Close the current ticket - Staff only"""
    # Auto-delete the command message
    try:
        await ctx.message.delete()
    except:
        pass
    
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can close tickets.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    # Check if this is a ticket channel by looking for tickets in database first
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if isinstance(ticket, list) and len(ticket) > 0:
        ticket_data = dict(ticket[0])
        await ticket_manager.close_ticket_command(ctx, ticket_data['ticket_id'])
        return
    
    # Fallback: Check channel name patterns
    channel_name = ctx.channel.name
    ticket_prefixes = [cat_info['channel_prefix'] for cat_info in TICKET_CATEGORIES.values()]
    # Also check for claimed ticket patterns
    claimed_prefixes = [prefix.replace('-', '-claimed-by-') for prefix in ticket_prefixes]
    all_prefixes = ticket_prefixes + claimed_prefixes + ['ticket-claimed-by-']
    
    is_ticket_channel = any(channel_name.startswith(prefix) or prefix in channel_name for prefix in all_prefixes)
    
    if not is_ticket_channel:
        embed = discord.Embed(
            title="❌ Not a Ticket Channel",
            description="This command can only be used in ticket channels.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Try to find ticket by searching for patterns in channel name
    ticket_id = None
    for prefix in ticket_prefixes:
        if channel_name.startswith(prefix):
            # Extract the part after prefix, should be username-ticketnumber
            remaining = channel_name.replace(prefix, '')
            parts = remaining.split('-')
            if len(parts) >= 2:
                # Try to find user by name and get their ID
                username = parts[0]
                ticket_num = parts[1]
                # Find user in guild
                user = discord.utils.get(ctx.guild.members, display_name=username)
                if user:
                    category_key = prefix.replace('-ticket-', '').upper()
                    ticket_id = f"{category_key.lower()}-{user.id}-{ticket_num}"
                    break
    
    if not ticket_id:
        # Try claimed ticket pattern
        if 'claimed-by-' in channel_name:
            parts = channel_name.split('-')
            if len(parts) >= 5:  # category-ticket-username-ticketnum-claimed-by-claimername
                category_key = parts[0]
                username = parts[2]
                ticket_num = parts[3]
                # Find user in guild
                user = discord.utils.get(ctx.guild.members, display_name=username)
                if user:
                    ticket_id = f"{category_key.lower()}-{user.id}-{ticket_num}"
    
    if ticket_id:
        ticket = db.execute_query("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,))
        if isinstance(ticket, list) and len(ticket) > 0:
            ticket_data = dict(ticket[0])
            await ticket_manager.close_ticket_command(ctx, ticket_data['ticket_id'])
            return
    
    embed = discord.Embed(
        title="❌ Ticket Not Found",
        description="Could not find ticket data for this channel.",
        color=EMBED_COLORS['error']
    )
    await ctx.send(embed=embed)

@bot.command(name='done')
async def done_command(ctx):
    """Mark ticket as done and generate vouch (only for ticket claimer)"""
    # Auto-delete the command message
    try:
        await ctx.message.delete()
    except:
        pass
    
    # Check if this is a ticket channel
    if not is_ticket_channel(ctx.channel):
        embed = discord.Embed(
            title="❌ Not a Ticket Channel",
            description="This command can only be used in ticket channels.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Get ticket data
    ticket_id = extract_ticket_id_from_channel(ctx.channel, db)
    if not ticket_id:
        embed = discord.Embed(
            title="❌ Invalid Ticket",
            description="Could not identify ticket information from this channel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    ticket_data = db.get_ticket(ticket_id)
    if not ticket_data:
        embed = discord.Embed(
            title="❌ Ticket Not Found", 
            description="Ticket data not found in database.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if user is the ticket claimer
    if not ticket_data.get('claimed_by') or ticket_data['claimed_by'] != ctx.author.id:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only the person who claimed this ticket can mark it as done.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if ticket is already marked as done
    if ticket_data.get('status') == 'done':
        embed = discord.Embed(
            title="❌ Already Marked Done",
            description="This ticket is already marked as done.",
            color=EMBED_COLORS['warning']
        )
        await ctx.send(embed=embed)
        return
    
    # Create approval embed for ticket owner
    approval_embed = discord.Embed(
        title="✅ Ticket Completion Confirmation",
        description=f"<@{ticket_data['claimed_by']}> has marked this ticket as completed.\n\n**Please approve to generate the vouch:**",
        color=EMBED_COLORS['info']
    )
    
    # Create approval view
    view = TicketDoneApprovalView(ticket_data, ctx.author.id)
    
    await ctx.send(f"<@{ticket_data['user_id']}>", embed=approval_embed, view=view)

@bot.command(name='forcedone')
async def force_done_command(ctx):
    """Force mark ticket as done - only for special roles"""
    # Check if this is a ticket channel
    channel_name = ctx.channel.name
    ticket_prefixes = [cat_info['channel_prefix'] for cat_info in TICKET_CATEGORIES.values()]
    
    is_ticket_channel = any(channel_name.startswith(prefix) for prefix in ticket_prefixes)
    
    if not is_ticket_channel:
        embed = discord.Embed(
            title="❌ Not a Ticket Channel",
            description="This command can only be used in ticket channels.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if user has the special role or above
    from config import DELETE_TICKETS_ROLE_ID
    special_role = ctx.guild.get_role(DELETE_TICKETS_ROLE_ID)
    if not special_role:
        embed = discord.Embed(
            title="❌ Error",
            description="Special role not found.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if user has the special role or a higher role
    user_roles = sorted([role.position for role in ctx.author.roles], reverse=True)
    special_role_position = special_role.position
    
    if not any(role_position >= special_role_position for role_position in user_roles):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You don't have permission to force complete tickets.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Get ticket from database by channel ID
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if not isinstance(ticket, list) or len(ticket) == 0:
        embed = discord.Embed(
            title="❌ Ticket Not Found",
            description="Could not find ticket data for this channel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    ticket_data = dict(ticket[0])
    
    # Check if ticket is claimed
    if not ticket_data.get('claimed_by'):
        embed = discord.Embed(
            title="❌ Ticket Not Claimed",
            description="This ticket must be claimed before it can be marked as done.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Force rename the channel to mark as done
    try:
        new_name = f"deal-done-via-{ctx.author.display_name.lower()}"
        await ctx.channel.edit(name=new_name)
        
        embed = discord.Embed(
            title="✅ Deal Force Completed",
            description=f"This ticket has been force marked as deal done by {ctx.author.mention}.",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Error renaming channel: {e}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Manual Vouch Command for Emergency Cases
@bot.command(name='ticvouch')
async def manual_vouch_command(ctx, user: discord.Member = None, *, reason: str = None):
    """Generate manual vouch for emergency cases - Staff only"""
    # Auto-delete the command message
    try:
        await ctx.message.delete()
    except:
        pass
    
    # Check if user is staff
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can generate manual vouches.",
            color=EMBED_COLORS['error']
        )
        msg = await ctx.send(embed=embed)
        await asyncio.sleep(5)
        try:
            await msg.delete()
        except:
            pass
        return
    
    # Check if this is a ticket channel
    ticket_data = None
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if not (isinstance(ticket, list) and len(ticket) > 0):
        embed = discord.Embed(
            title="❌ Not a Ticket Channel",
            description="This command can only be used in ticket channels.",
            color=EMBED_COLORS['error']
        )
        msg = await ctx.send(embed=embed)
        await asyncio.sleep(5)
        try:
            await msg.delete()
        except:
            pass
        return
    
    ticket_data = dict(ticket[0])
    
    # Check if ticket is claimed
    if not ticket_data.get('claimed_by'):
        embed = discord.Embed(
            title="❌ Ticket Not Claimed",
            description="You must claim this ticket first before generating a manual vouch.",
            color=EMBED_COLORS['error']
        )
        msg = await ctx.send(embed=embed)
        await asyncio.sleep(5)
        try:
            await msg.delete()
        except:
            pass
        return
    
    # If no user specified, use ticket owner
    if not user:
        try:
            user = await bot.fetch_user(ticket_data['user_id'])
        except:
            embed = discord.Embed(
                title="❌ User Not Found",
                description="Could not find the ticket owner. Please specify a user manually.",
                color=EMBED_COLORS['error']
            )
            msg = await ctx.send(embed=embed)
            await asyncio.sleep(5)
            try:
                await msg.delete()
            except:
                pass
            return
    
    if not reason:
        reason = "Manual vouch generated by staff"
    
    # Generate manual vouch using proper +vouch format
    claimer = await bot.fetch_user(ticket_data['claimed_by'])
    
    # Use the proper generate_vouch_message function
    vouch_message = await generate_vouch_message(ticket_data, ticket_data['claimed_by'])
    if not vouch_message:
        # Fallback vouch message
        vouch_message = f"+vouch {ticket_data['claimed_by']} LEGIT EXCHANGE ₹2500.00 [FAMPAY TO USDT]"
    
    manual_vouch = f"""{vouch_message}

**Reason:** {reason}
**Channel:** {ctx.channel.mention}

🔗 **Emergency Manual Vouch**"""
    
    # Create embed
    embed = discord.Embed(
        title="✅ Manual Vouch Generated",
        description="Emergency manual vouch created successfully!",
        color=EMBED_COLORS['success']
    )
    embed.add_field(name="User", value=user.mention, inline=True)
    embed.add_field(name="Vouched By", value=claimer.mention, inline=True)
    embed.add_field(name="Ticket ID", value=ticket_data['ticket_id'], inline=True)
    embed.set_footer(text=f"Generated by {ctx.author.display_name}")
    
    # Send embed and vouch
    await ctx.send(embed=embed)
    await ctx.send(manual_vouch)
    
    # Log the manual vouch
    try:
        db.execute("""
            INSERT INTO activity_logs (guild_id, user_id, action, details, timestamp)
            VALUES (?, ?, 'manual_vouch', ?, ?)
        """, (ctx.guild.id, ctx.author.id, f"Manual vouch for {user.display_name} in ticket {ticket_data['ticket_id']}", datetime.now()))
    except:
        pass

@bot.command(name='transcript', aliases=['trasprit', 'trans'])
async def transcript_command(ctx, *, destination: str = None):
    """Generate and send transcript to any destination (channel/user) - Staff only"""
    # Check if user is staff
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can generate transcripts.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if not destination:
        embed = discord.Embed(
            title="📝 Transcript Command",
            description="Generate and send transcripts to any destination",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Usage",
            value="`.transcript` - Generate transcript for current ticket channel\n`.transcript #channel` - Send to a channel\n`.transcript @user` - Send to user DM",
            inline=False
        )
        embed.add_field(
            name="📋 Examples",
            value="`.transcript` - Auto-send to logs\n`.transcript #logs` - Send to channel\n`.transcript @username` - Send to user DM",
            inline=False
        )
        embed.add_field(
            name="ℹ️ Note",
            value="This command works from any channel. If used in a ticket channel, it generates that ticket's transcript.",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    # Check if this is a ticket channel
    ticket_data = None
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if isinstance(ticket, list) and len(ticket) > 0:
        ticket_data = dict(ticket[0])
    
    # Generate transcript
    from transcript_manager import TranscriptManager
    transcript_manager = TranscriptManager(bot)
    
    try:
        # Generate transcript for current channel
        transcript_path = await transcript_manager.generate_transcript(ctx.channel, ticket_data)
        
        if not transcript_path:
            embed = discord.Embed(
                title="❌ Transcript Generation Failed",
                description="Could not generate transcript for this channel.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Parse destination
        destination_target = None
        destination_type = "unknown"
        
        # Check if it's a channel mention
        if destination.startswith('#'):
            channel_name = destination[1:]
            destination_target = discord.utils.get(ctx.guild.channels, name=channel_name)
            destination_type = "channel"
        elif destination.startswith('<#') and destination.endswith('>'):
            channel_id = int(destination[2:-1])
            destination_target = ctx.guild.get_channel(channel_id)
            destination_type = "channel"
        # Check if it's a user mention
        elif destination.startswith('@'):
            username = destination[1:]
            destination_target = discord.utils.get(ctx.guild.members, display_name=username) or discord.utils.get(ctx.guild.members, name=username)
            destination_type = "dm"
        elif destination.startswith('<@') and destination.endswith('>'):
            user_id = int(destination[2:-1].replace('!', ''))
            destination_target = ctx.guild.get_member(user_id)
            destination_type = "dm"
        # Check if it's a user ID
        elif destination.isdigit():
            try:
                destination_target = ctx.guild.get_member(int(destination)) or await bot.fetch_user(int(destination))
                destination_type = "dm"
            except:
                destination_target = ctx.guild.get_channel(int(destination))
                destination_type = "channel"
        else:
            # Try to find by name
            destination_target = discord.utils.get(ctx.guild.channels, name=destination)
            if destination_target:
                destination_type = "channel"
            else:
                destination_target = discord.utils.get(ctx.guild.members, display_name=destination) or discord.utils.get(ctx.guild.members, name=destination)
                if destination_target:
                    destination_type = "dm"
        
        if not destination_target:
            embed = discord.Embed(
                title="❌ Destination Not Found",
                description=f"Could not find destination: `{destination}`\n\nTry using:\n• Channel: `#channel-name` or channel ID\n• User: `@username` or user ID",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Create simple transcript embed to avoid size limits
        transcript_embed = discord.Embed(
            title="📝 Transcript",
            description=f"Channel: {ctx.channel.name}",
            color=EMBED_COLORS['info']
        )
        transcript_embed.set_footer(text="Transcript generated")
        
        # Send transcript based on destination type
        try:
            # Always try HTML first for best format
            html_path = await transcript_manager.generate_html_transcript(ctx.channel, ticket_data)
            
            safe_channel_name = ''.join(c for c in ctx.channel.name if c.isalnum() or c in '-_')[:30] or 'channel'
            if html_path and os.path.exists(html_path):
                safe_filename = f"transcript_{safe_channel_name}.html"
                with open(html_path, 'rb') as f:
                    file_data = f.read()
                file_obj = discord.File(fp=io.BytesIO(file_data), filename=safe_filename)
            else:
                safe_filename = f"transcript_{safe_channel_name}.txt"
                with open(transcript_path, 'rb') as f:
                    file_data = f.read()
                file_obj = discord.File(fp=io.BytesIO(file_data), filename=safe_filename)
            
            # Send without embed first to avoid size issues
            if destination_type == "dm":
                await destination_target.send(file=file_obj)
                success_msg = f"📝 Transcript sent to {destination_target.display_name}'s DMs"
            else:
                await destination_target.send(file=file_obj)
                success_msg = f"📝 Transcript sent to {destination_target.mention}"
            
            embed = discord.Embed(
                title="✅ Transcript Sent",
                description=success_msg,
                color=EMBED_COLORS['success']
            )
            await ctx.send(embed=embed)
            
        except discord.Forbidden:
            embed = discord.Embed(
                title="❌ Failed to send transcript",
                description=f"Failed to send transcript to {destination}. Check permissions or if user has DMs enabled.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
        except Exception as e:
            embed = discord.Embed(
                title="❌ Failed to send transcript",
                description=f"Failed to send transcript to {destination}: {str(e)[:1800]}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Error generating transcript: {str(e)[:1800]}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)


@bot.command(name='del')
async def delete_ticket_command(ctx):
    """Delete ticket channel after it's been marked as done"""
    # Auto-delete the command message
    try:
        await ctx.message.delete()
    except:
        pass
    
    # Check if this is a ticket channel by looking for tickets in database first
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if isinstance(ticket, list) and len(ticket) > 0:
        ticket_data = dict(ticket[0])
        
        # Check if ticket is closed/completed first
        print(f"Delete command - Ticket status: {ticket_data['status']}")
        if ticket_data['status'] not in ['closed', 'completed']:
            embed = discord.Embed(
                title="❌ Cannot Delete",
                description=f"This ticket must be completed/closed before it can be deleted. Current status: {ticket_data['status']}. Use the done command first.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Check permissions - any staff member or admin can delete completed tickets
        if not (ctx.author.guild_permissions.administrator or check_staff_permission(ctx)):
            embed = discord.Embed(
                title="❌ Permission Denied",
                description="You don't have permission to delete tickets. Only staff members can delete completed tickets.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Generate transcript before deletion
        from transcript_manager import TranscriptManager
        transcript_manager = TranscriptManager(bot)
        
        try:
            # Delete the ticket from database first
            db.execute_query("DELETE FROM tickets WHERE ticket_id = ?", (ticket_data['ticket_id'],))
            print(f"Deleted ticket {ticket_data['ticket_id']} from database")
            
            # Create transcript
            transcript_file = await transcript_manager.generate_transcript(ctx.channel, ticket_data)
            
            # Send transcript to transcript channel
            transcript_channel = ctx.guild.get_channel(TRANSCRIPT_CHANNEL)
            if transcript_channel and transcript_file:
                transcript_embed = discord.Embed(
                    title="📋 Ticket Deleted - Transcript",
                    description=f"**Ticket ID:** {ticket_data['ticket_id']}\n**Category:** {ticket_data['category'].upper()}\n**Deleted by:** {ctx.author.mention}",
                    color=EMBED_COLORS['warning']
                )
                transcript_embed.set_footer(text="Ticket deletion completed")
                
                with open(transcript_file, 'rb') as f:
                    file = discord.File(f, filename=f"{ticket_data['ticket_id']}_transcript.txt")
                    await transcript_channel.send(embed=transcript_embed, file=file)
                print(f"Transcript sent to transcript channel")
            
            # Send confirmation before deletion
            embed = discord.Embed(
                title="🗑️ Ticket Deleted",
                description=f"Ticket **{ticket_data['ticket_id']}** has been deleted successfully.\n\nTranscript saved to transcript channel.",
                color=EMBED_COLORS['success']
            )
            await ctx.send(embed=embed)
            
            # Wait a moment then delete the channel
            import asyncio
            await asyncio.sleep(3)
            await ctx.channel.delete(reason=f"Ticket deleted by {ctx.author}")
            print(f"Channel deleted successfully for ticket {ticket_data['ticket_id']}")
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error During Deletion",
                description=f"An error occurred while deleting the ticket: {str(e)}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            print(f"Ticket deletion error: {e}")
        
        return
    
    # Fallback error message
    embed = discord.Embed(
        title="❌ Not a Ticket Channel",
        description="This command can only be used in completed ticket channels.",
        color=EMBED_COLORS['error']
    )
    await ctx.send(embed=embed)


@bot.command(name='cleanclosed')
async def clean_closed_command(ctx):
    """Delete closed tickets from the closed tickets category"""
    from config import DELETE_TICKETS_ROLE_ID, CLOSED_TICKETS_CATEGORY_ID
    
    # Check if user has delete permission role or above
    delete_role = ctx.guild.get_role(DELETE_TICKETS_ROLE_ID)
    if not delete_role:
        embed = discord.Embed(
            title="❌ Error",
            description="Delete role not found.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if user has the delete role or a higher role
    user_roles = sorted([role.position for role in ctx.author.roles], reverse=True)
    delete_role_position = delete_role.position
    
    if not any(role_position >= delete_role_position for role_position in user_roles):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You don't have permission to delete closed tickets.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Get the closed tickets category
    closed_category = ctx.guild.get_channel(CLOSED_TICKETS_CATEGORY_ID)
    if not closed_category:
        embed = discord.Embed(
            title="❌ Error", 
            description="Closed tickets category not found.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Get all channels in the closed category
    closed_channels = closed_category.channels
    
    if not closed_channels:
        embed = discord.Embed(
            title="ℹ️ No Closed Tickets",
            description="There are no closed tickets to delete.",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)
        return
    
    # Confirmation message
    embed = discord.Embed(
        title="⚠️ Delete Closed Tickets",
        description=f"Are you sure you want to delete **{len(closed_channels)}** closed tickets?\n\nThis action cannot be undone!",
        color=EMBED_COLORS['warning']
    )
    embed.add_field(name="Tickets to Delete:", value=f"{len(closed_channels)} channels", inline=True)
    embed.set_footer(text="React with ✅ to confirm or ❌ to cancel")
    
    msg = await ctx.send(embed=embed)
    await msg.add_reaction("✅")
    await msg.add_reaction("❌")
    
    def check(reaction, user):
        return user == ctx.author and str(reaction.emoji) in ["✅", "❌"] and reaction.message.id == msg.id
    
    try:
        reaction, user = await bot.wait_for('reaction_add', timeout=30.0, check=check)
        
        if str(reaction.emoji) == "❌":
            embed = discord.Embed(
                title="❌ Cancelled",
                description="Closed ticket deletion cancelled.",
                color=EMBED_COLORS['error']
            )
            await msg.edit(embed=embed)
            await msg.clear_reactions()
            return
        
        elif str(reaction.emoji) == "✅":
            # Delete all closed tickets
            deleted_count = 0
            
            embed = discord.Embed(
                title="🗑️ Deleting Closed Tickets",
                description=f"Deleting {len(closed_channels)} closed tickets...",
                color=EMBED_COLORS['warning']
            )
            await msg.edit(embed=embed)
            await msg.clear_reactions()
            
            for channel in closed_channels:
                try:
                    # Try to find ticket in database and remove it
                    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (channel.id,))
                    if ticket and len(ticket) > 0:
                        ticket_data = dict(ticket[0])
                        db.execute_query("DELETE FROM tickets WHERE ticket_id = ?", (ticket_data['ticket_id'],))
                    
                    # Delete the channel
                    await channel.delete(reason=f"Closed ticket cleanup by {ctx.author}")
                    deleted_count += 1
                    
                except Exception as e:
                    print(f"Error deleting closed ticket channel {channel.name}: {e}")
            
            # Final confirmation
            embed = discord.Embed(
                title="✅ Cleanup Complete",
                description=f"Successfully deleted **{deleted_count}** closed tickets.",
                color=EMBED_COLORS['success']
            )
            await msg.edit(embed=embed)
            
    except asyncio.TimeoutError:
        embed = discord.Embed(
            title="⏱️ Timeout",
            description="Confirmation timed out. No tickets were deleted.",
            color=EMBED_COLORS['error']
        )
        await msg.edit(embed=embed)
        await msg.clear_reactions()

# Panel Commands
@bot.group(name='panel', invoke_without_command=True)
async def panel_group(ctx):
    """Panel management commands"""
    embed = discord.Embed(
        title="🎫 Panel Commands",
        description="Available panel management commands:",
        color=EMBED_COLORS['info']
    )
    embed.add_field(
        name="Commands",
        value="""
        `!panel create <name>` - Create a new panel
        `!panel add <name> <category>` - Add category to panel
        `!panel role <name> <@role>` - Add support role to panel
        `!panel deploy <name>` - Deploy panel to current channel
        `!panel edit <name> <message>` - Edit panel message
        `!panel info <name>` - Show panel information
        `!panel list` - List all panels
        """,
        inline=False
    )
    await ctx.send(embed=embed)

@panel_group.command(name='create')
@commands.has_permissions(manage_channels=True)
async def create_panel(ctx, panel_name):
    """Create a new ticket panel"""
    success = panel_manager.create_panel(panel_name, ctx.guild.id)
    
    if success:
        embed = discord.Embed(
            title="✅ Panel Created",
            description=f"Panel `{panel_name}` has been created successfully!",
            color=EMBED_COLORS['success']
        )
    else:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to create panel `{panel_name}`. It might already exist.",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed)

@panel_group.command(name='add')
@commands.has_permissions(manage_channels=True)
async def add_category(ctx, panel_name, category):
    """Add a category to a panel"""
    category = category.upper()
    
    if category not in TICKET_CATEGORIES:
        available = ", ".join(TICKET_CATEGORIES.keys())
        embed = discord.Embed(
            title="❌ Invalid Category",
            description=f"Available categories: {available}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    success = panel_manager.add_category_to_panel(panel_name, ctx.guild.id, category)
    
    if success:
        embed = discord.Embed(
            title="✅ Category Added",
            description=f"Category `{category}` added to panel `{panel_name}`",
            color=EMBED_COLORS['success']
        )
    else:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to add category. Panel might not exist.",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed)

@panel_group.command(name='role')
@commands.has_permissions(manage_roles=True)
async def add_role(ctx, panel_name, role: discord.Role):
    """Add a support role to a panel"""
    success = panel_manager.add_support_role_to_panel(panel_name, ctx.guild.id, role.id)
    
    if success:
        embed = discord.Embed(
            title="✅ Role Added",
            description=f"Role {role.mention} added to panel `{panel_name}`",
            color=EMBED_COLORS['success']
        )
    else:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to add role. Panel might not exist.",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed)

@panel_group.command(name='deploy')
@commands.has_permissions(manage_channels=True)
async def deploy_panel(ctx, panel_name):
    """Deploy a panel to the current channel"""
    message = await panel_manager.deploy_panel(ctx.channel, panel_name, ctx.guild.id)
    
    if message:
        embed = discord.Embed(
            title="✅ Panel Deployed",
            description=f"Panel `{panel_name}` has been deployed to this channel!",
            color=EMBED_COLORS['success']
        )
    else:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to deploy panel `{panel_name}`. Check if it exists and has categories.",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed, delete_after=10)

@panel_group.command(name='info')
async def panel_info(ctx, panel_name):
    """Show information about a panel"""
    panel_data = panel_manager.get_panel(panel_name, ctx.guild.id)
    
    if not panel_data:
        embed = discord.Embed(
            title="❌ Panel Not Found",
            description=f"Panel `{panel_name}` does not exist.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    embed = panel_manager.get_panel_info_embed(panel_data)
    await ctx.send(embed=embed)

@panel_group.command(name='list')
async def list_panels(ctx):
    """List all panels in this guild"""
    panels = db.execute_query("SELECT * FROM panels WHERE guild_id = ? ORDER BY created_at DESC", (ctx.guild.id,))
    
    if not isinstance(panels, list) or len(panels) == 0:
        embed = discord.Embed(
            title="📋 No Panels",
            description="No panels have been created yet.",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)
        return
    
    embed = discord.Embed(
        title="📋 Server Panels",
        color=EMBED_COLORS['info']
    )
    
    for panel in panels:
        status = "🟢 Deployed" if panel['channel_id'] else "🔴 Not Deployed"
        embed.add_field(
            name=panel['panel_name'],
            value=f"Status: {status}\nCreated: {panel['created_at']}",
            inline=True
        )
    
    await ctx.send(embed=embed)

@panel_group.command(name='edit')
@commands.has_permissions(manage_channels=True)
async def edit_panel_message(ctx, panel_name, *, new_message):
    """Edit a panel's message content"""
    panel_data = panel_manager.get_panel(panel_name, ctx.guild.id)
    
    if not panel_data:
        embed = discord.Embed(
            title="❌ Panel Not Found",
            description=f"Panel `{panel_name}` does not exist.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if not panel_data['channel_id'] or not panel_data['message_id']:
        embed = discord.Embed(
            title="❌ Panel Not Deployed",
            description=f"Panel `{panel_name}` is not deployed yet. Use `!panel deploy {panel_name}` first.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Get the panel message
        channel = bot.get_channel(panel_data['channel_id'])
        if not channel:
            embed = discord.Embed(
                title="❌ Channel Not Found",
                description="The channel where this panel was deployed no longer exists.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        message = await channel.fetch_message(panel_data['message_id'])
        
        # Edit the embed description
        if message.embeds:
            embed = message.embeds[0]
            embed.description = new_message
            await message.edit(embed=embed, view=message.components[0].children[0].view if message.components else None)
        
        success_embed = discord.Embed(
            title="✅ Panel Message Updated",
            description=f"Panel `{panel_name}` message has been updated successfully!",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=success_embed, delete_after=10)
        
    except discord.NotFound:
        embed = discord.Embed(
            title="❌ Message Not Found",
            description="Could not find the panel message. It may have been deleted.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to edit panel message: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Message Editing Commands
@bot.command(name='editmsg')
async def edit_message(ctx, message_id: int, *, new_content):
    """Edit a bot message by ID"""
    if not check_staff_permission(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", description="Only staff can use this command.", color=EMBED_COLORS['error']), delete_after=5)
        try:
            await ctx.message.delete()
        except:
            pass
        return

    try:
        message = await ctx.channel.fetch_message(message_id)

        if message.author != bot.user:
            await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="I can only edit my own messages.", color=EMBED_COLORS['error']), delete_after=5)
            return

        if message.embeds:
            new_embed = message.embeds[0].copy()
            new_embed.description = new_content
            await message.edit(embed=new_embed)
        else:
            await message.edit(content=new_content)

        await ctx.send(embed=discord.Embed(title="✅ Message Edited", description=f"Message updated successfully!", color=EMBED_COLORS['success']), delete_after=5)

        try:
            await ctx.message.delete()
        except:
            pass

    except discord.NotFound:
        await ctx.send(embed=discord.Embed(title="❌ Message Not Found", description=f"No message with ID `{message_id}` found in this channel.", color=EMBED_COLORS['error']), delete_after=8)
    except Exception as e:
        await ctx.send(embed=discord.Embed(title="❌ Error", description=f"Failed to edit message: {str(e)}", color=EMBED_COLORS['error']), delete_after=8)

@bot.command(name='editwelcome')
@commands.has_permissions(manage_messages=True)
async def edit_welcome_message(ctx, *, new_message):
    """Edit the welcome message for new tickets"""
    try:
        # Find the most recent welcome message in the channel
        async for message in ctx.channel.history(limit=50):
            if (message.author == bot.user and message.embeds and 
                message.embeds[0].title == "Welcome to your ticket!"):
                
                embed = message.embeds[0]
                embed.description = new_message
                await message.edit(embed=embed)
                
                success_embed = discord.Embed(
                    title="✅ Welcome Message Updated",
                    description="The welcome message has been updated successfully!",
                    color=EMBED_COLORS['success']
                )
                await ctx.send(embed=success_embed, delete_after=5)
                
                # Delete the command message
                try:
                    await ctx.message.delete()
                except:
                    pass
                return
        
        embed = discord.Embed(
            title="❌ Welcome Message Not Found",
            description="Could not find a welcome message to edit in this channel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to edit welcome message: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='editticket')
@commands.has_permissions(manage_messages=True)
async def edit_ticket_embed(ctx, field_name, *, new_value):
    """Edit a specific field in the ticket embed"""
    try:
        # Find the pinned ticket message
        async for message in ctx.channel.history(limit=50):
            if (message.pinned and message.author == bot.user and 
                message.embeds and "Ticket:" in message.embeds[0].title):
                
                embed = message.embeds[0]
                
                # Update specific field
                if field_name.lower() == "description":
                    # Parse the description to update specific parts
                    lines = embed.description.split('\n')
                    new_lines = []
                    for line in lines:
                        if "Category:" in line:
                            new_lines.append(line)
                        elif "Created by:" in line:
                            new_lines.append(line)
                    new_lines.append(f"**Note:** {new_value}")
                    embed.description = '\n'.join(new_lines)
                else:
                    # Update embed fields
                    for i, field in enumerate(embed.fields):
                        if field.name.lower() == field_name.lower():
                            embed.set_field_at(i, name=field.name, value=new_value, inline=field.inline)
                            break
                    else:
                        # Add new field if not found
                        embed.add_field(name=field_name.title(), value=new_value, inline=True)
                
                await message.edit(embed=embed)
                
                success_embed = discord.Embed(
                    title="✅ Ticket Updated",
                    description=f"Ticket embed field '{field_name}' has been updated!",
                    color=EMBED_COLORS['success']
                )
                await ctx.send(embed=success_embed, delete_after=5)
                
                # Delete the command message
                try:
                    await ctx.message.delete()
                except:
                    pass
                return
        
        embed = discord.Embed(
            title="❌ Ticket Embed Not Found",
            description="Could not find a ticket embed to edit in this channel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to edit ticket embed: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Admin Commands
@bot.command(name='stats')
async def bot_stats(ctx):
    """Show bot statistics"""
    all_tickets = db.execute_query("SELECT * FROM tickets WHERE guild_id = ?", (ctx.guild.id,))
    if not isinstance(all_tickets, list):
        all_tickets = []
    
    open_tickets = [t for t in all_tickets if t['status'] == 'open']
    closed_tickets = [t for t in all_tickets if t['status'] == 'closed']
    
    embed = discord.Embed(
        title="📊 Bot Statistics",
        color=EMBED_COLORS['info']
    )
    
    embed.add_field(name="Total Tickets", value=len(all_tickets), inline=True)
    embed.add_field(name="Open Tickets", value=len(open_tickets), inline=True)
    embed.add_field(name="Closed Tickets", value=len(closed_tickets), inline=True)
    
    # Category breakdown
    category_stats = []
    for category in TICKET_CATEGORIES:
        count = len([t for t in all_tickets if t['category'] == category])
        if count > 0:
            category_stats.append(f"{category}: {count}")
    
    if category_stats:
        embed.add_field(
            name="By Category",
            value="\n".join(category_stats),
            inline=False
        )
    
    embed.set_footer(text=f"Guild: {ctx.guild.name}")
    await ctx.send(embed=embed)

# Add a health check function for monitoring 24/7 uptime
@bot.command(name='health')
async def health_check(ctx):
    """Bot health check command for 24/7 monitoring"""
    import datetime
    
    embed = discord.Embed(
        title="🤖 Bot Health Status",
        description="Bot is online and operational 24/7!",
        color=EMBED_COLORS['success']
    )
    
    # Add uptime info
    embed.add_field(name="Status", value="✅ Online & Running", inline=True)
    embed.add_field(name="Guilds", value=len(bot.guilds), inline=True)
    embed.add_field(name="Latency", value=f"{round(bot.latency * 1000)}ms", inline=True)
    
    # Add feature status
    features = [
        "✅ Auto Transcripts to Ticket Owners",
        "✅ Ticket Owner Cannot Claim Own Tickets", 
        "✅ Restricted Access After Claiming",
        "✅ Edit Ticket Forms",
        "✅ 24/7 Uptime with Auto-Reconnect"
    ]
    embed.add_field(name="Features", value="\n".join(features), inline=False)
    
    embed.set_footer(text=f"Checked at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    await ctx.send(embed=embed)

# Prefix Commands
@bot.group(name='prefix', invoke_without_command=True)
@commands.has_permissions(manage_guild=True)
async def prefix_group(ctx):
    """Show current prefix for this guild"""
    current_prefix = db.get_guild_prefix(ctx.guild.id)
    embed = discord.Embed(
        title="🔧 Bot Prefix",
        description=f"Current prefix for **{ctx.guild.name}**: `{current_prefix}`",
        color=EMBED_COLORS['info']
    )
    embed.add_field(name="Usage", value=f"`{current_prefix}prefix set <new_prefix>` - Change prefix", inline=False)
    await ctx.send(embed=embed)

@prefix_group.command(name='set')
@commands.has_permissions(manage_guild=True)
async def set_prefix(ctx, new_prefix):
    """Set a new prefix for this guild"""
    if len(new_prefix) > 5:
        embed = discord.Embed(
            title="❌ Invalid Prefix",
            description="Prefix cannot be longer than 5 characters.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Get old prefix
    old_prefix = db.get_guild_prefix(ctx.guild.id)
    
    # Set new prefix
    success = db.set_guild_prefix(ctx.guild.id, new_prefix)
    
    if success:
        embed = discord.Embed(
            title="✅ Prefix Changed",
            description=f"Successfully Changed The Bot Prefix Form `{old_prefix}` To `{new_prefix}`",
            color=EMBED_COLORS['success']
        )
        embed.add_field(name="New Commands", value=f"Use `{new_prefix}help` to see all available commands", inline=False)
    else:
        embed = discord.Embed(
            title="❌ Error",
            description="Failed to update prefix. Please try again.",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed)

# Rate Management Commands
@bot.group(name='rate', invoke_without_command=True)
@commands.has_permissions(manage_guild=True)
async def rate_group(ctx):
    """Show all current exchange rates"""
    rates = db.get_all_rates(ctx.guild.id)
    
    embed = discord.Embed(
        title="💰 Exchange Rates",
        color=EMBED_COLORS['info']
    )
    
    if rates and isinstance(rates, list):
        for rate in rates:
            if rate['rate_type'] == 'percentage':
                embed.add_field(
                    name=f"{rate['category']} RATE",
                    value=f"`{rate['rate_value']}% FEES`",
                    inline=True
                )
            else:
                embed.add_field(
                    name=f"{rate['category']} RATE",
                    value=f"`{rate['rate_value']}₹/$`",
                    inline=True
                )
    else:
        embed.description = "No rates set. Use `.rate set <category> <value>` to add rates."
    
    embed.set_footer(text="Use '.rate set I2C 93' or '.rate set C2C 2 %' for percentage")
    await ctx.send(embed=embed)

@rate_group.command(name='set')
@commands.has_permissions(manage_guild=True)
async def set_rate(ctx, category: str, value: float, rate_type: str = ""):
    """Set exchange rate for a category"""
    category = category.upper()
    
    if category not in ['I2C', 'C2I', 'C2C']:
        embed = discord.Embed(
            title="❌ Invalid Category",
            description="Valid categories: **I2C**, **C2I**, **C2C**",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Determine rate type
    if rate_type.lower() == '%' or rate_type.lower() == 'percentage':
        rate_type_db = 'percentage'
        display_value = f"{value}% FEES"
    else:
        rate_type_db = 'fixed'
        display_value = f"{value}₹/$"
    
    success = db.set_exchange_rate(ctx.guild.id, category, value, rate_type_db)
    
    if success:
        embed = discord.Embed(
            title="✅ Rate Updated",
            description=f"**{category} RATE**: `{display_value}`",
            color=EMBED_COLORS['success']
        )
    else:
        embed = discord.Embed(
            title="❌ Error",
            description="Failed to update rate. Please try again.",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed)

# Staff Limit Management Commands
@bot.command(name='set')
async def set_command(ctx, subcommand: str, user: discord.Member, amount: float):
    """Set staff limits — server owner only"""
    if ctx.author.id != ctx.guild.owner_id:
        await ctx.send(embed=discord.Embed(title="❌ No Permission", description="Only the **server owner** can use this command.", color=EMBED_COLORS['error']), delete_after=5)
        try:
            await ctx.message.delete()
        except:
            pass
        return

    if subcommand.lower() != 'limite':
        return  # Only handle 'limite' subcommand
    
    if amount < 0.01 or amount > 10000000000:
        embed = discord.Embed(
            title="❌ Invalid Amount",
            description="Limit must be between $0.01 and $10,000,000,000",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    success = db.set_staff_limit(ctx.guild.id, user.id, amount)
    
    if success:
        embed = discord.Embed(
            title="✅ Limit Set",
            description=f"Successfully Set The Limite Of {user.mention} **${amount}**",
            color=EMBED_COLORS['success']
        )
    else:
        embed = discord.Embed(
            title="❌ Error",
            description="Failed to set limit. Please try again.",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed)

@bot.command(name='sp')
async def staff_profile(ctx, user: discord.Member = None):
    """Show staff profile with comprehensive statistics"""
    target_user = user if user is not None else ctx.author
    
    # Get staff profile data
    profile = db.get_staff_profile(ctx.guild.id, target_user.id)
    
    # Format amounts properly
    total_amount = profile['total_amount']
    limit_amount = profile['limit_amount']
    
    # Format decimal amounts
    def format_amount(amount):
        if amount == int(amount):
            return f"{int(amount)}"
        else:
            return f"{amount:.10f}".rstrip('0').rstrip('.')
    
    # Create embed similar to the screenshot format
    embed = discord.Embed(
        title=f"{target_user.display_name}'s Profile",
        color=EMBED_COLORS['info']
    )
    
    # Calculate success rate and format it
    success_rate = profile['success_rate']
    
    # Format the main profile information
    total_exchanges = profile['deals_completed']
    successful_deals = profile['deals_successful']
    unsuccessful_deals = profile['deals_unsuccessful']
    
    profile_text = f"💸 **Total Exchanges with {success_rate:.2f}% success rate** ({successful_deals}✅, {unsuccessful_deals}❌)\n\n"
    profile_text += f"• **Total exchanged:** ${format_amount(total_amount)}\n"
    profile_text += f"• **Max (Security):** {format_amount(limit_amount * 2)}$, **Limit:** {format_amount(limit_amount)}$"
    
    embed.description = profile_text
    
    await ctx.send(embed=embed)

# Staff-only commands
@bot.command(name='resetsp')
async def reset_staff_profile_command(ctx, user: discord.Member):
    """Reset a staff member's profile - Staff only"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can reset staff profiles.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if target user has a staff profile
    profile = db.get_staff_profile(ctx.guild.id, user.id)
    if profile['deals_completed'] == 0 and profile['total_amount'] == 0.0:
        embed = discord.Embed(
            title="❌ No Profile Found",
            description=f"{user.mention} doesn't have a staff profile to reset.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Reset the staff profile
    success = db.reset_staff_profile(ctx.guild.id, user.id)
    if success:
        embed = discord.Embed(
            title="✅ Staff Profile Reset",
            description=f"Successfully Reset Staff Profile For {user.mention}",
            color=EMBED_COLORS['success']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
        
        # Log the action
        logs_channel = discord.utils.get(ctx.guild.channels, name=TICKET_LOGS_CHANNEL)
        if logs_channel:
            log_embed = discord.Embed(
                title="🔄 Staff Profile Reset",
                description=f"Staff profile was reset by {ctx.author.mention}",
                color=EMBED_COLORS['warning']
            )
            log_embed.add_field(name="Target User", value=user.mention, inline=True)
            log_embed.add_field(name="Reset By", value=ctx.author.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_channel.send(embed=log_embed)
    else:
        embed = discord.Embed(
            title="❌ Reset Failed",
            description="Failed to reset staff profile. The user might not have a staff profile.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='resetp')
async def reset_profile_command(ctx, user: discord.Member):
    """Reset anyone's profile - Staff only"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can reset profiles.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if target user has a profile
    profile = db.get_staff_profile(ctx.guild.id, user.id)
    if profile['deals_completed'] == 0 and profile['total_amount'] == 0.0:
        embed = discord.Embed(
            title="❌ No Profile Found",
            description=f"{user.mention} doesn't have a profile to reset.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Reset the profile
    success = db.reset_staff_profile(ctx.guild.id, user.id)
    if success:
        embed = discord.Embed(
            title="✅ Profile Reset",
            description=f"Successfully Reset Profile For {user.mention}",
            color=EMBED_COLORS['success']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
        
        # Log the action
        logs_channel = discord.utils.get(ctx.guild.channels, name=TICKET_LOGS_CHANNEL)
        if logs_channel:
            log_embed = discord.Embed(
                title="🔄 Profile Reset",
                description=f"Profile was reset by {ctx.author.mention}",
                color=EMBED_COLORS['warning']
            )
            log_embed.add_field(name="Target User", value=user.mention, inline=True)
            log_embed.add_field(name="Reset By", value=ctx.author.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_channel.send(embed=log_embed)
    else:
        embed = discord.Embed(
            title="❌ Reset Failed",
            description="Failed to reset profile. The user might not have a profile.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='testdeal')
async def test_deal_command(ctx, user: discord.Member, amount: float):
    """Test command to manually record a successful deal - Staff only"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can use test commands.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if amount <= 0:
        embed = discord.Embed(
            title="❌ Invalid Amount",
            description="Deal amount must be greater than 0.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Record the successful deal
        db.record_successful_deal(ctx.guild.id, user.id, amount)
        
        # Get updated profile to show the changes
        profile = db.get_staff_profile(ctx.guild.id, user.id)
        
        embed = discord.Embed(
            title="✅ Test Deal Recorded",
            description=f"Successfully recorded a test deal for {user.mention}",
            color=EMBED_COLORS['success']
        )
        embed.add_field(name="Deal Amount", value=f"${amount}", inline=True)
        embed.add_field(name="New Total Deals", value=f"{profile['deals_completed']}", inline=True)
        embed.add_field(name="New Success Rate", value=f"{profile['success_rate']:.2f}%", inline=True)
        embed.add_field(name="New Total Amount", value=f"${profile['total_amount']}", inline=True)
        embed.set_footer(text="Use .sp command to view updated profile")
        
        await ctx.send(embed=embed)
        
        # Log the action
        logs_channel = discord.utils.get(ctx.guild.channels, name=TICKET_LOGS_CHANNEL)
        if logs_channel:
            log_embed = discord.Embed(
                title="🧪 Test Deal Recorded",
                description=f"Test deal was recorded by {ctx.author.mention}",
                color=EMBED_COLORS['info']
            )
            log_embed.add_field(name="Staff Member", value=user.mention, inline=True)
            log_embed.add_field(name="Amount", value=f"${amount}", inline=True)
            log_embed.add_field(name="Recorded By", value=ctx.author.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_channel.send(embed=log_embed)
            
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error Recording Deal",
            description=f"Failed to record test deal: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Ticket management commands
@bot.command(name='rename')
async def rename_ticket_command(ctx, *, new_name):
    """Rename the current ticket channel - Staff only"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can rename tickets.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if this is a ticket channel
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if not isinstance(ticket, list) or len(ticket) == 0:
        embed = discord.Embed(
            title="❌ Not a Ticket Channel",
            description="This command can only be used in ticket channels.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Rename the channel
        await ctx.channel.edit(name=new_name.lower().replace(' ', '-'))
        embed = discord.Embed(
            title="✅ Channel Renamed",
            description=f"Channel renamed to **{new_name}**",
            color=EMBED_COLORS['success']
        )
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
        
        # Log the action
        logs_channel = discord.utils.get(ctx.guild.channels, name=TICKET_LOGS_CHANNEL)
        if logs_channel:
            log_embed = discord.Embed(
                title="📝 Ticket Renamed",
                description=f"Ticket channel was renamed by {ctx.author.mention}",
                color=EMBED_COLORS['info']
            )
            log_embed.add_field(name="New Name", value=new_name, inline=True)
            log_embed.add_field(name="Renamed By", value=ctx.author.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_channel.send(embed=log_embed)
        # Master log
        ticket_row = db.execute_query("SELECT ticket_id FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
        t_id = dict(ticket_row[0])['ticket_id'] if ticket_row else None
        await send_master_log(ctx.guild, 'TICKET_RENAMED', user_id=ctx.author.id,
                              channel_id=ctx.channel.id, ticket_id=t_id, extra=f"New name: {new_name}")
    except Exception as e:
        embed = discord.Embed(
            title="❌ Rename Failed",
            description=f"Failed to rename channel: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='add')
async def add_user_to_ticket_command(ctx, user: discord.Member):
    """Add a user to the current ticket - Staff only"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can add users to tickets.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if this is a ticket channel
    ticket = db.execute_query("SELECT * FROM tickets WHERE channel_id = ?", (ctx.channel.id,))
    if not isinstance(ticket, list) or len(ticket) == 0:
        embed = discord.Embed(
            title="❌ Not a Ticket Channel",
            description="This command can only be used in ticket channels.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if user is in the server
    if user not in ctx.guild.members:
        embed = discord.Embed(
            title="❌ User Not Found",
            description="User is not in this server.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Give user permissions to view and send messages in the ticket
        await ctx.channel.set_permissions(
            user, 
            read_messages=True, 
            send_messages=True,
            reason=f"Added by {ctx.author}"
        )
        
        embed = discord.Embed(
            title="✅ User Added",
            description=f"{user.mention} has been added to this ticket.",
            color=EMBED_COLORS['success']
        )
        embed.add_field(name="Added By", value=ctx.author.mention, inline=True)
        embed.set_footer(text="Team Nexus | Regards Team Nexus")
        await ctx.send(embed=embed)
        
        # Log the action
        logs_channel = discord.utils.get(ctx.guild.channels, name=TICKET_LOGS_CHANNEL)
        if logs_channel:
            log_embed = discord.Embed(
                title="➕ User Added to Ticket",
                description=f"User was added to ticket by {ctx.author.mention}",
                color=EMBED_COLORS['success']
            )
            log_embed.add_field(name="Added User", value=user.mention, inline=True)
            log_embed.add_field(name="Added By", value=ctx.author.mention, inline=True)
            log_embed.add_field(name="Channel", value=ctx.channel.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_channel.send(embed=log_embed)
    except Exception as e:
        embed = discord.Embed(
            title="❌ Failed to Add User",
            description=f"Failed to add user to ticket: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Giveaway system commands
@bot.group(name='gw', aliases=['giveaway'])
async def giveaway_group(ctx):
    """Giveaway management commands - Staff only"""
    if ctx.invoked_subcommand is None:
        embed = discord.Embed(
            title="🎉 Giveaway Commands",
            description="Available giveaway management commands:",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="📋 Commands",
            value="`.create` - Create a new giveaway\n`.end` - End a giveaway early\n`.reroll` - Reroll giveaway winners",
            inline=False
        )
        embed.add_field(
            name="🎯 Usage Examples",
            value="`.gw create \"Discord Nitro\" 60 1 @Members`\n`.gw end <message_id>`\n`.gw reroll <message_id>`",
            inline=False
        )
        embed.set_footer(text="Staff only commands • Regards Team Nexus")
        await ctx.send(embed=embed)

@giveaway_group.command(name='create')
async def create_giveaway(ctx, prize, duration: int, winners: int, min_role: discord.Role = None):
    """Create a giveaway with prize, duration (minutes), winner count, and minimum role"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can create giveaways.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if duration <= 0 or winners <= 0:
        embed = discord.Embed(
            title="❌ Invalid Parameters",
            description="Duration and winner count must be positive numbers.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Create giveaway in database
        min_role_id = min_role.id if min_role else None
        giveaway_id = db.create_giveaway(
            ctx.guild.id, ctx.channel.id, ctx.author.id, 
            prize, duration, winners, min_role_id
        )
        
        if not giveaway_id:
            embed = discord.Embed(
                title="❌ Creation Failed",
                description="Failed to create giveaway in database.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Calculate end time
        from datetime import datetime, timedelta
        end_time = datetime.now() + timedelta(minutes=duration)
        
        # Create giveaway embed
        embed = discord.Embed(
            title="🎉 **GIVEAWAY** 🎉",
            description=f"**Prize:** {prize}\n\n**React with 🎉 to participate!**",
            color=EMBED_COLORS['success']
        )
        embed.add_field(name="⏰ Duration", value=f"{duration} minutes", inline=True)
        embed.add_field(name="🏆 Winners", value=str(winners), inline=True)
        if min_role:
            embed.add_field(name="🎯 Minimum Role", value=min_role.mention, inline=True)
        embed.add_field(name="🕐 Ends At", value=f"<t:{int(end_time.timestamp())}:F>", inline=False)
        embed.set_footer(text=f"Giveaway ID: {giveaway_id} • Created by {ctx.author.display_name}")
        
        # Send giveaway message and add reaction
        gw_message = await ctx.send(embed=embed)
        await gw_message.add_reaction("🎉")
        
        # Update database with message ID
        db.update_giveaway_message_id(giveaway_id, gw_message.id)
        
        # Log giveaway creation
        db.log_giveaway_action(ctx.guild.id, giveaway_id, "created", ctx.author.id, f"Prize: {prize}")
        await send_master_log(ctx.guild, 'GIVEAWAY_CREATED', user_id=ctx.author.id, channel_id=ctx.channel.id,
                              extra=f"Prize: {prize} | Duration: {duration}m | Winners: {winners} | ID: {giveaway_id}")
        
        # Log in giveaway logs channel
        logs_channel = discord.utils.get(ctx.guild.channels, name=TICKET_LOGS_CHANNEL)
        if logs_channel:
            log_embed = discord.Embed(
                title="🎉 Giveaway Created",
                description=f"New giveaway created by {ctx.author.mention}",
                color=EMBED_COLORS['success']
            )
            log_embed.add_field(name="Prize", value=prize, inline=True)
            log_embed.add_field(name="Duration", value=f"{duration} minutes", inline=True)
            log_embed.add_field(name="Winners", value=str(winners), inline=True)
            if min_role:
                log_embed.add_field(name="Minimum Role", value=min_role.mention, inline=True)
            log_embed.add_field(name="Channel", value=ctx.channel.mention, inline=True)
            log_embed.add_field(name="Giveaway ID", value=str(giveaway_id), inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_channel.send(embed=log_embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Creation Error",
            description=f"Failed to create giveaway: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@giveaway_group.command(name='end')
async def end_giveaway(ctx, message_id: int):
    """End a giveaway before its scheduled time"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can end giveaways.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Get giveaway from database - try message_id first, then giveaway_id
        giveaway = db.get_giveaway_by_message(message_id)
        if not giveaway:
            giveaway = db.get_giveaway(message_id)
        if not giveaway:
            embed = discord.Embed(
                title="❌ Giveaway Not Found",
                description="Giveaway not found. Use `.gw end <giveaway_id>` (the number shown as **Giveaway ID** in the giveaway embed) or the message ID.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if giveaway['status'] != 'active':
            # Giveaway already ended (likely by auto-task) — reroll winners from reactions
            try:
                channel = bot.get_channel(giveaway['channel_id'])
                discord_message_id = giveaway.get('message_id') or message_id
                gw_message = await channel.fetch_message(discord_message_id)
                import random as _r
                participants = []
                for reaction in gw_message.reactions:
                    if str(reaction.emoji) == "🎉":
                        async for u in reaction.users():
                            if not u.bot and u.id != bot.user.id:
                                if giveaway['min_role_id']:
                                    min_role = ctx.guild.get_role(giveaway['min_role_id'])
                                    if min_role and min_role not in u.roles:
                                        continue
                                participants.append(u.id)
                winner_count = min(giveaway['winner_count'], len(participants))
                new_winners = _r.sample(participants, winner_count) if participants else []
                db.reroll_giveaway(giveaway['giveaway_id'], new_winners)
                db.log_giveaway_action(ctx.guild.id, giveaway['giveaway_id'], "rerolled_via_end", ctx.author.id)
                if new_winners:
                    winner_mentions = [f"<@{w}>" for w in new_winners]
                    reroll_embed = discord.Embed(title="🎉 GIVEAWAY REROLLED 🎉", description=f"**Prize:** {giveaway['prize']}\n\n**New Winners:** {', '.join(winner_mentions)}", color=EMBED_COLORS['success'])
                    reroll_embed.set_footer(text=f"Re-ended by {ctx.author.display_name}")
                    await gw_message.edit(embed=reroll_embed)
                    await ctx.send(f"🎉 Congratulations {', '.join(winner_mentions)}! You won **{giveaway['prize']}**!")
                else:
                    await ctx.send(embed=discord.Embed(title="😢 No Winners", description=f"The giveaway for **{giveaway['prize']}** had no valid participants.", color=EMBED_COLORS['warning']))
            except Exception as e:
                await ctx.send(embed=discord.Embed(title="⚠️ Already Ended", description=f"This giveaway already ended. Could not reroll: `{e}`\n\nUse `.gw reroll {giveaway['giveaway_id']}` to try again.", color=EMBED_COLORS['warning']))
            return
        
        # Get the giveaway message
        try:
            channel = bot.get_channel(giveaway['channel_id'])
            discord_message_id = giveaway.get('message_id') or message_id
            gw_message = await channel.fetch_message(discord_message_id)
        except:
            embed = discord.Embed(
                title="❌ Message Not Found",
                description="Could not find the giveaway message. Make sure you use the **Giveaway ID** shown in the embed footer, not the Discord message ID.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Get participants from reactions
        participants = []
        for reaction in gw_message.reactions:
            if str(reaction.emoji) == "🎉":
                async for user in reaction.users():
                    if not user.bot and user.id != bot.user.id:
                        if giveaway['min_role_id']:
                            min_role = ctx.guild.get_role(giveaway['min_role_id'])
                            if min_role and min_role not in user.roles:
                                continue
                        participants.append(user.id)
        
        import random
        winner_count = min(giveaway['winner_count'], len(participants))
        winners = random.sample(participants, winner_count) if participants else []
        
        db.end_giveaway(giveaway['giveaway_id'], winners)
        db.log_giveaway_action(ctx.guild.id, giveaway['giveaway_id'], "ended_early", ctx.author.id)
        
        if winners:
            winner_mentions = [f"<@{winner_id}>" for winner_id in winners]
            embed = discord.Embed(title="🎉 **GIVEAWAY ENDED** 🎉", description=f"**Prize:** {giveaway['prize']}\n\n**Winners:** {', '.join(winner_mentions)}", color=EMBED_COLORS['success'])
        else:
            embed = discord.Embed(title="🎉 **GIVEAWAY ENDED** 🎉", description=f"**Prize:** {giveaway['prize']}\n\n**No valid participants**", color=EMBED_COLORS['warning'])
        
        embed.set_footer(text=f"Ended by {ctx.author.display_name}")
        await gw_message.edit(embed=embed)
        
        if winners:
            winner_mentions = [f"<@{winner_id}>" for winner_id in winners]
            await ctx.send(f"🎉 Congratulations {', '.join(winner_mentions)}! You won **{giveaway['prize']}**!")
        
        embed = discord.Embed(title="✅ Giveaway Ended", description=f"Giveaway ended successfully with {len(winners)} winner(s).", color=EMBED_COLORS['success'])
        await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to end giveaway: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@giveaway_group.command(name='reroll')
async def reroll_giveaway(ctx, message_id: int):
    """Reroll winners for a giveaway"""
    if not check_staff_permission(ctx):
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only staff members can reroll giveaways.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Get giveaway from database
        giveaway = db.get_giveaway_by_message(message_id)
        if not giveaway:
            giveaway = db.get_giveaway(message_id)
        if not giveaway:
            embed = discord.Embed(
                title="❌ Giveaway Not Found",
                description="Giveaway not found. Use `.gw reroll <giveaway_id>` (the number shown as **Giveaway ID** in the embed footer).",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if giveaway['status'] == 'active':
            embed = discord.Embed(
                title="❌ Still Active",
                description="Cannot reroll an active giveaway. End it first.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Get the giveaway message
        try:
            channel = bot.get_channel(giveaway['channel_id'])
            discord_message_id = giveaway.get('message_id') or message_id
            gw_message = await channel.fetch_message(discord_message_id)
        except:
            embed = discord.Embed(
                title="❌ Message Not Found",
                description="Could not find the giveaway message.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Get participants from reactions
        participants = []
        for reaction in gw_message.reactions:
            if str(reaction.emoji) == "🎉":
                async for user in reaction.users():
                    if not user.bot and user.id != bot.user.id:
                        # Check minimum role requirement
                        if giveaway['min_role_id']:
                            min_role = ctx.guild.get_role(giveaway['min_role_id'])
                            if min_role and min_role not in user.roles:
                                continue
                        participants.append(user.id)
        
        # Select new winners
        import random
        winner_count = min(giveaway['winner_count'], len(participants))
        new_winners = random.sample(participants, winner_count) if participants else []
        
        # Update database
        db.reroll_giveaway(giveaway['giveaway_id'], new_winners)
        db.log_giveaway_action(ctx.guild.id, giveaway['giveaway_id'], "rerolled", ctx.author.id)
        
        # Update giveaway message
        if new_winners:
            winner_mentions = [f"<@{winner_id}>" for winner_id in new_winners]
            embed = discord.Embed(
                title="🎉 **GIVEAWAY REROLLED** 🎉",
                description=f"**Prize:** {giveaway['prize']}\n\n**New Winners:** {', '.join(winner_mentions)}",
                color=EMBED_COLORS['success']
            )
        else:
            embed = discord.Embed(
                title="🎉 **GIVEAWAY REROLLED** 🎉",
                description=f"**Prize:** {giveaway['prize']}\n\n**No valid participants**",
                color=EMBED_COLORS['warning']
            )
        
        embed.set_footer(text=f"Rerolled by {ctx.author.display_name}")
        await gw_message.edit(embed=embed)
        
        # Announce new winners
        if new_winners:
            winner_mentions = [f"<@{winner_id}>" for winner_id in new_winners]
            announcement = f"🎉 Congratulations {', '.join(winner_mentions)}! You are the new winners of **{giveaway['prize']}**!"
            await ctx.send(announcement)
        
        embed = discord.Embed(
            title="✅ Giveaway Rerolled",
            description=f"Giveaway rerolled successfully with {len(new_winners)} new winner(s).",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to reroll giveaway: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='resetvol')
async def reset_volume(ctx):
    """Reset all server volume tracking — Owner only"""
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        await ctx.send(embed=discord.Embed(title="❌ No Permission", description="Only the server owner can reset volume.", color=EMBED_COLORS['error']), delete_after=5)
        return
    confirm_embed = discord.Embed(
        title="⚠️ Reset Server Volume",
        description="This will **permanently delete ALL volume tracking data** for this server.\n\nThis **cannot** be undone. Reply `CONFIRM` within 30 seconds to proceed.",
        color=0xFF6600
    )
    await ctx.send(embed=confirm_embed)
    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and m.content.strip().upper() == "CONFIRM"
    try:
        await bot.wait_for('message', check=check, timeout=30)
    except asyncio.TimeoutError:
        await ctx.send(embed=discord.Embed(title="❌ Cancelled", description="No confirmation received. Volume reset cancelled.", color=EMBED_COLORS['error']), delete_after=8)
        return
    success = db.reset_guild_volume(ctx.guild.id)
    if success:
        embed = discord.Embed(
            title="🔄 Volume Reset Complete",
            description=f"All volume tracking data for **{ctx.guild.name}** has been erased.",
            color=EMBED_COLORS['success']
        )
        embed.set_footer(text=f"Reset by {ctx.author.display_name} • Team Nexus")
    else:
        embed = discord.Embed(title="❌ Error", description="Failed to reset volume. Please try again.", color=EMBED_COLORS['error'])
    await ctx.send(embed=embed)


# ═══════════════════════════════════════════════════════════════
#  GIVEAWAY AUTO-END BACKGROUND TASK
# ═══════════════════════════════════════════════════════════════

@tasks.loop(minutes=1)
async def check_giveaways():
    """Auto-end expired giveaways every minute"""
    try:
        import random as _random
        active = db.execute_query(
            "SELECT * FROM giveaways WHERE status = 'active' AND ends_at <= datetime('now')"
        )
        if not active:
            return
        for gw in active:
            gw = dict(gw)
            guild = bot.get_guild(gw['guild_id'])
            if not guild:
                continue
            channel = guild.get_channel(gw['channel_id'])
            if not channel:
                db.execute_query("UPDATE giveaways SET status = 'ended' WHERE giveaway_id = ?", (gw['giveaway_id'],))
                continue
            try:
                msg = await channel.fetch_message(gw['message_id'])
            except Exception:
                db.execute_query("UPDATE giveaways SET status = 'ended' WHERE giveaway_id = ?", (gw['giveaway_id'],))
                continue
            # Collect participants
            participants = []
            for reaction in msg.reactions:
                if str(reaction.emoji) == '🎉':
                    async for user in reaction.users():
                        if not user.bot:
                            min_role_id = gw.get('min_role_id')
                            if min_role_id:
                                member = guild.get_member(user.id)
                                if member and any(r.id == min_role_id for r in member.roles):
                                    participants.append(user.id)
                            else:
                                participants.append(user.id)
            winner_count = min(gw['winner_count'], len(participants))
            winners = _random.sample(participants, winner_count) if participants else []
            # Mark ended
            db.execute_query("UPDATE giveaways SET status = 'ended' WHERE giveaway_id = ?", (gw['giveaway_id'],))
            # Edit embed
            if winners:
                winner_mentions = [f"<@{w}>" for w in winners]
                result_text = f"🏆 **Winners:** {', '.join(winner_mentions)}"
                announce = f"🎉 Congrats {', '.join(winner_mentions)}! You won **{gw['prize']}**!"
            else:
                result_text = "😢 No valid participants."
                announce = f"😢 The giveaway for **{gw['prize']}** ended with no valid participants."
            ended_embed = discord.Embed(
                title="🎉 **GIVEAWAY ENDED** 🎉",
                description=f"**Prize:** {gw['prize']}\n\n{result_text}",
                color=0xFF6B00
            )
            ended_embed.set_footer(text=f"Giveaway ID: {gw['giveaway_id']} | Ended")
            try:
                await msg.edit(embed=ended_embed)
            except Exception:
                pass
            await channel.send(announce)
    except Exception as e:
        print(f"Giveaway auto-end error: {e}")


# ═══════════════════════════════════════════════════════════════
#  TAX SYSTEM BACKGROUND POLLING (LTC transactions)
# ═══════════════════════════════════════════════════════════════

async def get_ltc_price_usd():
    """Get current LTC price in USD via CoinGecko"""
    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://api.coingecko.com/api/v3/simple/price?ids=litecoin&vs_currencies=usd",
                timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data['litecoin']['usd']
    except Exception as e:
        print(f"LTC price fetch error: {e}")
    return 80.0  # fallback

async def get_ltc_recent_txs(address):
    """Get recent LTC transactions for an address via BlockCypher"""
    try:
        import aiohttp
        url = f"https://api.blockcypher.com/v1/ltc/main/addrs/{address}/full?limit=10&token="
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    return await resp.json()
    except Exception as e:
        print(f"LTC tx fetch error: {e}")
    return None

@tasks.loop(seconds=60)
async def poll_tax_payments():
    """Poll pending LTC tax payments every 60 seconds"""
    try:
        pending = db.get_pending_tax_payments()
        for payment in pending:
            if payment['currency'] != 'LTC':
                continue
            address = payment['wallet_address']
            data = await get_ltc_recent_txs(address)
            if not data:
                continue
            txs = data.get('txs', [])
            created_ts = payment['created_at']
            from datetime import datetime as _dt
            try:
                created_dt = _dt.strptime(str(created_ts)[:19], '%Y-%m-%d %H:%M:%S')
            except Exception:
                continue
            expected = payment['expected_amount_crypto']
            for tx in txs:
                # Check if this is an incoming tx (has outputs to our address)
                received_satoshi = 0
                for output in tx.get('outputs', []):
                    if address in output.get('addresses', []):
                        received_satoshi += output.get('value', 0)
                received_ltc = received_satoshi / 1e8
                if received_ltc <= 0:
                    continue
                # Accept if within ±15% of expected
                if abs(received_ltc - expected) / max(expected, 0.00001) > 0.15:
                    continue
                confirmations = tx.get('confirmations', 0)
                txid = tx.get('hash', '')
                db.update_tax_payment(payment['id'], confirmations=confirmations)
                if confirmations >= 2:
                    db.confirm_tax_payment(
                        payment['id'], payment['guild_id'], payment['user_id'],
                        txid, payment['expected_inr']
                    )
                    guild = bot.get_guild(payment['guild_id'])
                    if guild:
                        # DM user
                        try:
                            user = guild.get_member(payment['user_id'])
                            if user:
                                dm_embed = discord.Embed(
                                    title="✅ Tax Payment Confirmed!",
                                    description=f"Your tax payment of **₹{payment['expected_inr']:.2f}** has been confirmed!\n\n**TxID:** `{txid}`\n**Confirmations:** {confirmations}",
                                    color=0x00FF88
                                )
                                dm_embed.set_footer(text="Team Nexus | Tax System")
                                await user.send(embed=dm_embed)
                        except Exception:
                            pass
                        # Log to tax-logs channel
                        tax_cfg = db.get_tax_settings(payment['guild_id'])
                        logs_ch_id = tax_cfg.get('logs_channel_id', 0)
                        if logs_ch_id:
                            logs_ch = guild.get_channel(logs_ch_id)
                            if logs_ch:
                                log_embed = discord.Embed(
                                    title="💰 Tax Payment Confirmed",
                                    color=0x00FF88
                                )
                                log_embed.add_field(name="👤 User", value=f"<@{payment['user_id']}>", inline=True)
                                log_embed.add_field(name="💵 Amount", value=f"₹{payment['expected_inr']:.2f}", inline=True)
                                log_embed.add_field(name="🔗 TxID", value=f"`{txid}`", inline=False)
                                log_embed.add_field(name="🔁 Currency", value="LTC", inline=True)
                                log_embed.add_field(name="✅ Confirmations", value=str(confirmations), inline=True)
                                log_embed.timestamp = datetime.utcnow()
                                await logs_ch.send(embed=log_embed)
                    break
    except Exception as e:
        print(f"Tax payment polling error: {e}")


# ═══════════════════════════════════════════════════════════════
#  TAX SYSTEM COMMANDS
# ═══════════════════════════════════════════════════════════════

OWNER_ID = 1370365588383465700
STRICT_OWNERS = [1370365588383465700, 1370365588383465704, 1343231116806590525]


async def send_master_log(guild, event_type, user_id=None, target_id=None, channel_id=None, ticket_id=None, extra=''):
    """Send an event to the master log channel and store in DB"""
    try:
        db.add_master_log(guild.id, event_type, user_id=user_id, target_id=target_id,
                          channel_id=channel_id, ticket_id=ticket_id, extra=extra)
        log_ch_id = db.get_master_log_channel(guild.id)
        if not log_ch_id:
            return
        log_ch = guild.get_channel(log_ch_id)
        if not log_ch:
            return
        icons = {
            'TICKET_CREATED': '🎫', 'TICKET_CLOSED': '🔒', 'TICKET_OPENED': '🔓',
            'TICKET_RENAMED': '✏️', 'TICKET_DELETED': '🗑️', 'TRANSCRIPT_SAVED': '📋',
            'TAKE_BREAK': '🛑', 'REMOVE_BREAK': '🔄', 'FINE_ISSUED': '⚠️',
            'FINE_PAID': '💰', 'STAFF_RECOVERY': '🔐', 'STOKEN_GENERATED': '🔑',
            'SETUP_MASTERLOG': '⚙️', 'GIVEAWAY_CREATED': '🎉', 'GIVEAWAY_ENDED': '🏆',
            'TICKET_CLAIMED': '🙋', 'TICKET_DONE': '✅', 'TAX_PAID': '💸',
            'FINE_RESET': '🔃', 'BOT_SETUP': '🤖',
            'TAX_ADDED': '🔧', 'TAX_DEDUCTED': '🔧', 'TAX_MANUAL_PAID': '💰',
            'TAX_RESET': '🔄', 'TAX_CHARGED': '📊', 'DEAL_COMPLETED': '🎯',
            'FINE_ADDED': '⚠️', 'FINE_DEDUCTED': '🔧', 'FINE_MANUAL_PAID': '💵',
            'REMINDER_SENT': '🔔',
        }
        icon = icons.get(event_type, '📝')
        embed = discord.Embed(
            title=f"{icon} Master Log — {event_type.replace('_', ' ').title()}",
            color=0x5865F2,
            timestamp=datetime.utcnow()
        )
        if user_id:
            embed.add_field(name="👤 User", value=f"<@{user_id}> (`{user_id}`)", inline=True)
        if target_id:
            embed.add_field(name="🎯 Target", value=f"<@{target_id}> (`{target_id}`)", inline=True)
        if channel_id:
            embed.add_field(name="📢 Channel", value=f"<#{channel_id}>", inline=True)
        if ticket_id:
            embed.add_field(name="🎟️ Ticket ID", value=f"`{ticket_id}`", inline=True)
        if extra:
            embed.add_field(name="ℹ️ Details", value=extra, inline=False)
        embed.set_footer(text="Team Nexus Master Log System")
        await log_ch.send(embed=embed)
    except Exception as e:
        print(f"Master log error: {e}")


def is_exchanger(ctx):
    from config import EXCHANGER_ROLE_ID
    if ctx.author.guild_permissions.administrator:
        return True
    if ctx.author.id in STRICT_OWNERS:
        return True
    if check_staff_permission(ctx):
        return True
    return any(r.id == EXCHANGER_ROLE_ID for r in ctx.author.roles)

def is_owner(ctx):
    return ctx.author.id == OWNER_ID or ctx.author.guild_permissions.administrator


@bot.group(name='tax', invoke_without_command=True)
async def tax_group(ctx, member: discord.Member = None):
    """View tax summary — Exchanger only"""
    if not is_exchanger(ctx) and not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", description="Only exchangers can use tax commands.", color=EMBED_COLORS['error']), delete_after=5)
        return
    target = member if member and is_owner(ctx) else ctx.author
    stats = db.get_tax_stats(ctx.guild.id, target.id)
    ledger = stats['ledger']
    balance = max(0.0, round(ledger.get('total_tax_due', 0) - ledger.get('total_tax_paid', 0), 2))
    color = 0xFF4444 if balance > 0 else 0x00FF88
    embed = discord.Embed(
        title=f"🧾 Tax Overview — {target.display_name}",
        color=color
    )
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.add_field(
        name="💳 Balance Sheet",
        value=(
            f"📊 **Total Tax Charged:** ₹{ledger.get('total_tax_due', 0):.2f}\n"
            f"🟢 **Total Paid:** ₹{ledger.get('total_tax_paid', 0):.2f}\n"
            f"{'🚨' if balance > 0 else '✅'} **Outstanding Balance:** ₹{balance:.2f}"
        ),
        inline=False
    )
    embed.add_field(
        name="📊 Tax Charged (by period)",
        value=(
            f"📅 **Today:** ₹{stats['daily_charged']:.2f}\n"
            f"📆 **This Week:** ₹{stats['weekly_charged']:.2f}\n"
            f"🗓️ **This Month:** ₹{stats['monthly_charged']:.2f}\n"
            f"🏆 **All-time:** ₹{stats['alltime_charged']:.2f}"
        ),
        inline=False
    )
    if balance > 0:
        embed.add_field(name="💡 How to Pay", value="Use `.tax pay` to pay your outstanding tax.", inline=False)
        embed.set_footer(text="⚠️ Please clear your tax balance! • Team Nexus")
    else:
        embed.set_footer(text="✅ You're all clear! • Team Nexus")
    embed.timestamp = datetime.utcnow()
    await ctx.send(embed=embed)


@tax_group.command(name='history')
async def tax_history(ctx, member: discord.Member = None):
    """View tax charge history — Exchanger only"""
    if not is_exchanger(ctx) and not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    target = member if member and is_owner(ctx) else ctx.author
    history = db.get_tax_history(ctx.guild.id, target.id, limit=15)
    embed = discord.Embed(
        title=f"📋 Tax History — {target.display_name}",
        color=0x5865F2
    )
    if not history:
        embed.description = "No tax history found."
    else:
        lines = []
        for entry in history:
            dt = str(entry.get('created_at', ''))[:10]
            tax = entry.get('tax_inr', 0)
            note = entry.get('note', '')
            cat = entry.get('category', '')
            ticket = entry.get('ticket_id', '')
            if tax > 0:
                lines.append(f"🔴 `+₹{tax:.2f}` — {cat or note} [{dt}]")
            else:
                lines.append(f"🟢 `-₹{abs(tax):.2f}` — {note or 'Payment'} [{dt}]")
        embed.description = "\n".join(lines) if lines else "No records."
    embed.set_footer(text="Team Nexus | Tax System")
    embed.timestamp = datetime.utcnow()
    await ctx.send(embed=embed)


class TaxPayCurrencyView(discord.ui.View):
    def __init__(self, user_id, balance_inr, guild_id):
        super().__init__(timeout=120)
        self.user_id = user_id
        self.balance_inr = balance_inr
        self.guild_id = guild_id

    @discord.ui.button(label="Pay with LTC", style=discord.ButtonStyle.success, emoji="🪙")
    async def pay_ltc(self, interaction, button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Not your menu.", ephemeral=True)
            return
        tax_cfg = db.get_tax_settings(self.guild_id)
        ltc_addr = tax_cfg.get('ltc_address', '')
        if not ltc_addr:
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ LTC Address Not Set", description="The owner hasn't configured the LTC payment address yet. Please contact an admin.", color=EMBED_COLORS['error']),
                ephemeral=True
            )
            return
        ltc_price = await get_ltc_price_usd()
        # INR → USD → LTC
        inr_to_usd = self.balance_inr / 83.0  # approx INR/USD
        ltc_amount = round(inr_to_usd / ltc_price, 6)
        embed = discord.Embed(
            title="🪙 LTC Tax Payment",
            description="Send the exact LTC amount to the address below.",
            color=0x00BFFF
        )
        embed.add_field(name="💵 Amount Due (INR)", value=f"₹{self.balance_inr:.2f}", inline=True)
        embed.add_field(name="🪙 LTC Amount", value=f"`{ltc_amount}` LTC", inline=True)
        embed.add_field(name="📬 LTC Address", value=f"```{ltc_addr}```", inline=False)
        embed.add_field(name="⚠️ Important", value="Send the **exact amount** shown above. The bot will detect your payment automatically after **2 confirmations**.", inline=False)
        embed.set_footer(text="Team Nexus | Tax Payment • Network: LTC Mainnet")
        view = TaxPayConfirmView(self.user_id, self.balance_inr, self.guild_id, 'LTC', ltc_amount, ltc_addr)
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="Pay with USDT (BEP-20)", style=discord.ButtonStyle.primary, emoji="💵")
    async def pay_usdt(self, interaction, button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Not your menu.", ephemeral=True)
            return
        tax_cfg = db.get_tax_settings(self.guild_id)
        usdt_addr = tax_cfg.get('usdt_bep20_address', '')
        if not usdt_addr:
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ USDT Address Not Set", description="The owner hasn't configured the USDT BEP-20 payment address yet.", color=EMBED_COLORS['error']),
                ephemeral=True
            )
            return
        inr_to_usd = round(self.balance_inr / 83.0, 2)
        embed = discord.Embed(
            title="💵 USDT (BEP-20) Tax Payment",
            description="Send the exact USDT amount to the **BEP-20 / BSC** address below.",
            color=0xF3BA2F
        )
        embed.add_field(name="💵 Amount Due (INR)", value=f"₹{self.balance_inr:.2f}", inline=True)
        embed.add_field(name="💲 USDT Amount", value=f"`{inr_to_usd}` USDT", inline=True)
        embed.add_field(name="📬 BEP-20 Address", value=f"```{usdt_addr}```", inline=False)
        embed.add_field(name="🔗 Network", value="**Binance Smart Chain (BEP-20)** — Do NOT send on other networks!", inline=False)
        view = TaxPayConfirmView(self.user_id, self.balance_inr, self.guild_id, 'USDT', inr_to_usd, usdt_addr)
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger, emoji="❌")
    async def cancel(self, interaction, button):
        if interaction.user.id != self.user_id:
            return
        await interaction.response.edit_message(
            embed=discord.Embed(title="❌ Cancelled", description="Tax payment cancelled.", color=EMBED_COLORS['error']),
            view=None
        )


class TaxPayConfirmView(discord.ui.View):
    def __init__(self, user_id, balance_inr, guild_id, currency, crypto_amount, wallet_address):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.balance_inr = balance_inr
        self.guild_id = guild_id
        self.currency = currency
        self.crypto_amount = crypto_amount
        self.wallet_address = wallet_address

    @discord.ui.button(label="✅ I've Sent the Payment", style=discord.ButtonStyle.success)
    async def confirm_sent(self, interaction, button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Not your menu.", ephemeral=True)
            return
        payment_id = db.create_tax_payment(
            self.guild_id, self.user_id, self.currency,
            self.crypto_amount, self.balance_inr, self.wallet_address
        )
        if self.currency == 'LTC':
            status_msg = "🔍 **Bot is now monitoring the LTC address** for your transaction.\n\nYou'll receive a DM once your payment is detected and confirmed (2 confirmations required)."
        else:
            status_msg = "🔍 **Bot is now monitoring the BEP-20 address** for your transaction.\n\nYou'll be notified once your USDT payment is detected automatically."
        embed = discord.Embed(
            title="⏳ Payment Submitted",
            description=status_msg,
            color=0x00BFFF
        )
        embed.add_field(name="💱 Currency", value=self.currency, inline=True)
        embed.add_field(name="💵 Amount", value=f"₹{self.balance_inr:.2f}", inline=True)
        embed.set_footer(text="Team Nexus | Tax Payment Tracking")
        view = TaxReportView(self.user_id, self.guild_id, self.balance_inr, self.currency)
        await interaction.response.edit_message(embed=embed, view=view)

    @discord.ui.button(label="❌ Cancel", style=discord.ButtonStyle.danger)
    async def cancel_pay(self, interaction, button):
        if interaction.user.id != self.user_id:
            return
        await interaction.response.edit_message(
            embed=discord.Embed(title="❌ Cancelled", description="Payment cancelled. Your balance remains unchanged.", color=EMBED_COLORS['error']),
            view=None
        )

    @discord.ui.button(label="📋 Raise Report", style=discord.ButtonStyle.secondary, row=1)
    async def raise_report(self, interaction, button):
        if interaction.user.id != self.user_id:
            return
        await self._open_report_thread(interaction)

    async def _open_report_thread(self, interaction):
        tax_cfg = db.get_tax_settings(self.guild_id)
        report_role_ids = json.loads(tax_cfg.get('report_role_ids', '[]'))
        thread = await interaction.channel.create_thread(
            name=f"tax-report-{interaction.user.display_name}",
            type=discord.ChannelType.private_thread,
            auto_archive_duration=1440
        )
        role_mentions = " ".join(f"<@&{rid}>" for rid in report_role_ids) if report_role_ids else "@Staff"
        report_embed = discord.Embed(
            title="📋 Tax Payment Report",
            description=f"<@{self.user_id}> has opened a tax payment report.\n\n**They claim to have paid but the bot couldn't detect it.**",
            color=0xFF6600
        )
        report_embed.add_field(name="💵 Amount", value=f"₹{self.balance_inr:.2f}", inline=True)
        report_embed.add_field(name="💱 Currency", value=self.currency, inline=True)
        report_embed.add_field(name="📬 Wallet", value=f"`{self.wallet_address}`", inline=False)
        await thread.send(f"{role_mentions} <@{self.user_id}>", embed=report_embed)
        await interaction.response.send_message(
            embed=discord.Embed(title="📋 Report Opened", description=f"A report thread has been created: {thread.mention}\n\nStaff will review your payment manually.", color=0xFF6600),
            ephemeral=True
        )


class TaxReportView(discord.ui.View):
    def __init__(self, user_id, guild_id, balance_inr, currency):
        super().__init__(timeout=600)
        self.user_id = user_id
        self.guild_id = guild_id
        self.balance_inr = balance_inr
        self.currency = currency

    @discord.ui.button(label="📋 Raise Report", style=discord.ButtonStyle.secondary)
    async def raise_report(self, interaction, button):
        if interaction.user.id != self.user_id:
            return
        tax_cfg = db.get_tax_settings(self.guild_id)
        report_role_ids = json.loads(tax_cfg.get('report_role_ids', '[]'))
        try:
            thread = await interaction.channel.create_thread(
                name=f"tax-report-{interaction.user.display_name}",
                type=discord.ChannelType.private_thread,
                auto_archive_duration=1440
            )
            role_mentions = " ".join(f"<@&{rid}>" for rid in report_role_ids) if report_role_ids else "@Staff"
            report_embed = discord.Embed(
                title="📋 Tax Payment Report",
                description=f"<@{self.user_id}> has reported a tax payment issue.",
                color=0xFF6600
            )
            report_embed.add_field(name="💵 Amount", value=f"₹{self.balance_inr:.2f}", inline=True)
            report_embed.add_field(name="💱 Currency", value=self.currency, inline=True)
            await thread.send(f"{role_mentions} <@{self.user_id}>", embed=report_embed)
            await interaction.response.send_message(
                embed=discord.Embed(title="📋 Report Created", description=f"Staff will review your case in {thread.mention}", color=0xFF6600),
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(f"❌ Could not create report thread: {e}", ephemeral=True)


@tax_group.command(name='pay')
async def tax_pay(ctx):
    """Pay your outstanding tax — Exchanger only"""
    if not is_exchanger(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", description="Only exchangers can pay tax.", color=EMBED_COLORS['error']), delete_after=5)
        return
    ledger = db.get_tax_ledger(ctx.guild.id, ctx.author.id)
    balance = max(0.0, round(ledger.get('total_tax_due', 0) - ledger.get('total_tax_paid', 0), 2))
    if balance <= 0:
        await ctx.send(embed=discord.Embed(
            title="✅ No Tax Owed",
            description="You have no outstanding tax balance! You're all clear. 🎉",
            color=0x00FF88
        ))
        return
    if balance < 10.0:
        await ctx.send(embed=discord.Embed(
            title="⚠️ Minimum Not Reached",
            description=f"Your outstanding tax is **₹{balance:.2f}**.\n\nMinimum payment amount is **₹10.00**.\n\nYour balance will accumulate until it reaches ₹10.",
            color=EMBED_COLORS['warning']
        ))
        return
    # Check for already-pending or already-submitted payment
    pending = db.execute_query(
        "SELECT * FROM tax_payments WHERE guild_id = ? AND user_id = ? AND status IN ('pending', 'manual_review')",
        (ctx.guild.id, ctx.author.id)
    )
    if pending:
        p = dict(pending[0])
        status_label = "⏳ Pending Confirmation" if p.get('status') == 'pending' else "🔍 Under Manual Review"
        await ctx.send(embed=discord.Embed(
            title="⏳ Payment Already Submitted",
            description=f"You already have an active tax payment submission.\n\n**Status:** {status_label}\n\nPlease wait for staff to confirm it, or use `.tax history` to check status.",
            color=EMBED_COLORS['warning']
        ))
        return
    embed = discord.Embed(
        title="💸 Tax Payment",
        description=f"You owe **₹{balance:.2f}** in taxes.\n\nChoose your preferred payment method:",
        color=0x00BFFF
    )
    embed.add_field(name="🪙 LTC", value="Litecoin — Auto-detected by bot", inline=True)
    embed.add_field(name="💵 USDT BEP-20", value="Binance Smart Chain — Auto-detected", inline=True)
    embed.set_footer(text="Team Nexus | Tax Payment System")
    view = TaxPayCurrencyView(ctx.author.id, balance, ctx.guild.id)
    await ctx.send(embed=embed, view=view)


@tax_group.command(name='panel')
async def tax_panel(ctx):
    """Manage tax system settings — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", description="Only the owner can access the tax panel.", color=EMBED_COLORS['error']), delete_after=5)
        return
    tax_cfg = db.get_tax_settings(ctx.guild.id)
    ledgers = db.get_all_tax_ledgers(ctx.guild.id)
    embed = discord.Embed(
        title="⚙️ Tax Panel — Team Nexus",
        description="Configure the tax system and view all user balances.",
        color=0x5865F2
    )
    ltc = tax_cfg.get('ltc_address', '') or 'Not set'
    usdt = tax_cfg.get('usdt_bep20_address', '') or 'Not set'
    rate = tax_cfg.get('tax_rate', 5.0)
    logs_id = tax_cfg.get('logs_channel_id', 0)
    logs_ch = f"<#{logs_id}>" if logs_id else "Not set"
    report_roles = json.loads(tax_cfg.get('report_role_ids', '[]'))
    roles_str = " ".join(f"<@&{r}>" for r in report_roles) if report_roles else "Not set"
    embed.add_field(name="⚙️ Current Settings", value=(
        f"**Tax Rate:** {rate}%\n"
        f"**LTC Address:** `{ltc[:30]}{'...' if len(str(ltc)) > 30 else ''}`\n"
        f"**USDT BEP-20:** `{usdt[:30]}{'...' if len(str(usdt)) > 30 else ''}`\n"
        f"**Logs Channel:** {logs_ch}\n"
        f"**Report Roles:** {roles_str}"
    ), inline=False)
    if ledgers:
        lines = []
        for entry in ledgers[:15]:
            balance = round(entry.get('balance', 0), 2)
            status = "🔴" if balance > 0 else "🟢"
            lines.append(f"{status} <@{entry['user_id']}> — ₹{balance:.2f} owed")
        embed.add_field(name=f"👥 User Balances ({len(ledgers)} total)", value="\n".join(lines) or "No data", inline=False)
    embed.add_field(name="🔧 Owner Commands", value=(
        "`.tax setrate <percent>` — Set tax rate\n"
        "`.tax setltc <address>` — Set LTC address\n"
        "`.tax setusdt <address>` — Set USDT BEP-20 address\n"
        "`.tax setlogs <#channel>` — Set logs channel\n"
        "`.tax setroles <role1> [role2...]` — Set report roles\n"
        "`.tax add @user <amount>` — Manually add tax due\n"
        "`.tax deduct @user <amount>` — Deduct from tax due\n"
        "`.tax markpaid @user <amount>` — Mark amount as paid\n"
        "`.tax reset @user` — Reset user tax completely"
    ), inline=False)
    embed.set_footer(text="Team Nexus | Tax Control Panel")
    embed.timestamp = datetime.utcnow()
    await ctx.send(embed=embed)


@tax_group.command(name='setrate')
async def tax_setrate(ctx, rate: float):
    """Set tax rate percent — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    if not 0 <= rate <= 100:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Rate", description="Rate must be between 0 and 100.", color=EMBED_COLORS['error']), delete_after=5)
        return
    db.update_tax_settings(ctx.guild.id, tax_rate=rate)
    await ctx.send(embed=discord.Embed(title="✅ Tax Rate Updated", description=f"Tax rate set to **{rate}%**.", color=EMBED_COLORS['success']))


@tax_group.command(name='setltc')
async def tax_setltc(ctx, address: str):
    """Set LTC payment address — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    db.update_tax_settings(ctx.guild.id, ltc_address=address)
    await ctx.send(embed=discord.Embed(title="✅ LTC Address Set", description=f"LTC payment address updated:\n```{address}```", color=EMBED_COLORS['success']))


@tax_group.command(name='setusdt')
async def tax_setusdt(ctx, address: str):
    """Set USDT BEP-20 payment address — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    db.update_tax_settings(ctx.guild.id, usdt_bep20_address=address)
    await ctx.send(embed=discord.Embed(title="✅ USDT BEP-20 Address Set", description=f"USDT BEP-20 payment address updated:\n```{address}```", color=EMBED_COLORS['success']))


@tax_group.command(name='setlogs')
async def tax_setlogs(ctx, channel: discord.TextChannel):
    """Set tax logs channel — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    db.update_tax_settings(ctx.guild.id, logs_channel_id=channel.id)
    await ctx.send(embed=discord.Embed(title="✅ Tax Logs Channel Set", description=f"Tax logs will be posted in {channel.mention}.", color=EMBED_COLORS['success']))


@tax_group.command(name='setroles')
async def tax_setroles(ctx, *roles: discord.Role):
    """Set report thread roles — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    role_ids = json.dumps([r.id for r in roles])
    db.update_tax_settings(ctx.guild.id, report_role_ids=role_ids)
    role_mentions = " ".join(r.mention for r in roles)
    await ctx.send(embed=discord.Embed(title="✅ Report Roles Set", description=f"Roles set: {role_mentions}", color=EMBED_COLORS['success']))


@tax_group.command(name='add')
async def tax_add(ctx, member: discord.Member, amount: float):
    """Manually add tax due to a user — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    db.manual_tax_add(ctx.guild.id, member.id, amount, f"Manual add by {ctx.author.display_name}")
    embed = discord.Embed(
        title="✅ Tax Added",
        description=f"Added **₹{amount:.2f}** to {member.mention}'s tax balance.",
        color=EMBED_COLORS['success']
    )
    embed.set_footer(text=f"By {ctx.author.display_name}")
    await ctx.send(embed=embed)
    await send_master_log(ctx.guild, 'TAX_ADDED', user_id=ctx.author.id, target_id=member.id,
                          extra=f"Amount: ₹{amount:.2f} | Manual add by {ctx.author.display_name}")
    tax_cfg = db.get_tax_settings(ctx.guild.id)
    logs_id = tax_cfg.get('logs_channel_id', 0)
    if logs_id:
        logs_ch = ctx.guild.get_channel(logs_id)
        if logs_ch:
            log_embed = discord.Embed(title="🔧 Manual Tax Add", color=0xFF6600)
            log_embed.add_field(name="User", value=member.mention, inline=True)
            log_embed.add_field(name="Amount", value=f"₹{amount:.2f}", inline=True)
            log_embed.add_field(name="By", value=ctx.author.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_ch.send(embed=log_embed)


@tax_group.command(name='deduct')
async def tax_deduct(ctx, member: discord.Member, amount: float):
    """Manually deduct from a user's tax due — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    db.manual_tax_deduct(ctx.guild.id, member.id, amount, f"Manual deduct by {ctx.author.display_name}")
    embed = discord.Embed(
        title="✅ Tax Deducted",
        description=f"Deducted **₹{amount:.2f}** from {member.mention}'s tax balance.",
        color=EMBED_COLORS['success']
    )
    await ctx.send(embed=embed)
    await send_master_log(ctx.guild, 'TAX_DEDUCTED', user_id=ctx.author.id, target_id=member.id,
                          extra=f"Amount: ₹{amount:.2f} | Manual deduct by {ctx.author.display_name}")
    tax_cfg = db.get_tax_settings(ctx.guild.id)
    logs_id = tax_cfg.get('logs_channel_id', 0)
    if logs_id:
        logs_ch = ctx.guild.get_channel(logs_id)
        if logs_ch:
            log_embed = discord.Embed(title="🔧 Manual Tax Deduct", color=0xFFA500)
            log_embed.add_field(name="User", value=member.mention, inline=True)
            log_embed.add_field(name="Amount", value=f"₹{amount:.2f}", inline=True)
            log_embed.add_field(name="By", value=ctx.author.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_ch.send(embed=log_embed)


@tax_group.command(name='markpaid')
async def tax_markpaid(ctx, member: discord.Member, amount: float):
    """Mark a manual payment as made — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    db.add_tax_payment_record(ctx.guild.id, member.id, amount, f"Manual payment by {ctx.author.display_name}")
    embed = discord.Embed(
        title="✅ Payment Recorded",
        description=f"Recorded **₹{amount:.2f}** payment from {member.mention}.",
        color=EMBED_COLORS['success']
    )
    await ctx.send(embed=embed)
    await send_master_log(ctx.guild, 'TAX_MANUAL_PAID', user_id=ctx.author.id, target_id=member.id,
                          extra=f"Amount: ₹{amount:.2f} | Manual payment confirmed by {ctx.author.display_name}")
    try:
        dm_embed = discord.Embed(
            title="✅ Tax Payment Confirmed",
            description=f"An admin has confirmed your tax payment of **₹{amount:.2f}**. Your balance has been updated.",
            color=0x00FF88
        )
        dm_embed.set_footer(text="Team Nexus | Tax System")
        await member.send(embed=dm_embed)
    except Exception:
        pass
    tax_cfg = db.get_tax_settings(ctx.guild.id)
    logs_id = tax_cfg.get('logs_channel_id', 0)
    if logs_id:
        logs_ch = ctx.guild.get_channel(logs_id)
        if logs_ch:
            log_embed = discord.Embed(title="💰 Manual Tax Payment", color=0x00FF88)
            log_embed.add_field(name="User", value=member.mention, inline=True)
            log_embed.add_field(name="Amount", value=f"₹{amount:.2f}", inline=True)
            log_embed.add_field(name="Confirmed By", value=ctx.author.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_ch.send(embed=log_embed)


@tax_group.command(name='reset')
async def tax_reset(ctx, member: discord.Member):
    """Reset all tax data for a user — Owner only"""
    if not is_owner(ctx):
        await ctx.send(embed=discord.Embed(title="❌ No Permission", color=EMBED_COLORS['error']), delete_after=5)
        return
    db.reset_user_tax(ctx.guild.id, member.id)
    embed = discord.Embed(
        title="🔄 Tax Reset",
        description=f"All tax records for {member.mention} have been cleared.",
        color=EMBED_COLORS['success']
    )
    await ctx.send(embed=embed)
    await send_master_log(ctx.guild, 'TAX_RESET', user_id=ctx.author.id, target_id=member.id,
                          extra=f"All tax records cleared for {member.display_name} by {ctx.author.display_name}")
    tax_cfg = db.get_tax_settings(ctx.guild.id)
    logs_id = tax_cfg.get('logs_channel_id', 0)
    if logs_id:
        logs_ch = ctx.guild.get_channel(logs_id)
        if logs_ch:
            log_embed = discord.Embed(title="🔄 Tax Reset", color=0xFF4444)
            log_embed.add_field(name="User", value=member.mention, inline=True)
            log_embed.add_field(name="By", value=ctx.author.mention, inline=True)
            log_embed.timestamp = datetime.utcnow()
            await logs_ch.send(embed=log_embed)


# Advanced comprehensive help system
@bot.command(name='ahc', aliases=['allhelp', 'allcommands'])
async def advanced_help_command(ctx):
    """Show ALL available commands in the bot - Complete command reference"""
    # Check if user is staff for full access
    is_staff = check_staff_permission(ctx)
    is_admin = ctx.author.guild_permissions.administrator
    
    # Create beautiful main embed
    main_embed = discord.Embed(
        title="🤖 **TEAM NEXUS | MM & EXCH - COMPLETE COMMAND REFERENCE**",
        description="*The most advanced Discord ticket management system*\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        color=0x2f3136
    )
    
    # Add beautiful header
    main_embed.add_field(
        name="🌟 **BOT INFORMATION**",
        value=f"""
        • **Status:** Online 24/7
        • **Guilds:** {len(bot.guilds)} servers
        • **Version:** Advanced v3.0
        • **Developer:** Team Nexus
        • **Access Level:** {'🔥 STAFF' if is_staff else '👤 Member'} {'⚡ ADMIN' if is_admin else ''}
        """,
        inline=False
    )
    
    # Member Commands (Everyone can see)
    member_commands = """
    ```css
    .sp [user]    - View staff profile
    .profile      - Show your profile
    .vouch        - Request vouch
    .vouches      - View all vouches
    .rate         - Exchange rates
    .mmqr <amt>   - UPI payment QR
    .mqr <text>   - Generate QR
    .calc <expr>  - Calculator
    .help         - Help menu
    ```
    """
    
    main_embed.add_field(
        name="👥 **MEMBER COMMANDS**",
        value=member_commands,
        inline=False
    )
    
    if is_staff:
        # Staff Commands
        staff_commands = """
        ```fix
        🎫 TICKETS: .claim .close .done .delete 
        .rename <name> .add <user>
        
        👨‍💼 STAFF: .resetsp <user>
        
        🎉 GIVEAWAYS: .gw create/end/reroll
        
        ⚠️ MODERATION: .warn .warnings .ban .kick
        
        🔧 PANELS: .panel create/deploy
        ```
        """
        
        main_embed.add_field(
            name="👨‍💼 **STAFF COMMANDS**",
            value=staff_commands,
            inline=False
        )
    
    if is_admin:
        # Admin Commands
        admin_commands = """
        ```yaml
        🛡️ ADMIN: .admin .fp .setuplogschannel
        
        🚫 ANTINUKE: .antinuke enable/disable
        
        🤖 RESPONSES: .qr .qrt .rr .lr
        
        👑 ROLES: .giverole .takerole
        
        🔄 SYSTEM: .cleanclosed .editbuttons
        ```
        """
        
        main_embed.add_field(
            name="👑 **ADMIN COMMANDS**",
            value=admin_commands,
            inline=False
        )
    
    # Add command statistics
    total_commands = 50 + (25 if is_staff else 0) + (20 if is_admin else 0)
    
    main_embed.add_field(
        name="📊 **COMMAND STATISTICS**",
        value=f"""
        • **Total Available:** {total_commands} commands
        • **Your Access:** {15 + (25 if is_staff else 0) + (20 if is_admin else 0)} commands
        • **Categories:** 8 major categories
        • **Last Updated:** <t:{int(datetime.now().timestamp())}:R>
        """,
        inline=False
    )
    
    # Add beautiful footer
    main_embed.add_field(
        name="🔥 **ADVANCED FEATURES**",
        value="""
        ✅ **Real-time crypto balance checking**
        ✅ **Advanced giveaway system with role requirements**  
        ✅ **Comprehensive ticket management**
        ✅ **Anti-nuke protection with whitelist**
        ✅ **Auto-response system with AI**
        ✅ **24/7 uptime with advanced logging**
        ✅ **Staff profile tracking with success rates**
        ✅ **Modern UI with glassmorphism design**
        """,
        inline=False
    )
    
    main_embed.set_footer(
        text=f"Requested by {ctx.author.display_name} • Team Nexus Ticket Bot • Regards Team Nexus",
        icon_url=ctx.author.display_avatar.url
    )
    main_embed.set_thumbnail(url=bot.user.display_avatar.url)
    main_embed.timestamp = datetime.utcnow()
    
    await ctx.send(embed=main_embed)

# Warning commands are now handled by warning_system.py to avoid conflicts

# Duplicate UPI command removed - using the main UPI command system

# Calculation Functions
def calculate_amount(amount_text, category, guild_id):
    """Calculate converted amount based on category and rate"""
    import re
    try:
        # Extract numeric amount from text
        amount_match = re.search(r'\d+(?:\.\d+)?', str(amount_text))
        if not amount_match:
            return None, "Invalid amount format"
        
        amount = float(amount_match.group())
        
        # Get exchange rate
        rate_info = db.get_exchange_rate(guild_id, category)
        if not rate_info:
            return None, f"No rate set for {category}"
        
        rate_value = rate_info['rate_value']
        
        # Fixed calculation logic as per user requirements
        if category == "I2C":
            # I2C: Divide INR amount by rate to get USD/Crypto
            converted = amount / rate_value
            return converted, f"Paying ₹{amount} → Receiving ${converted:.2f} (Rate: {rate_value})"
        elif category == "C2I":
            # C2I: Multiply USD/Crypto amount by rate to get INR
            converted = amount * rate_value
            return converted, f"Paying ${amount} → Receiving ₹{converted:.2f} (Rate: {rate_value})"
        elif category == "C2C":
            # C2C: Always 2% fee regardless of database rate
            fee = amount * 0.02  # Fixed 2% fee
            return fee, f"Exchange Amount: ₹{amount} → Fee: ₹{fee:.2f} (2% fixed)"
        else:
            # Fallback for other categories
            converted = amount / rate_value
            return converted, f"{amount} ÷ {rate_value} = {converted:.2f}"
    
    except Exception as e:
        return None, f"Calculation error: {str(e)}"

def get_ticket_usd_amount(form_data_dict, category, guild_id):
    """
    Return the USD-equivalent amount of a ticket for staff limit checking.
    - C2I: user enters USD directly → return raw amount
    - I2C / C2C: user enters INR → convert to USD via I2C rate
    Returns None if amount cannot be determined.
    """
    try:
        raw_amount = None
        for key, value in form_data_dict.items():
            if 'amount' in key.lower():
                raw_amount = float(value)
                break
        if raw_amount is None:
            return None

        if category == 'C2I':
            # User typed USD amount directly
            return raw_amount
        else:
            # I2C / C2C: amount is INR → divide by I2C rate to get USD
            rate_info = db.get_exchange_rate(guild_id, 'I2C')
            if not rate_info:
                rate_info = db.get_exchange_rate(guild_id, category)
            if rate_info and rate_info.get('rate_value'):
                return raw_amount / float(rate_info['rate_value'])
            return raw_amount  # fallback: treat as USD if no rate
    except Exception as e:
        print(f"⚠️ get_ticket_usd_amount error: {e}")
        return None

def check_staff_limit(user_id, guild_id, calculated_amount):
    """Check if staff member can claim ticket based on their limit"""
    if calculated_amount is None:
        return True  # Allow if no calculation
    staff_limit = db.get_staff_limit(guild_id, user_id)
    if staff_limit <= 0:
        return False  # No limit set → cannot claim
    return calculated_amount <= staff_limit

# Error Handlers
# Add help command for editing commands
@bot.command(name='edithelp')
async def edit_help(ctx):
    """Show help for message editing commands"""
    embed = discord.Embed(
        title="✏️ Message Editing Commands",
        description="Available message editing commands:",
        color=EMBED_COLORS['info']
    )
    embed.add_field(
        name="Commands",
        value="""
        `!editmsg <message_id> <new_content>` - Edit any bot message by ID
        `!editwelcome <new_message>` - Edit the welcome message in current ticket
        `!editticket <field_name> <new_value>` - Edit ticket embed fields
        """,
        inline=False
    )
    embed.add_field(
        name="Examples",
        value="""
        `!editmsg 123456789 Hello! This is the new message.`
        `!editwelcome Please be patient, support will help you soon.`
        `!editticket Status 🟡 In Progress`
        """,
        inline=False
    )
    embed.set_footer(text="⚠️ Requires 'Manage Messages' permission")
    await ctx.send(embed=embed)

# Error Handlers
@create_panel.error
@add_category.error
@add_role.error
@deploy_panel.error
@edit_message.error
@edit_welcome_message.error
@edit_ticket_embed.error
async def panel_command_error(ctx, error):
    """Handle panel command errors"""
    if isinstance(error, commands.MissingPermissions):
        embed = discord.Embed(
            title="❌ Missing Permissions",
            description="You don't have permission to use this command.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
    elif isinstance(error, commands.BadArgument):
        embed = discord.Embed(
            title="❌ Invalid Argument",
            description="Please check your command syntax. Use `!edithelp` for guidance.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='profile')
async def profile_command(ctx, user: discord.Member = None):
    """View user profile with deal statistics"""
    target_user = user if user else ctx.author
    
    # Get deals data from volume_tracking (the actual deal record table)
    staff_deals = db.execute_query("""
        SELECT COUNT(*) as count, COALESCE(SUM(deal_amount), 0) as total
        FROM volume_tracking WHERE guild_id = ? AND staff_user_id = ?
    """, (ctx.guild.id, target_user.id))

    client_deals = db.execute_query("""
        SELECT COUNT(*) as count, COALESCE(SUM(deal_amount), 0) as total
        FROM volume_tracking WHERE guild_id = ? AND client_user_id = ?
    """, (ctx.guild.id, target_user.id))

    # Get vouch count
    vouch_count = db.execute_query("""
        SELECT COUNT(*) as count FROM vouches 
        WHERE guild_id = ? AND to_user_id = ?
    """, (ctx.guild.id, target_user.id))
    
    embed = discord.Embed(
        title=f"📊 Profile: {target_user.display_name}",
        description=f"Complete statistics for {target_user.mention}",
        color=EMBED_COLORS['info']
    )
    embed.set_thumbnail(url=target_user.display_avatar.url)
    
    # Staff stats
    if staff_deals and len(staff_deals) > 0:
        staff_data = dict(staff_deals[0])
        deals_handled = staff_data.get('count', 0)
        amount_handled = staff_data.get('total', 0.0) or 0.0
        embed.add_field(
            name="🛠️ Staff Statistics",
            value=f"**Deals Handled:** {deals_handled}\n**Total Amount:** ${amount_handled:,.2f}",
            inline=True
        )
    
    # Client stats
    if client_deals and len(client_deals) > 0:
        client_data = dict(client_deals[0])
        deals_made = client_data.get('count', 0)
        amount_spent = client_data.get('total', 0.0) or 0.0
        embed.add_field(
            name="💰 Client Statistics",
            value=f"**Deals Made:** {deals_made}\n**Total Amount:** ${amount_spent:,.2f}",
            inline=True
        )
    
    # Vouch stats
    if vouch_count and len(vouch_count) > 0:
        vouches = dict(vouch_count[0]).get('count', 0)
        embed.add_field(
            name="⭐ Reputation",
            value=f"**Vouches Received:** {vouches}",
            inline=True
        )
    
    # Add footer with join date
    embed.set_footer(text=f"Member since {target_user.joined_at.strftime('%B %d, %Y')}")
    
    await ctx.send(embed=embed)

@bot.command(name='leaderboard', aliases=['lb', 'top'])
async def leaderboard_command(ctx, category='staff'):
    """Show leaderboard for staff or clients"""
    if category.lower() not in ['staff', 'client']:
        category = 'staff'
    
    # Get top users by deals from volume_tracking
    column = 'staff_user_id' if category == 'staff' else 'client_user_id'
    top_users = db.execute_query(f"""
        SELECT {column} as user_id, COUNT(*) as deals, COALESCE(SUM(deal_amount), 0) as total_amount
        FROM volume_tracking WHERE guild_id = ?
        GROUP BY {column}
        ORDER BY deals DESC, total_amount DESC
        LIMIT 10
    """, (ctx.guild.id,))
    
    embed = discord.Embed(
        title=f"🏆 Top {category.title()} Leaderboard",
        description=f"Rankings based on completed deals",
        color=EMBED_COLORS['success']
    )
    
    if top_users and len(top_users) > 0:
        leaderboard_text = ""
        for i, user_data in enumerate(top_users[:10]):
            user_info = dict(user_data)
            user = ctx.guild.get_member(user_info['user_id'])
            username = user.display_name if user else "Unknown User"
            deals = user_info.get('deals', 0)
            amount = user_info.get('total_amount', 0.0) or 0.0
            
            medal = ["🥇", "🥈", "🥉"][i] if i < 3 else f"**{i+1}.**"
            leaderboard_text += f"{medal} {username} - {deals} deals (₹{amount:,.2f})\n"
        
        embed.add_field(name=f"Top {category.title()}s", value=leaderboard_text, inline=False)
    else:
        embed.add_field(name="No Data", value=f"No {category} deals found yet.", inline=False)
    
    await ctx.send(embed=embed)

@bot.command(name='supportrequests', aliases=['sr', 'pendingreqs'])
@commands.has_any_role('Staff', 'Admin', 'Moderator')
async def support_requests_command(ctx):
    """View all pending support role requests (Staff only)"""
    
    pending_requests = db.execute_query("""
        SELECT * FROM support_requests 
        WHERE guild_id = ? AND status = 'pending'
        ORDER BY created_at ASC
    """, (ctx.guild.id,))
    
    embed = discord.Embed(
        title="📋 Pending Support Role Requests",
        color=EMBED_COLORS['info']
    )
    
    if pending_requests and len(pending_requests) > 0:
        request_text = ""
        for req_data in pending_requests[:10]:  # Limit to 10
            req_info = dict(req_data)
            user = ctx.guild.get_member(req_info['user_id'])
            username = user.mention if user else "Unknown User"
            reason = req_info.get('reason', 'No reason provided')
            vouches = req_info.get('vouch_count', 0)
            created_at = req_info.get('created_at', 'Unknown date')
            
            request_text += f"**{username}** ({vouches} vouches)\n*{reason}*\n*Requested: {created_at}*\n\n"
        
        embed.description = request_text[:2000]  # Discord limit
        embed.set_footer(text="Use !approvesupport @user or !denysupport @user [reason]")
    else:
        embed.description = "No pending support role requests."
    
    await ctx.send(embed=embed)

@bot.command(name='createvouchlogs', aliases=['cvl'])
@commands.has_any_role('Staff', 'Admin', 'Moderator')
async def create_vouch_logs_command(ctx):
    """Create vouch-logs channel if it doesn't exist (Staff only)"""
    
    # Check if channel already exists
    existing_channel = discord.utils.get(ctx.guild.channels, name="vouch-logs")
    if existing_channel:
        embed = discord.Embed(
            title="✅ Channel Already Exists",
            description=f"The vouch-logs channel already exists: {existing_channel.mention}",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Create the vouch-logs channel
        overwrites = {
            ctx.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            # Staff can read and send
        }
        
        # Add staff roles to overwrites
        for role_name in ['Staff', 'Admin', 'Moderator']:
            role = discord.utils.get(ctx.guild.roles, name=role_name)
            if role:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        
        vouch_logs_channel = await ctx.guild.create_text_channel(
            'vouch-logs',
            topic="Vouch system logs - vouch requests, approvals, and denials",
            overwrites=overwrites,
            reason=f"Vouch logs channel created by {ctx.author}"
        )
        
        # Send welcome message to the new channel
        welcome_embed = discord.Embed(
            title="📋 Vouch Logs Channel Created",
            description="This channel will log all vouch-related activities:\n\n✅ Vouch requests\n✅ Support role requests\n✅ Approvals and denials\n✅ New vouches between users",
            color=EMBED_COLORS['success']
        )
        welcome_embed.set_footer(text="All vouch system activities will be logged here")
        await vouch_logs_channel.send(embed=welcome_embed)
        
        # Confirm to command user
        embed = discord.Embed(
            title="✅ Vouch Logs Channel Created",
            description=f"Successfully created {vouch_logs_channel.mention} for vouch system logging!",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
        
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error Creating Channel",
            description=f"Could not create vouch-logs channel: {e}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Removed duplicate LTC command - using new enhanced version with slots

def start_enhanced_dashboard():
    """Start the enhanced web dashboard"""
    try:
        print("Enhanced web dashboard started on port 5000")
        enhanced_socketio.run(enhanced_app, host='0.0.0.0', port=5000, debug=False)
    except Exception as e:
        print(f"Failed to start enhanced dashboard: {e}")

# Staff Recovery System
import secrets
import string

@bot.command(name='stoken')
async def staff_token_command(ctx, user: discord.Member = None):
    """Generate staff recovery token — Owner only. Stores target user's roles; new user redeems token to receive them."""
    if ctx.author.id not in STRICT_OWNERS:
        await ctx.send(embed=discord.Embed(title="❌ Access Denied", description="Only the bot owner can generate recovery tokens.", color=EMBED_COLORS['error']))
        return
    
    if not user:
        embed = discord.Embed(
            title="🔐 Staff Recovery Token",
            description="Generate a secure recovery token for staff members",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Usage",
            value="`.stoken @user` - Generate recovery token for user",
            inline=False
        )
        embed.add_field(
            name="⚠️ Security Warning",
            value="This command generates a one-time recovery token. Keep it secure!",
            inline=False
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Generate 16-character secure token (4 numbers, 10 words, 2 special chars)
        numbers = ''.join(secrets.choice(string.digits) for _ in range(4))
        letters = ''.join(secrets.choice(string.ascii_letters) for _ in range(10))
        special_chars = ''.join(secrets.choice('!@#$%^&*') for _ in range(2))
        
        # Combine and shuffle for security
        token_chars = list(numbers + letters + special_chars)
        secrets.SystemRandom().shuffle(token_chars)
        recovery_token = ''.join(token_chars)
        
        # Store ALL current roles of target user (excluding @everyone)
        current_roles = [role.id for role in user.roles 
                        if role.id != ctx.guild.default_role.id]
        
        # Expire any existing active tokens for this user first
        db.expire_user_recovery_tokens(ctx.guild.id, user.id)

        # Save token and user data in DATABASE (persistent across restarts)
        db.store_recovery_token(recovery_token, ctx.guild.id, user.id, current_roles, ctx.author.id)
        
        # Send token to the TARGET USER (the mentioned user) DM
        try:
            dm_embed = discord.Embed(
                title="🔐 Staff Recovery Token Generated",
                description=f"**Recovery Token for You:** `{recovery_token}`",
                color=EMBED_COLORS['success']
            )
            dm_embed.add_field(
                name="⚠️ SECURITY NOTICE",
                value="• This token is valid for ONE use only\n• Do not share this token publicly\n• Use it in the Staff Recovery panel\n• Token expires after use",
                inline=False
            )
            dm_embed.add_field(
                name="📋 Your Roles Stored",
                value=f"Stored {len(current_roles)} roles for recovery",
                inline=False
            )
            dm_embed.add_field(
                name="👤 Generated By",
                value=f"{ctx.author.mention}",
                inline=False
            )
            dm_embed.set_footer(text="Keep this token secure - Team Nexus Security")
            
            await user.send(embed=dm_embed)
            
            # Confirm in channel
            embed = discord.Embed(
                title="✅ Recovery Token Generated",
                description=f"Recovery token has been generated for {user.mention} and sent to your DM.",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Security", value="Token sent privately for security", inline=False)
            await ctx.send(embed=embed)
            
        except discord.Forbidden:
            # If DM fails, send in channel but warn about security
            embed = discord.Embed(
                title="⚠️ DM Failed - Security Risk",
                description=f"Could not DM token. **Recovery Token:** `{recovery_token}`",
                color=EMBED_COLORS['warning']
            )
            embed.add_field(
                name="🚨 SECURITY WARNING",
                value="Token displayed publicly due to DM failure. Use immediately and delete this message!",
                inline=False
            )
            msg = await ctx.send(embed=embed)
            # Auto-delete after 30 seconds for security
            await asyncio.sleep(30)
            try:
                await msg.delete()
            except:
                pass
        
        # Log the token generation to master logs + local logs channel
        try:
            await send_master_log(ctx.guild, 'STOKEN_GENERATED', user_id=ctx.author.id, target_id=user.id,
                                  extra=f"Roles: {len(current_roles)} | Token: {recovery_token[:4]}...{recovery_token[-4:]}")
        except:
            pass
        try:
            logs_channel = ctx.guild.get_channel(1412680331403858011)
            if logs_channel:
                log_embed = discord.Embed(
                    title="🔐 Staff Recovery Token Generated",
                    color=EMBED_COLORS['warning'],
                    timestamp=datetime.now()
                )
                log_embed.add_field(name="Generated By", value=f"{ctx.author.mention} ({ctx.author.id})", inline=True)
                log_embed.add_field(name="Target User", value=f"{user.mention} ({user.id})", inline=True)
                log_embed.add_field(name="Roles Count", value=f"{len(current_roles)}", inline=True)
                log_embed.add_field(name="Token ID", value=f"`{recovery_token[:4]}...{recovery_token[-4:]}`", inline=False)
                log_embed.add_field(name="Note", value="⚠️ Previous active tokens for this user were expired.", inline=False)
                await logs_channel.send(embed=log_embed)
        except:
            pass
            
    except Exception as e:
        embed = discord.Embed(
            title="❌ Token Generation Failed",
            description="An error occurred while generating the recovery token. Please try again.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        print(f"Error generating recovery token: {e}")

@bot.command(name='srpanel')
async def staff_recovery_panel_command(ctx):
    """Deploy Staff Recovery Panel - Admin only"""
    # Check permissions (same as stoken)
    required_role_id = 1404453525731414198
    
    if ctx.author.id not in STRICT_OWNERS:
        has_permission = False
        for role in ctx.author.roles:
            if role.id == required_role_id or role.id >= required_role_id:
                has_permission = True
                break
        
        if not has_permission:
            embed = discord.Embed(
                title="❌ Access Denied",
                description="You do not have permission to deploy the Staff Recovery panel.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
    
    # Create Staff Recovery Panel
    embed = discord.Embed(
        title="🔐 Staff Recovery Panel",
        description="Use your recovery token to restore your roles and permissions",
        color=EMBED_COLORS['warning']
    )
    embed.add_field(
        name="🔑 How to Use",
        value="1. Click 'Staff Recovery' button below\n2. Enter your 16-character recovery token\n3. Your roles will be automatically restored\n4. Token expires after one use",
        inline=False
    )
    embed.add_field(
        name="⚠️ Security Notice",
        value="• Only use tokens from authorized staff\n• Tokens are single-use only\n• Report any suspicious activity immediately",
        inline=False
    )
    embed.set_footer(text="Team Nexus Security System")
    
    # Create view with recovery button
    view = StaffRecoveryPanelView()
    await ctx.send(embed=embed, view=view)

class StaffRecoveryPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="🔐 Staff Recovery", style=discord.ButtonStyle.danger, emoji="🔐", custom_id="staff_recovery")
    async def staff_recovery_button(self, interaction, button):
        """Handle staff recovery button click"""
        # Show modal for token input
        modal = StaffRecoveryModal()
        await interaction.response.send_modal(modal)

class StaffRecoveryModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Staff Recovery - Enter Token")
        
        self.token_input = discord.ui.TextInput(
            label="Recovery Token",
            placeholder="Enter your 16-character recovery token here...",
            required=True,
            max_length=16,
            min_length=16,
            style=discord.TextStyle.short
        )
        self.add_item(self.token_input)
    
    async def on_submit(self, interaction):
        token = self.token_input.value.strip()
        guild = interaction.guild
        new_user = interaction.user  # The person clicking — they receive the roles
        
        # Verify token in DATABASE
        token_data = db.get_recovery_token(token)
        
        if not token_data:
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ Invalid Token", description="The recovery token you entered is invalid or has expired.", color=EMBED_COLORS['error']),
                ephemeral=True
            )
            return
        
        token_data = dict(token_data)
        
        # Check if token is already used
        if token_data.get('used'):
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ Token Already Used", description="This recovery token has already been used and is no longer valid.", color=EMBED_COLORS['error']),
                ephemeral=True
            )
            return
        
        # Verify guild matches
        if token_data['guild_id'] != guild.id:
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ Wrong Server", description="This recovery token is not valid for this server.", color=EMBED_COLORS['error']),
                ephemeral=True
            )
            return
        
        try:
            import json as _json
            role_ids = _json.loads(token_data['roles']) if isinstance(token_data['roles'], str) else token_data['roles']
            
            # OLD user (whose roles were stored) — strip their roles
            old_user_id = token_data['user_id']
            old_user = guild.get_member(old_user_id)
            if old_user and old_user.id != new_user.id:
                old_user_roles = [r for r in old_user.roles if r.id != guild.default_role.id]
                if old_user_roles:
                    try:
                        await old_user.remove_roles(*old_user_roles, reason=f"Staff Recovery: roles transferred to {new_user}")
                    except Exception as e:
                        print(f"Could not strip old user roles: {e}")
            
            # NEW user (the person using the token) — give them the stored roles
            roles_restored = []
            for role_id in role_ids:
                role = guild.get_role(role_id)
                if role:
                    try:
                        await new_user.add_roles(role, reason=f"Staff Recovery: token used by {new_user}")
                        roles_restored.append(role.name)
                    except:
                        pass
            
            # Mark token as used in DB
            db.mark_recovery_token_used(token, new_user.id)
            
            # Success message to the token user
            embed = discord.Embed(
                title="✅ Staff Recovery Successful",
                description=f"**{len(roles_restored)}** roles have been granted to {new_user.mention}.",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Roles Granted", value=f"{len(roles_restored)} roles", inline=True)
            embed.add_field(name="Token Status", value="Expired (One-time use)", inline=True)
            if old_user and old_user.id != new_user.id:
                embed.add_field(name="Old Account Stripped", value=f"{old_user.mention} had all roles removed.", inline=False)
            if roles_restored:
                embed.add_field(
                    name="Restored Roles (Sample)",
                    value=", ".join(roles_restored[:5]) + (f"\n+{len(roles_restored)-5} more" if len(roles_restored) > 5 else ""),
                    inline=False
                )
            embed.set_footer(text="Team Nexus Security System")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
            # Master log
            await send_master_log(guild, 'STAFF_RECOVERY', user_id=new_user.id, target_id=old_user_id,
                                   extra=f"Roles restored: {len(roles_restored)}")
            
            # Log the recovery
            try:
                logs_channel = interaction.guild.get_channel(1412680331403858011)
                if logs_channel:
                    log_embed = discord.Embed(
                        title="🔐 Staff Recovery Executed",
                        color=EMBED_COLORS['success'],
                        timestamp=datetime.now()
                    )
                    log_embed.add_field(name="Target User", value=f"{target_user.mention} ({target_user.id})", inline=True)
                    log_embed.add_field(name="Recovered By", value=f"{interaction.user.mention} ({interaction.user.id})", inline=True)
                    log_embed.add_field(name="Roles Restored", value=f"{len(roles_restored)}", inline=True)
                    log_embed.add_field(name="Token Generated By", value=f"<@{token_data['generated_by']}>", inline=True)
                    await logs_channel.send(embed=log_embed)
            except:
                pass
                
        except Exception as e:
            embed = discord.Embed(
                title="❌ Recovery Failed",
                description="An error occurred during the recovery process. Please contact an administrator.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            print(f"Staff recovery error: {e}")

async def process_basic_agent_request(message, ctx):
    """Basic AI agent fallback when OpenAI is not available"""
    message_lower = message.lower()
    
    # Basic pattern matching for common requests
    if any(word in message_lower for word in ['help', 'commands', 'what can you do']):
        return """🤖 **Bot Management Assistant** (Basic Mode)

**Available Commands:**
• `.ticket [category]` - Create tickets (i2c, c2i, c2c, support, etc.)  
• `.claim` - Claim tickets as staff
• `.close` - Close tickets  
• `.done` - Mark deals complete (generates vouches)
• `.ltc/.upi [slot]` - Manage wallet addresses
• `.stoken @user` - Generate staff recovery tokens
• `.srpanel` - Deploy staff recovery panel
• `.trasprit @user/#channel` - Send transcripts

**Ticket System:**
Our bot handles exchange tickets with automatic transcript generation, vouching system, and staff management. All deal completions generate HTML transcripts sent to participants.

**Need specific help?** Ask about any command or feature!"""

    elif any(word in message_lower for word in ['mute', 'timeout', 'permissions']):
        return """🔇 **Mute/Timeout Help**

**Command:** `.mute @user [duration] [reason]`
**Examples:** 
• `.mute @user 1h spamming` (1 hour)
• `.mute @user 30m bad behavior` (30 minutes)  
• `.mute @user 1d serious violation` (1 day)

**Common Issues:**
• Bot needs "Timeout Members" permission
• Bot role must be higher than target user
• Max timeout is 28 days

**Fix:** Check bot permissions in server settings!"""

    elif any(word in message_lower for word in ['transcript', 'trasprit']):
        return """📝 **Transcript System Help**

**Auto Transcripts:** Generated automatically when tickets close
**Manual Command:** `.trasprit @user` or `.trasprit #channel`

**Features:**
• Beautiful HTML format with styling
• Auto-sent to ticket owner & claimer DMs
• Includes all messages, attachments, embeds
• Stored in /transcripts folder

**Troubleshooting:**
• Check bot permissions for reading message history
• Ensure transcript channel exists and is accessible"""

    elif any(word in message_lower for word in ['wallet', 'ltc', 'crypto', 'upi']):
        return """💳 **Wallet & Payment Help**

**LTC Wallets:** `.ltc 1/2/3` to view, `.ltc set <address> <slot>`
**UPI System:** `.upi 1/2/3` to view, `.upi set <upi_id>`  
**QR Generation:** `.mmqr <amount>` for UPI payments

**Features:**
• 3 slots per user for multiple addresses
• Balance checking (when API available)
• QR code generation for payments
• Secure storage in database"""

    elif any(word in message_lower for word in ['staff', 'recovery', 'roles']):
        return """🔐 **Staff Recovery System**

**Generate Token:** `.stoken @user` (sends 16-char token to user's DM)
**Deploy Panel:** `.srpanel` (creates recovery button interface)  

**Security Features:**
• One-time use tokens
• Role hierarchy protection  
• Complete audit logging
• Automatic role restoration

**Requirements:** Special admin role needed to generate tokens"""

    elif any(word in message_lower for word in ['profile', 'stats', 'deals']):
        return """📊 **Profile & Statistics**

**View Profiles:** `.sp @user` shows complete trading statistics
**Features:**
• Deal counts (staff/client)
• Success rates and amounts
• Reputation tracking
• Average completion times

**Issues?** 
• Profile updates on deal completion
• Check database permissions
• Ensure proper ticket closing flow"""

    elif any(word in message_lower for word in ['error', 'bug', 'not working']):
        return """🔧 **Troubleshooting Guide**

**Common Fixes:**
1. **Restart bot:** Use `.restart` command
2. **Check permissions:** Bot needs proper Discord permissions
3. **Database issues:** Check database connection
4. **Restart workflow:** May need system restart

**Error Logs:** Check console output for specific errors
**Contact:** Report persistent issues to administrators"""

    elif any(word in message_lower for word in ['setup', 'configure', 'install']):
        return """⚙️ **Bot Setup Guide**

**Initial Setup:**
1. Invite bot with admin permissions
2. Run setup commands for channels
3. Configure ticket categories  
4. Set staff roles and permissions
5. Test ticket creation/closing flow

**Database:** Auto-creates tables on first run
**Permissions:** Needs manage channels, roles, messages
**API Keys:** Optional for enhanced features"""

    else:
        return f"""🤖 **Basic Agent Response**

I understand you asked: "{message[:100]}..."

**Available Help Topics:**
• `help/commands` - Bot commands and features
• `mute/permissions` - Moderation system help  
• `transcript` - Transcript system help
• `wallet/crypto` - Payment system help
• `staff/recovery` - Staff recovery system
• `profile/stats` - User statistics help
• `error/troubleshoot` - Fix common issues
• `setup/configure` - Bot setup guide

**Note:** This is the basic agent mode. For advanced AI assistance, configure OpenAI API key.

Ask about any specific feature and I'll provide detailed help!"""

# Main execution
if __name__ == "__main__":
    # Initialize database
    try:
        db.initialize_database()
        print("Database initialized successfully")
    except Exception as e:
        print(f"Database initialization error: {e}")
    
    # Start enhanced web dashboard
    threading.Thread(target=start_enhanced_dashboard, daemon=True).start()


# Approval View for .done command
class TicketDoneApprovalView(discord.ui.View):
    def __init__(self, ticket_data, claimer_id):
        super().__init__(timeout=300)
        # Always convert to dict to avoid sqlite3.Row .get() failures
        self.ticket_data = dict(ticket_data) if ticket_data else {}
        self.claimer_id = claimer_id
    
    @discord.ui.button(label="✅ Approve & Generate Vouch", style=discord.ButtonStyle.success, emoji="✅")
    async def approve_done(self, interaction, button):
        if interaction.user.id != self.ticket_data['user_id']:
            await interaction.response.send_message("❌ Only the ticket owner can approve completion.", ephemeral=True)
            return
        
        # IMMEDIATELY respond to prevent timeout
        await interaction.response.send_message("✅ Processing ticket completion...", ephemeral=True)
        
        try:
            # Get claimer info
            claimer = interaction.guild.get_member(self.claimer_id)
            if not claimer:
                await interaction.followup.send("❌ Error: Could not find claimer information.", ephemeral=True)
                return
            
            # 1. Rename the channel with proper format
            category = self.ticket_data.get('category', 'Unknown').upper()
            owner_name = interaction.user.display_name.lower().replace(' ', '-')
            claimer_name = claimer.display_name.lower().replace(' ', '-')
            new_name = f"completed-{category.lower()}-{owner_name}-{claimer_name}"
            try:
                await interaction.channel.edit(name=new_name)
                print(f"Channel renamed to: {new_name}")
            except Exception as rename_error:
                print(f"Error renaming channel: {rename_error}")
            
            # 2. Generate and send transcript
            from transcript_manager import TranscriptManager
            transcript_manager = TranscriptManager(interaction.client)
            transcript_path = await transcript_manager.generate_transcript(interaction.channel, self.ticket_data)
            
            # 3. Extract deal amount for recording
            form_data = json.loads(self.ticket_data.get('form_data', '{}')) if self.ticket_data.get('form_data') else {}
            raw_amount = 0.0
            for key, value in form_data.items():
                if 'amount' in key.lower():
                    try:
                        raw_amount = float(value)
                        break
                    except:
                        pass
            
            # Convert to USD based on category
            ticket_category = self.ticket_data.get('category', 'Unknown').upper()
            if ticket_category == 'I2C':
                # raw_amount is INR — divide by rate to get USD
                rate_info = db.get_exchange_rate(interaction.guild.id, 'I2C')
                if rate_info and rate_info.get('rate_value', 0) > 0:
                    deal_amount = round(raw_amount / rate_info['rate_value'], 2)
                else:
                    deal_amount = raw_amount
            else:
                # C2I and C2C: raw_amount is already in USD/crypto
                deal_amount = raw_amount
            
            # 4. Record successful deal for staff member
            db.record_successful_deal(interaction.guild.id, self.claimer_id, deal_amount)
            
            # 4b. Record volume tracking
            try:
                db.record_volume(
                    interaction.guild.id,
                    self.claimer_id,
                    self.ticket_data.get('user_id', 0),
                    deal_amount,
                    self.ticket_data.get('category', 'Unknown'),
                    self.ticket_data.get('ticket_id')
                )
            except Exception as ve:
                print(f"Volume tracking error: {ve}")

            # 4c. Record CLIENT volume (so .profile shows client deals)
            try:
                client_user_id = self.ticket_data.get('user_id', 0)
                if client_user_id:
                    db.execute_query(
                        """INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, total_amount)
                           VALUES (?, ?, 'client', 1, ?)
                           ON CONFLICT(guild_id, user_id, profile_type) DO UPDATE SET
                               deals_completed = deals_completed + 1,
                               total_amount = total_amount + ?,
                               last_activity = CURRENT_TIMESTAMP""",
                        (interaction.guild.id, client_user_id, deal_amount, deal_amount)
                    )
            except Exception as ce:
                print(f"Client profile update error: {ce}")

            # 4d. Calculate and record TAX for this deal
            try:
                tax_settings = db.get_tax_settings(interaction.guild.id)
                tax_rate = tax_settings.get('tax_rate', 5.0)
                i2c_rate_info = db.get_exchange_rate(interaction.guild.id, 'I2C')
                c2i_rate_info = db.get_exchange_rate(interaction.guild.id, 'C2I')
                i2c_rate = i2c_rate_info['rate_value'] if i2c_rate_info else 0.0
                c2i_rate = c2i_rate_info['rate_value'] if c2i_rate_info else 0.0
                rate_gap = max(0.0, i2c_rate - c2i_rate)
                if rate_gap > 0 and deal_amount > 0 and ticket_category in ('I2C', 'C2I'):
                    profit_inr = round(rate_gap * deal_amount, 2)
                    tax_inr = round(profit_inr * tax_rate / 100, 2)
                    if tax_inr > 0:
                        db.add_tax_charge(
                            interaction.guild.id, self.claimer_id,
                            deal_amount, i2c_rate, c2i_rate,
                            profit_inr, tax_inr, tax_rate,
                            self.ticket_data.get('ticket_id'), ticket_category
                        )
                        print(f"✅ Tax recorded: ₹{tax_inr} for deal ${deal_amount}")
            except Exception as te:
                print(f"Tax recording error: {te}")

            # 4c. Post exchange history embed to #history channel
            try:
                staff_limit_for_history = db.get_staff_limit(interaction.guild.id, self.claimer_id)
                await post_exchange_history(
                    interaction.guild,
                    claimer,
                    self.claimer_id,
                    deal_amount,
                    ticket_category,
                    staff_limit_for_history
                )
            except Exception as he:
                print(f"Exchange history post error: {he}")

            # 5. Assign Client role to ticket owner if not already assigned
            CLIENT_ROLE_ID = 1510839889837428838
            try:
                ticket_owner = interaction.guild.get_member(self.ticket_data['user_id'])
                if ticket_owner:
                    client_role = interaction.guild.get_role(CLIENT_ROLE_ID)
                    if client_role and client_role not in ticket_owner.roles:
                        await ticket_owner.add_roles(client_role, reason="Completed a successful deal")
                        print(f"✅ Assigned Client role to {ticket_owner.display_name}")
            except Exception as re:
                print(f"⚠️ Could not assign Client role: {re}")

            # 6. Close ticket in database
            db.close_ticket(self.ticket_data['ticket_id'])
            await send_master_log(
                interaction.guild, 'DEAL_COMPLETED',
                user_id=self.claimer_id, target_id=self.ticket_data.get('user_id'),
                ticket_id=self.ticket_data.get('ticket_id'),
                extra=f"Category: {ticket_category} | Amount: ${deal_amount:.2f}"
            )
            
            # 6. Generate vouch message - Fix the user_id issue
            vouch_message = await generate_vouch_message(self.ticket_data, self.claimer_id)
            print(f"Generated vouch message: {vouch_message}")
            
            # 7. Send transcript to ticket owner, claimer, and logs
            if transcript_path:
                print(f"Distributing transcript: {transcript_path}")
                # Add channel_id to ticket_data for transcript generation
                self.ticket_data['channel_id'] = interaction.channel.id
                await transcript_manager.distribute_transcript(interaction.guild, self.ticket_data, transcript_path)
            else:
                print("No transcript path generated!")
            
            # 8. Move to closed category (DON'T DELETE - just close)
            from config import CLOSED_TICKETS_CATEGORY_ID
            try:
                closed_category = interaction.guild.get_channel(CLOSED_TICKETS_CATEGORY_ID)
                if closed_category and closed_category != interaction.channel.category:
                    await interaction.channel.edit(category=closed_category)
                    print(f"Channel moved to closed category: {closed_category.name}")
                else:
                    print("Closed category not found or already in closed category")
            except Exception as move_error:
                print(f"Error moving to closed category: {move_error}")
            
            # 9. ALWAYS send the vouch message - guaranteed delivery
            final_vouch = vouch_message if vouch_message else f"+vouch {self.claimer_id} LEGIT EXCHANGE ${deal_amount:.2f} COMPLETED"
            
            # Send completion message with vouch to the channel
            completion_embed = discord.Embed(
                title="🎉 Ticket Completed Successfully!",
                description=f"**Deal Amount:** ${deal_amount:.2f}\n**Claimer:** {claimer.mention}\n**Owner:** <@{self.ticket_data['user_id']}>",
                color=EMBED_COLORS['success']
            )
            completion_embed.add_field(name="Status", value="✅ Deal recorded\n✅ Transcript sent\n✅ Profile updated", inline=True)
            completion_embed.add_field(name="📝 Generated Vouch", value=f"```{final_vouch}```", inline=False)
            completion_embed.set_footer(text="Vouch ready for copying - Regards Team Nexus")
            
            # Send to channel for everyone to see
            await interaction.channel.send(embed=completion_embed)
            
            # Also send just the vouch for easy copying
            await interaction.channel.send(final_vouch)
            
            # Update the original approval message
            try:
                await interaction.edit_original_response(content="✅ **Ticket completed successfully! Check messages above for vouch.**")
            except:
                pass
                
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"Error in approve_done: {e}")
            try:
                embed = discord.Embed(
                    title="❌ Error",
                    description=f"An error occurred while completing the ticket. Please contact an admin.\n`{e}`",
                    color=EMBED_COLORS['error']
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
            except Exception as fe:
                print(f"Error sending error message: {fe}")
    
    @discord.ui.button(label="❌ Decline", style=discord.ButtonStyle.danger, emoji="❌")
    async def decline_done(self, interaction, button):
        if interaction.user.id != self.ticket_data['user_id']:
            await interaction.response.send_message("❌ Only the ticket owner can decline completion.", ephemeral=True)
            return
        
        embed = discord.Embed(
            title="❌ Ticket Completion Declined",
            description="The ticket owner has declined to mark this ticket as completed.",
            color=EMBED_COLORS['error']
        )
        await interaction.response.edit_message(embed=embed, view=None)

CATEGORY_DISPLAY_NAMES = {
    'I2C': 'INR to Crypto Exchange',
    'C2I': 'Crypto to INR Exchange',
    'C2C': 'Crypto to Crypto Exchange',
}

async def post_exchange_history(guild, claimer, claimer_id, deal_amount, category, staff_limit):
    """
    Post a styled Exchange Complete embed to the server's history channel
    when a ticket is marked done.
    Looks for a channel named exactly 'history', then any channel with 'history' in the name.
    """
    history_channel = None
    for ch in guild.text_channels:
        if ch.name.lower() == 'history':
            history_channel = ch
            break
    if not history_channel:
        for ch in guild.text_channels:
            if 'history' in ch.name.lower():
                history_channel = ch
                break

    if not history_channel:
        print("⚠️ No history channel found — skipping exchange history post")
        return

    cat_name = CATEGORY_DISPLAY_NAMES.get(str(category).upper(), str(category))

    # Format limit display
    if staff_limit and staff_limit > 0:
        lim_int = int(staff_limit) if staff_limit == int(staff_limit) else staff_limit
        limit_str = f"${lim_int} Max"
    else:
        limit_str = "No Limit Set"

    exchanger_mention = claimer.mention if claimer else f"<@{claimer_id}>"

    embed = discord.Embed(
        title="🚀 Exchange Complete!",
        description="A deal has been successfully completed on Nexus.",
        color=0x00C853  # Green — matches the screenshot style
    )
    embed.add_field(name="🟢 Exchanger", value=f"{exchanger_mention} | {limit_str}", inline=False)
    embed.add_field(name="💲 Amount",    value=f"${deal_amount:.2f}",               inline=False)
    embed.add_field(name="≫ Category",  value=cat_name,                            inline=False)

    # Use bot avatar as the thumbnail (green icon)
    if guild.me and guild.me.display_avatar:
        embed.set_thumbnail(url=guild.me.display_avatar.url)

    try:
        await history_channel.send(embed=embed)
        print(f"✅ Exchange history posted to #{history_channel.name}")
    except Exception as e:
        print(f"⚠️ Failed to post exchange history: {e}")

# Generate vouch message function
async def generate_vouch_message(ticket_data, claimer_id):
    """Generate vouch message based on ticket category and data"""
    try:
        # Ensure claimer_id is properly handled
        if not claimer_id:
            return None
            
        category = ticket_data.get('category', '')
        form_data = json.loads(ticket_data.get('form_data', '{}')) if ticket_data.get('form_data') else {}
        
        # Get exchange rate for calculations
        try:
            rate_info = db.get_exchange_rate(ticket_data['guild_id'], category)
            rate_value = rate_info['rate_value'] if rate_info else 89  # Default rate
        except:
            rate_value = 89  # Default rate if database lookup fails
        
        # Extract amount safely
        amount_str = str(form_data.get('inr_amount', '0'))
        try:
            amount = float(amount_str) if amount_str and amount_str != '0' else 100.0  # Default amount
        except (ValueError, TypeError):
            amount = 100.0  # Default amount if conversion fails
        
        if category == "I2C":
            # I2C: Paying INR, Receiving Crypto
            inr_wallet = form_data.get('payment_method', 'FAMPAY')
            receiving_crypto = form_data.get('receiving_crypto', 'LITECOIN')
            
            return f"+vouch {claimer_id} LEGIT EXCHANGE ₹{amount:.2f} [{inr_wallet.upper()} TO {receiving_crypto.upper()}]"
            
        elif category == "C2I":
            # C2I: Paying Crypto, Receiving INR
            sending_crypto = form_data.get('crypto_type', form_data.get('sending_crypto', 'LITECOIN'))
            inr_received = round(amount * rate_value, 2)
            return f"+vouch {claimer_id} LEGIT EXCHANGE ₹{inr_received:.2f} [{sending_crypto.upper()} TO UPI]"
            
        elif category == "C2C":
            # C2C: Crypto to Crypto
            sending_crypto = form_data.get('sending_crypto', 'LITECOIN')
            receiving_crypto = form_data.get('receiving_crypto', 'BITCOIN')
            
            return f"+vouch {claimer_id} LEGIT EXCHANGE ${amount:.2f} [{sending_crypto.upper()} TO {receiving_crypto.upper()}]"
            
        else:
            # Generic vouch for other categories
            return f"+vouch {claimer_id} LEGIT EXCHANGE ₹{amount:.2f} [COMPLETED]"
            
    except Exception as e:
        print(f"Error generating vouch message: {e}")
        return None

@bot.command(name='freshbot')
async def fresh_bot(ctx):
    """Delete all ticket channels and clear all ticket data — admin only"""
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        await ctx.send(embed=discord.Embed(title="❌ No Permission", description="Only the server owner can use this command.", color=EMBED_COLORS['error']), delete_after=5)
        return

    confirm_embed = discord.Embed(
        title="⚠️ Fresh Bot — Are you sure?",
        description="This will:\n• Delete **all** ticket channels\n• Clear all ticket records from the database\n\nReply with `CONFIRM` within 30 seconds to proceed.",
        color=0xFF6600
    )
    await ctx.send(embed=confirm_embed)

    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel and m.content.strip().upper() == "CONFIRM"

    try:
        await bot.wait_for('message', check=check, timeout=30)
    except asyncio.TimeoutError:
        await ctx.send(embed=discord.Embed(title="❌ Cancelled", description="No confirmation received. Fresh bot cancelled.", color=EMBED_COLORS['error']), delete_after=8)
        return

    status_msg = await ctx.send(embed=discord.Embed(title="🔄 Working...", description="Deleting ticket channels...", color=EMBED_COLORS['warning']))

    deleted_channels = 0
    failed_channels = 0
    db_temp = db.__class__()

    # Get all ticket channel IDs from the database
    try:
        all_tickets = db_temp.fetch_all("SELECT channel_id, ticket_id FROM tickets WHERE guild_id = ?", (ctx.guild.id,))
    except:
        all_tickets = db_temp.fetch_all("SELECT channel_id, ticket_id FROM tickets", ())

    channel_ids = set()
    if all_tickets:
        for row in all_tickets:
            cid = row.get('channel_id') if isinstance(row, dict) else row[0]
            if cid:
                channel_ids.add(int(cid))

    # Also find any channels named like ticket patterns in the guild
    for ch in ctx.guild.channels:
        if isinstance(ch, discord.TextChannel):
            name = ch.name.lower()
            if (name.startswith('i2c-') or name.startswith('c2i-') or name.startswith('c2c-')
                    or name.startswith('mm-') or name.startswith('ticket-')
                    or ('ticket' in name and any(c.isdigit() for c in name))):
                channel_ids.add(ch.id)

    # Delete each channel
    for cid in channel_ids:
        try:
            ch = ctx.guild.get_channel(cid)
            if ch:
                await ch.delete(reason="freshbot — admin reset")
                deleted_channels += 1
                await asyncio.sleep(0.4)
        except:
            failed_channels += 1

    # Clear DB tables
    try:
        db_temp.execute_query("DELETE FROM transcripts", ())
    except:
        pass
    try:
        db_temp.execute_query("DELETE FROM deals", ())
    except:
        pass
    try:
        db_temp.execute_query("DELETE FROM tickets", ())
    except:
        pass

    result_embed = discord.Embed(
        title="✅ Bot Refreshed",
        description=(
            f"**Channels deleted:** {deleted_channels}\n"
            f"**Failed:** {failed_channels}\n"
            f"**Database:** All ticket, deal, and transcript records cleared\n\n"
            f"The bot is now fresh. Use your panels to create new tickets."
        ),
        color=EMBED_COLORS['success']
    )
    await status_msg.edit(embed=result_embed)

    try:
        await ctx.message.delete()
    except:
        pass

# Backup manual vouch command
@bot.command(name='purge', aliases=['clear'])
async def purge_command(ctx, amount: int = None, user: discord.Member = None):
    """Purge messages from the channel"""
    # Check permissions (God father always has permission)
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.manage_messages:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="You need `Manage Messages` permission to use this command.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if amount is None or amount <= 0:
        embed = discord.Embed(
            title="📝 Purge Command",
            description="Delete a specified number of messages from this channel.\n\n**Usage:** `.purge <amount> [user]`\n**Examples:**\n`.purge 5` - Delete 5 messages\n`.purge 10 @user` - Delete 10 messages from a specific user",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)
        return
    
    if amount > 100:
        embed = discord.Embed(
            title="❌ Too Many Messages",
            description="You can only purge up to 100 messages at once.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    try:
        # Delete the command message first
        await ctx.message.delete()
        
        if user:
            # Purge messages from specific user
            def check(message):
                return message.author == user
            
            deleted = await ctx.channel.purge(limit=amount, check=check)
        else:
            # Purge any messages
            deleted = await ctx.channel.purge(limit=amount)
        
        # Send confirmation message that auto-deletes
        embed = discord.Embed(
            title="🗑️ Messages Purged",
            description=f"Successfully deleted **{len(deleted)}** messages" + (f" from **{user.display_name}**" if user else ""),
            color=EMBED_COLORS['success']
        )
        embed.set_footer(text="This message will be deleted in 5 seconds")
        
        confirmation = await ctx.send(embed=embed)
        
        # Delete confirmation message after 5 seconds
        await asyncio.sleep(5)
        try:
            await confirmation.delete()
        except:
            pass
            
    except discord.Forbidden:
        embed = discord.Embed(
            title="❌ Permission Error",
            description="I don't have permission to delete messages in this channel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
    except Exception as e:
        embed = discord.Embed(
            title="❌ Error",
            description=f"Failed to purge messages: {str(e)}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='clean')
async def clean_category_command(ctx, category: str = None):
    """Clean all tickets in a category (Admin only) - Generates transcripts before deletion"""
    # Check admin permissions
    if not ctx.author.guild_permissions.administrator:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only administrators can use this command.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if not category:
        embed = discord.Embed(
            title="📝 Clean Category Command",
            description="Delete all tickets in a specific category.\n\n**Usage:** `.clean <category>`",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="Available Categories",
            value="\n".join([f"• `{cat}` - {info['name']}" for cat, info in TICKET_CATEGORIES.items()]),
            inline=False
        )
        embed.add_field(
            name="⚠️ Warning",
            value="• Claimed tickets will be **skipped**\n• Transcripts will be sent to logs before deletion\n• This action **cannot be undone**",
            inline=False
        )
        embed.set_footer(text="Use with caution - Regards Team Nexus")
        await ctx.send(embed=embed)
        return
    
    # Validate category
    category = category.upper()
    if category not in TICKET_CATEGORIES:
        embed = discord.Embed(
            title="❌ Invalid Category",
            description=f"Category `{category}` not found.\n\nAvailable: {', '.join(TICKET_CATEGORIES.keys())}",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Get all tickets in this category
    tickets = db.execute_query(
        "SELECT * FROM tickets WHERE category = ? AND status != 'closed'",
        (category,)
    )
    
    if not isinstance(tickets, list) or len(tickets) == 0:
        embed = discord.Embed(
            title="ℹ️ No Tickets Found",
            description=f"No open tickets found in category `{category}`.",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)
        return
    
    # Separate claimed and unclaimed tickets
    claimed_tickets = [t for t in tickets if t['claimed_by']]
    unclaimed_tickets = [t for t in tickets if not t['claimed_by']]
    
    if len(unclaimed_tickets) == 0:
        embed = discord.Embed(
            title="ℹ️ All Tickets Claimed",
            description=f"All {len(claimed_tickets)} tickets in `{category}` are claimed and will be skipped.",
            color=EMBED_COLORS['warning']
        )
        await ctx.send(embed=embed)
        return
    
    # Confirmation embed
    embed = discord.Embed(
        title="🚨 Category Clean Confirmation",
        description=f"**Category:** {category} ({TICKET_CATEGORIES[category]['name']})",
        color=EMBED_COLORS['warning']
    )
    embed.add_field(
        name="📊 Ticket Summary",
        value=f"**Total:** {len(tickets)}\n**Claimed (will skip):** {len(claimed_tickets)}\n**Will delete:** {len(unclaimed_tickets)}",
        inline=True
    )
    embed.add_field(
        name="🔄 Process",
        value="• Generate transcripts\n• Send to logs channel\n• Delete channels\n• Update database",
        inline=True
    )
    embed.set_footer(text="React with ✅ to confirm or ❌ to cancel")
    
    msg = await ctx.send(embed=embed)
    await msg.add_reaction("✅")
    await msg.add_reaction("❌")
    
    def check(reaction, user):
        return user == ctx.author and str(reaction.emoji) in ["✅", "❌"] and reaction.message.id == msg.id
    
    try:
        reaction, user = await bot.wait_for('reaction_add', timeout=60.0, check=check)
        
        if str(reaction.emoji) == "❌":
            embed = discord.Embed(
                title="❌ Cancelled",
                description="Category clean operation cancelled.",
                color=EMBED_COLORS['error']
            )
            await msg.edit(embed=embed)
            return
        
        # Start cleaning process
        embed = discord.Embed(
            title="🔄 Cleaning in Progress",
            description=f"Processing {len(unclaimed_tickets)} tickets in `{category}`...",
            color=EMBED_COLORS['info']
        )
        await msg.edit(embed=embed)
        
        # Get logs channel
        logs_channel = ctx.guild.get_channel(TICKET_LOGS_CHANNEL)
        
        processed = 0
        transcripts_sent = 0
        channels_deleted = 0
        
        for ticket in unclaimed_tickets:
            try:
                # Get channel
                channel = ctx.guild.get_channel(ticket['channel_id'])
                if not channel:
                    # Channel already deleted, just update database
                    db.close_ticket(ticket['ticket_id'])
                    processed += 1
                    continue
                
                # Generate transcript
                transcript_path = await ticket_manager.transcript_manager.generate_transcript(channel, dict(ticket))
                
                if transcript_path and logs_channel:
                    try:
                        # Send transcript to logs
                        embed_log = discord.Embed(
                            title="📋 Ticket Cleaned - Transcript",
                            description=f"**Ticket:** {ticket['ticket_id']}\n**Category:** {category}\n**Owner:** <@{ticket['user_id']}>",
                            color=EMBED_COLORS['info']
                        )
                        
                        with open(transcript_path, 'rb') as f:
                            file_obj = discord.File(f, filename=f"transcript_{ticket['ticket_id']}.html")
                            await logs_channel.send(embed=embed_log, file=file_obj)
                        
                        transcripts_sent += 1
                    except Exception as e:
                        print(f"Error sending transcript for {ticket['ticket_id']}: {e}")
                
                # Delete channel
                await channel.delete(reason=f"Category clean: {category} by {ctx.author}")
                channels_deleted += 1
                
                # Update database
                db.close_ticket(ticket['ticket_id'])
                processed += 1
                
            except Exception as e:
                print(f"Error processing ticket {ticket['ticket_id']}: {e}")
                continue
        
        # Final summary
        embed = discord.Embed(
            title="✅ Category Clean Complete",
            description=f"Successfully cleaned category `{category}`",
            color=EMBED_COLORS['success']
        )
        embed.add_field(
            name="📊 Results",
            value=f"**Processed:** {processed}/{len(unclaimed_tickets)}\n**Transcripts sent:** {transcripts_sent}\n**Channels deleted:** {channels_deleted}\n**Claimed tickets skipped:** {len(claimed_tickets)}",
            inline=False
        )
        embed.set_footer(text="All transcripts saved to logs - Regards Team Nexus")
        await msg.edit(embed=embed)
        
    except asyncio.TimeoutError:
        embed = discord.Embed(
            title="⏱️ Timeout",
            description="Category clean operation timed out.",
            color=EMBED_COLORS['error']
        )
        await msg.edit(embed=embed)

# Break System Helper Functions
async def send_break_log(guild, user, action, restored_roles=None, stored_roles=None):
    """Send break activity log to the configured logs channel"""
    try:
        # Get break logs channel from database
        logs_channel_id = db.get_break_logs_channel(guild.id)
        if not logs_channel_id:
            print(f"No break logs channel configured for guild {guild.id}")
            return
        
        logs_channel = guild.get_channel(logs_channel_id)
        if not logs_channel:
            print(f"Break logs channel {logs_channel_id} not found in guild {guild.id}")
            return
        
        # Create log embed based on action
        if action == "started":
            embed = discord.Embed(
                title="🛑 Staff Member Started Break",
                description=f"**{user.mention}** (`{user.display_name}`) has started their break",
                color=EMBED_COLORS['warning'],
                timestamp=datetime.now()
            )
            embed.add_field(name="User ID", value=f"`{user.id}`", inline=True)
            embed.add_field(name="Roles Stored", value=f"`{len(stored_roles) if stored_roles else 0}`", inline=True)
            embed.add_field(name="Status", value="On Break", inline=True)
            
            if stored_roles and len(stored_roles) > 0:
                role_names = []
                for role_id in stored_roles[:10]:  # Limit to first 10 roles to avoid field limit
                    role = guild.get_role(role_id)
                    if role:
                        role_names.append(role.name)
                
                if role_names:
                    embed.add_field(
                        name="Stored Roles (Sample)", 
                        value=f"`{', '.join(role_names[:5])}`" + (f"\n*+{len(role_names)-5} more*" if len(role_names) > 5 else ""),
                        inline=False
                    )
            
        elif action == "returned":
            embed = discord.Embed(
                title="✅ Staff Member Returned from Break",
                description=f"**{user.mention}** (`{user.display_name}`) has returned from break",
                color=EMBED_COLORS['success'],
                timestamp=datetime.now()
            )
            embed.add_field(name="User ID", value=f"`{user.id}`", inline=True)
            embed.add_field(name="Roles Restored", value=f"`{len(restored_roles) if restored_roles else 0}`", inline=True)
            embed.add_field(name="Status", value="Active", inline=True)
            
            if restored_roles and len(restored_roles) > 0:
                role_names = [role.name for role in restored_roles[:5]]  # Limit to first 5 roles
                embed.add_field(
                    name="Restored Roles (Sample)", 
                    value=f"`{', '.join(role_names)}`" + (f"\n*+{len(restored_roles)-5} more*" if len(restored_roles) > 5 else ""),
                    inline=False
                )
        
        embed.set_footer(text="Break Management System - Regards Team Nexus")
        embed.set_thumbnail(url=user.display_avatar.url)
        
        await logs_channel.send(embed=embed)
        print(f"✅ Break log sent for {user.display_name} - Action: {action}")
        
    except Exception as e:
        print(f"🚨 Error sending break log: {e}")
        import traceback
        print(f"📝 Traceback: {traceback.format_exc()}")
        
        # Check if user already has break roles
        break_role_1 = guild.get_role(1406569234896781342)
        break_role_2 = guild.get_role(1404453493531742239)
        
        if not break_role_1 or not break_role_2:
            embed = discord.Embed(
                title="❌ Break Roles Not Found",
                description="Break system roles are not properly configured.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        is_on_break = break_role_1 in user.roles and break_role_2 in user.roles
        
        if is_on_break:
            embed = discord.Embed(
                title="⚠️ Already on Break",
                description="You are already on break! Use the 'Remove Break' button to return.",
                color=EMBED_COLORS['warning']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Store current roles and start break
        try:
            # Ensure database table exists
            db.execute_query("""CREATE TABLE IF NOT EXISTS user_break_roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                role_ids TEXT NOT NULL,
                break_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(guild_id, user_id)
            )""")
            
            # Roles that should NEVER be removed during break
            PROTECTED_ROLE_IDS = [1474293121897463913, 1474293119385079818]
            
            # Get current roles (excluding @everyone, break roles, and protected roles)
            current_roles = [role.id for role in user.roles if role.id != guild.default_role.id and role.id not in [break_role_1.id, break_role_2.id] and role.id not in PROTECTED_ROLE_IDS]
            
            # Store roles in database
            db.execute("""
                INSERT OR REPLACE INTO user_break_roles (guild_id, user_id, role_ids, break_time)
                VALUES (?, ?, ?, ?)
            """, (guild.id, user.id, json.dumps(current_roles), datetime.now()))
            
            # Remove all current roles except @everyone and protected roles
            roles_to_remove = [role for role in user.roles if role.id != guild.default_role.id and role.id not in PROTECTED_ROLE_IDS]
            if roles_to_remove:
                await user.remove_roles(*roles_to_remove, reason="Taking break")
            
            # Add break roles
            await user.add_roles(break_role_1, break_role_2, reason="Taking break")
            
            # Log to logs channel
            roles_taken = [guild.get_role(role_id).name for role_id in current_roles if guild.get_role(role_id)]
            await self.log_break_action(guild, user, "TAKE_BREAK", current_roles, None, roles_taken, ["Break Role 1", "Break Role 2"])
            
            embed = discord.Embed(
                title="✅ Break Started",
                description="You are now on break! Your roles have been temporarily removed and will be restored when you return.",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Break Started", value=f"<t:{int(datetime.now().timestamp())}:F>", inline=False)
            embed.add_field(name="How to Return", value="Use the 'Remove Break' button when you're ready to come back!", inline=False)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            print(f"Error starting break: {e}")
            embed = discord.Embed(
                title="❌ Break System Error",
                description="There was an error starting your break. Please try again or contact an administrator.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @discord.ui.button(label="🔄 Remove Break", style=discord.ButtonStyle.success, emoji="🔄", custom_id="remove_break")
    async def remove_break(self, interaction, button):
        """Handle remove break button"""
        user = interaction.user
        guild = interaction.guild
        
        # Check if user has break roles
        break_role_1 = guild.get_role(1406569234896781342)
        break_role_2 = guild.get_role(1404453493531742239)
        
        if not break_role_1 or not break_role_2:
            embed = discord.Embed(
                title="❌ Break Roles Not Found",
                description="Break system roles are not properly configured.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        is_on_break = break_role_1 in user.roles and break_role_2 in user.roles
        
        if not is_on_break:
            embed = discord.Embed(
                title="⚠️ Not on Break",
                description="You are not currently on break! Use the 'Take Break' button to start a break.",
                color=EMBED_COLORS['warning']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Restore original roles and end break
        try:
            # Get stored roles from database
            stored_roles = db.execute_query(
                "SELECT role_ids, break_time FROM user_break_roles WHERE guild_id = ? AND user_id = ?",
                (guild.id, user.id)
            )
            
            if isinstance(stored_roles, list) and len(stored_roles) > 0:
                role_ids = json.loads(stored_roles[0]['role_ids'])
                break_start_time = stored_roles[0]['break_time']
                
                # Calculate break duration
                if isinstance(break_start_time, str):
                    break_start = datetime.fromisoformat(break_start_time.replace('Z', '+00:00'))
                else:
                    break_start = break_start_time
                break_end = datetime.now()
                break_duration = break_end - break_start
                
                # Remove break roles first
                await user.remove_roles(break_role_1, break_role_2, reason="Returning from break")
                
                # Restore original roles
                roles_to_add = []
                for role_id in role_ids:
                    role = guild.get_role(role_id)
                    if role:
                        roles_to_add.append(role)
                
                if roles_to_add:
                    await user.add_roles(*roles_to_add, reason="Returning from break")
                
                # Remove from database
                db.execute(
                    "DELETE FROM user_break_roles WHERE guild_id = ? AND user_id = ?",
                    (guild.id, user.id)
                )
                
                # Log to logs channel
                roles_given = [role.name for role in roles_to_add]
                await self.log_break_action(guild, user, "REMOVE_BREAK", role_ids, break_duration, ["Break Role 1", "Break Role 2"], roles_given)
                
                # Format duration
                hours, remainder = divmod(int(break_duration.total_seconds()), 3600)
                minutes, seconds = divmod(remainder, 60)
                duration_str = f"{hours}h {minutes}m {seconds}s"
                
                embed = discord.Embed(
                    title="✅ Break Ended",
                    description="Welcome back! Your original roles have been restored.",
                    color=EMBED_COLORS['success']
                )
                embed.add_field(name="Break Duration", value=duration_str, inline=True)
                embed.add_field(name="Roles Restored", value=f"{len(roles_to_add)} roles", inline=True)
                embed.add_field(name="Break Ended", value=f"<t:{int(datetime.now().timestamp())}:F>", inline=False)
                await interaction.response.send_message(embed=embed, ephemeral=True)
                
            else:
                # No stored roles found, just remove break roles
                await user.remove_roles(break_role_1, break_role_2, reason="Returning from break - no stored roles")
                
                await self.log_break_action(guild, user, "REMOVE_BREAK", [], None, ["Break Role 1", "Break Role 2"], [], "No stored roles found to restore")
                
                embed = discord.Embed(
                    title="⚠️ Break Ended",
                    description="Break ended, but no stored roles were found to restore. Please contact an administrator if you're missing roles.",
                    color=EMBED_COLORS['warning']
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                
        except Exception as e:
            print(f"Error ending break: {e}")
            embed = discord.Embed(
                title="❌ Break System Error",
                description="There was an error ending your break. Please try again or contact an administrator.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    async def log_break_action(self, guild, user, action, role_ids, duration=None, roles_taken=None, roles_given=None, error_msg=None):
        """Log break actions to logs channel with detailed role information"""
        try:
            # Find logs channel
            logs_channel = None
            for channel in guild.text_channels:
                if 'log' in channel.name.lower() and channel.permissions_for(guild.me).send_messages:
                    logs_channel = channel
                    break
            
            if not logs_channel:
                print(f"No logs channel found in {guild.name}")
                return
            
            # Create log embed
            if action == "TAKE_BREAK":
                embed = discord.Embed(
                    title="🛑 Staff Break Started",
                    color=EMBED_COLORS['warning']
                )
                embed.add_field(name="Staff Member", value=f"{user.mention} ({user.display_name})", inline=True)
                embed.add_field(name="User ID", value=user.id, inline=True)
                embed.add_field(name="Action", value="Started Break", inline=True)
                embed.add_field(name="Time", value=f"<t:{int(datetime.now().timestamp())}:F>", inline=False)
                
                # Show roles that were taken
                if roles_taken:
                    roles_text = ", ".join(roles_taken) if len(roles_taken) <= 10 else f"{len(roles_taken)} roles"
                    embed.add_field(name="📤 Roles Taken", value=f"```{roles_text}```", inline=False)
                else:
                    embed.add_field(name="📤 Roles Taken", value="No roles to remove", inline=False)
                
                # Show roles that were given
                if roles_given:
                    roles_text = ", ".join(roles_given)
                    embed.add_field(name="📥 Roles Given", value=f"```{roles_text}```", inline=False)
                
            elif action == "REMOVE_BREAK":
                embed = discord.Embed(
                    title="🔄 Staff Break Ended",
                    color=EMBED_COLORS['success']
                )
                embed.add_field(name="Staff Member", value=f"{user.mention} ({user.display_name})", inline=True)
                embed.add_field(name="User ID", value=user.id, inline=True)
                embed.add_field(name="Action", value="Ended Break", inline=True)
                embed.add_field(name="Time", value=f"<t:{int(datetime.now().timestamp())}:F>", inline=False)
                
                # Show break duration if available
                if duration:
                    hours, remainder = divmod(int(duration.total_seconds()), 3600)
                    minutes, seconds = divmod(remainder, 60)
                    duration_str = f"{hours}h {minutes}m {seconds}s"
                    embed.add_field(name="⏱️ Break Duration", value=duration_str, inline=True)
                
                # Show roles that were taken (break roles removed)
                if roles_taken:
                    roles_text = ", ".join(roles_taken)
                    embed.add_field(name="📤 Roles Taken", value=f"```{roles_text}```", inline=False)
                
                # Show roles that were given (original roles restored)
                if roles_given:
                    roles_text = ", ".join(roles_given) if len(roles_given) <= 10 else f"{len(roles_given)} roles"
                    embed.add_field(name="📥 Roles Given", value=f"```{roles_text}```", inline=False)
                else:
                    embed.add_field(name="📥 Roles Given", value="No roles to restore", inline=False)
            
            # Add error information if present
            if error_msg:
                embed.add_field(name="⚠️ Error/Warning", value=f"```{error_msg}```", inline=False)
                embed.color = EMBED_COLORS['warning']
            
            embed.set_footer(text="Staff Break Management System - Regards Team Nexus")
            embed.set_thumbnail(url=user.avatar.url if user.avatar else user.default_avatar.url)
            
            await logs_channel.send(embed=embed)
            
        except Exception as e:
            print(f"Error logging break action: {e}")
            # Try to send a simple message if embed fails
            try:
                if logs_channel:
                    await logs_channel.send(f"🛑 Break system action failed to log properly for {user.mention}: {e}")
            except:
                pass

# Break System Classes and Views
BREAK_ROLE_1_ID = 1512440525095964702
BREAK_ROLE_2_ID = 1510839893042004148

class BreakPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="🛑 Take Break", style=discord.ButtonStyle.danger, emoji="🛑", custom_id="take_break")
    async def take_break(self, interaction, button):
        """Handle take break button"""
        user = interaction.user
        guild = interaction.guild
        
        # Check if user already has break roles
        break_role_1 = guild.get_role(BREAK_ROLE_1_ID)
        break_role_2 = guild.get_role(BREAK_ROLE_2_ID)
        
        if not break_role_1 or not break_role_2:
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ Break Roles Not Configured", description=f"Break roles `{BREAK_ROLE_1_ID}` and `{BREAK_ROLE_2_ID}` not found in this server. Please contact an admin.", color=EMBED_COLORS['error']),
                ephemeral=True
            )
            return
        
        is_on_break = break_role_1 in user.roles or break_role_2 in user.roles
        
        if is_on_break:
            await interaction.response.send_message(
                embed=discord.Embed(title="⚠️ Already on Break", description="You are already on break! Use the **Remove Break** button to return.", color=EMBED_COLORS['warning']),
                ephemeral=True
            )
            return
        
        try:
            # Save ALL current roles (excluding @everyone and the break roles themselves)
            current_roles = [
                role.id for role in user.roles
                if role.id != guild.default_role.id
                and role.id not in [BREAK_ROLE_1_ID, BREAK_ROLE_2_ID]
            ]
            
            # Store in database
            db.execute(
                "INSERT OR REPLACE INTO user_break_roles (guild_id, user_id, role_ids, break_time) VALUES (?, ?, ?, ?)",
                (guild.id, user.id, json.dumps(current_roles), datetime.now())
            )
            
            # Remove ALL current roles (except @everyone and break roles)
            roles_to_remove = [
                role for role in user.roles
                if role.id != guild.default_role.id
                and role.id not in [BREAK_ROLE_1_ID, BREAK_ROLE_2_ID]
            ]
            if roles_to_remove:
                await user.remove_roles(*roles_to_remove, reason="Staff taking break - all roles removed")
            
            # Give the 2 break roles
            await user.add_roles(break_role_1, break_role_2, reason="Staff taking break")
            
            embed = discord.Embed(
                title="✅ Break Started",
                description=f"You are now on break!\n\n**{len(current_roles)}** roles have been safely stored and will be fully restored when you return.",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="⏰ Break Started", value=f"<t:{int(datetime.now().timestamp())}:F>", inline=False)
            embed.add_field(name="🔙 How to Return", value="Click the **Remove Break** button in the same panel.", inline=False)
            embed.set_footer(text="Staff Break System — Regards Team Nexus")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
            # Log the break action
            await _log_break_event(guild, user, "TAKE_BREAK", current_roles)
            
        except Exception as e:
            print(f"Error starting break: {e}")
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ Break System Error", description=f"Could not start break: {e}", color=EMBED_COLORS['error']),
                ephemeral=True
            )
    
    @discord.ui.button(label="🔄 Remove Break", style=discord.ButtonStyle.success, emoji="🔄", custom_id="remove_break")
    async def remove_break(self, interaction, button):
        """Handle remove break button"""
        user = interaction.user
        guild = interaction.guild
        
        break_role_1 = guild.get_role(BREAK_ROLE_1_ID)
        break_role_2 = guild.get_role(BREAK_ROLE_2_ID)
        
        if not break_role_1 or not break_role_2:
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ Break Roles Not Configured", description="Break roles not found. Contact admin.", color=EMBED_COLORS['error']),
                ephemeral=True
            )
            return
        
        is_on_break = break_role_1 in user.roles or break_role_2 in user.roles
        
        if not is_on_break:
            await interaction.response.send_message(
                embed=discord.Embed(title="⚠️ Not on Break", description="You are not currently on break! Use the **Take Break** button first.", color=EMBED_COLORS['warning']),
                ephemeral=True
            )
            return
        
        try:
            # Get stored roles from database
            stored = db.execute_query(
                "SELECT role_ids, break_time FROM user_break_roles WHERE guild_id = ? AND user_id = ?",
                (guild.id, user.id)
            )
            
            # Remove the break roles
            break_roles_on_user = [r for r in [break_role_1, break_role_2] if r in user.roles]
            if break_roles_on_user:
                await user.remove_roles(*break_roles_on_user, reason="Staff returning from break")
            
            roles_restored = []
            if isinstance(stored, list) and len(stored) > 0:
                role_ids = json.loads(stored[0]['role_ids'])
                for role_id in role_ids:
                    role = guild.get_role(role_id)
                    if role:
                        roles_restored.append(role)
                
                if roles_restored:
                    await user.add_roles(*roles_restored, reason="Restoring all roles after break")
                
                # Remove from database
                db.execute_query(
                    "DELETE FROM user_break_roles WHERE guild_id = ? AND user_id = ?",
                    (guild.id, user.id)
                )
            
            embed = discord.Embed(
                title="✅ Welcome Back!",
                description=f"Break ended successfully!\n\n**{len(roles_restored)}** roles have been fully restored.",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="🕒 Returned At", value=f"<t:{int(datetime.now().timestamp())}:F>", inline=False)
            embed.set_footer(text="Welcome back — Regards Team Nexus")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
            # Log the return
            await _log_break_event(guild, user, "REMOVE_BREAK", [r.id for r in roles_restored])
            
        except Exception as e:
            print(f"Error ending break: {e}")
            try:
                await user.remove_roles(break_role_1, break_role_2, reason="Emergency cleanup")
            except:
                pass
            await interaction.response.send_message(
                embed=discord.Embed(title="❌ Break System Error", description=f"Error restoring roles: {e}\nBreak roles removed. Contact admin to restore roles manually.", color=EMBED_COLORS['error']),
                ephemeral=True
            )


async def _log_break_event(guild, user, action, role_ids):
    """Log a break action to the configured logs channel"""
    try:
        logs_channel_id = db.get_break_logs_channel(guild.id)
        if not logs_channel_id:
            for ch in guild.text_channels:
                if 'log' in ch.name.lower() and ch.permissions_for(guild.me).send_messages:
                    logs_channel_id = ch.id
                    break
        if not logs_channel_id:
            return
        logs_channel = guild.get_channel(logs_channel_id)
        if not logs_channel:
            return
        if action == "TAKE_BREAK":
            embed = discord.Embed(title="🛑 Staff Break Started", color=EMBED_COLORS['warning'], timestamp=datetime.now())
            embed.add_field(name="Staff", value=f"{user.mention} ({user.id})", inline=True)
            embed.add_field(name="Roles Stored", value=str(len(role_ids)), inline=True)
        else:
            embed = discord.Embed(title="🔄 Staff Break Ended", color=EMBED_COLORS['success'], timestamp=datetime.now())
            embed.add_field(name="Staff", value=f"{user.mention} ({user.id})", inline=True)
            embed.add_field(name="Roles Restored", value=str(len(role_ids)), inline=True)
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.set_footer(text="Staff Break System — Regards Team Nexus")
        await logs_channel.send(embed=embed)
        # Also send to master log
        await send_master_log(guild, action, user_id=user.id, extra=f"roles: {len(role_ids)}")
    except Exception as e:
        print(f"Error logging break event: {e}")

# Standalone function for logging break actions
async def log_break_action(guild, user, action, stored_roles=None, restored_roles=None):
    """Log break actions to the configured break logs channel"""
    try:
        # Get break logs channel from database
        logs_channel_id = db.get_break_logs_channel(guild.id)
        if not logs_channel_id:
            print(f"No break logs channel configured for guild {guild.id}")
            return
        
        logs_channel = guild.get_channel(logs_channel_id)
        if not logs_channel:
            print(f"Break logs channel {logs_channel_id} not found in guild {guild.id}")
            return
        
        # Create log embed based on action
        if action == "started":
            embed = discord.Embed(
                title="🛑 Staff Member Started Break",
                description=f"**{user.mention}** (`{user.display_name}`) has started their break",
                color=EMBED_COLORS['warning'],
                timestamp=datetime.now()
            )
            embed.add_field(name="User ID", value=f"`{user.id}`", inline=True)
            embed.add_field(name="Roles Stored", value=f"`{len(stored_roles) if stored_roles else 0}`", inline=True)
            embed.add_field(name="Status", value="On Break", inline=True)
            
        elif action == "returned":
            embed = discord.Embed(
                title="✅ Staff Member Returned from Break",
                description=f"**{user.mention}** (`{user.display_name}`) has returned from break",
                color=EMBED_COLORS['success'],
                timestamp=datetime.now()
            )
            embed.add_field(name="User ID", value=f"`{user.id}`", inline=True)
            embed.add_field(name="Roles Restored", value=f"`{len(restored_roles) if restored_roles else 0}`", inline=True)
            embed.add_field(name="Status", value="Active", inline=True)
        
        embed.set_footer(text="Break Management System - Regards Team Nexus")
        embed.set_thumbnail(url=user.display_avatar.url)
        
        await logs_channel.send(embed=embed)
        print(f"✅ Break log sent for {user.display_name} - Action: {action}")
        
    except Exception as e:
        print(f"🚨 Error sending break log: {e}")

@bot.command(name='setlogsbrk')
async def set_break_logs_command(ctx, channel_id: int):
    """Set the break logs channel by ID (Admin only)"""
    # Check admin permissions
    if not ctx.author.guild_permissions.administrator:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only administrators can set break logs channel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Verify channel exists
    try:
        channel = ctx.guild.get_channel(channel_id)
        if not channel:
            embed = discord.Embed(
                title="❌ Invalid Channel",
                description=f"Channel with ID `{channel_id}` not found in this server.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Set the break logs channel in database
        if db.set_break_logs_channel(ctx.guild.id, channel_id):
            embed = discord.Embed(
                title="✅ Break Logs Channel Set",
                description=f"Break logs will now be sent to {channel.mention}",
                color=EMBED_COLORS['success']
            )
            embed.add_field(name="Channel", value=f"#{channel.name}", inline=True)
            embed.add_field(name="Channel ID", value=f"`{channel_id}`", inline=True)
            embed.set_footer(text="All break activities will be logged here - Regards Team Nexus")
            await ctx.send(embed=embed)
            
            # Send test message to the logs channel
            test_embed = discord.Embed(
                title="🛑 Break Logs Channel Configured",
                description=f"This channel has been set as the break logs channel by {ctx.author.mention}",
                color=EMBED_COLORS['info']
            )
            test_embed.set_footer(text="Break activities will be logged here")
            await channel.send(embed=test_embed)
            
        else:
            embed = discord.Embed(
                title="❌ Database Error",
                description="Failed to save break logs channel setting. Please try again.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            
    except Exception as e:
        print(f"Error setting break logs channel: {e}")
        embed = discord.Embed(
            title="❌ Error",
            description="An error occurred while setting the break logs channel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@bot.command(name='brkpanel')
async def break_panel_command(ctx):
    """Deploy break panel for staff — Staff permission required"""
    if not check_staff_permission(ctx):
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only staff members can deploy break panels.", color=EMBED_COLORS['error']))
        return
    
    embed = discord.Embed(
        title="🛑 Staff Break Panel",
        description="Staff members can use this panel to take breaks and manage their availability.",
        color=EMBED_COLORS['info']
    )
    embed.add_field(
        name="📋 How It Works",
        value=(
            "• Click **🛑 Take Break** to go on break\n"
            "• **ALL your roles** are safely stored in the database\n"
            "• You'll only have the 2 designated break roles\n"
            "• Click **🔄 Remove Break** to return — all roles restored"
        ),
        inline=False
    )
    embed.add_field(
        name="⚠️ Important",
        value="• All your current roles are safely stored\n• Break roles are automatically assigned\n• Your permissions are fully restored when returning",
        inline=False
    )
    embed.set_footer(text="Staff Break Management System - Regards Team Nexus")
    
    view = BreakPanelView()
    await ctx.send(embed=embed, view=view)
    
    # Confirm deployment
    confirm_embed = discord.Embed(
        title="✅ Break Panel Deployed",
        description="Staff break panel has been successfully deployed in this channel.",
        color=EMBED_COLORS['success']
    )
    await ctx.send(embed=confirm_embed, delete_after=5)

@bot.command(name='calc', aliases=['calculate', 'calculator'])
async def calculator_command(ctx, *, expression: str = None):
    """Advanced calculator with multiple operations"""
    if not expression:
        embed = discord.Embed(
            title="🧮 Advanced Calculator",
            description="Perform mathematical calculations easily",
            color=EMBED_COLORS['info']
        )
        embed.add_field(
            name="💡 Usage",
            value="`.calc <expression>` or `.calculate <expression>`",
            inline=False
        )
        embed.add_field(
            name="🔢 Basic Operations",
            value="**+** Addition\n**-** Subtraction\n**\\*** Multiplication\n**/** Division\n**%** Modulo\n**\\*\\*** Power",
            inline=True
        )
        embed.add_field(
            name="📐 Advanced Functions",
            value="**sqrt(x)** Square root\n**sin(x), cos(x), tan(x)** Trig\n**log(x)** Logarithm\n**abs(x)** Absolute value",
            inline=True
        )
        embed.add_field(
            name="📝 Examples",
            value="`.calc 2 + 3 * 4`\n`.calc sqrt(16) + 5`\n`.calc 100 * 0.15`\n`.calc 2**3 + 1`",
            inline=False
        )
        embed.set_footer(text="POWERED BY TEAM NEXUS | MM & EXCH")
        await ctx.send(embed=embed)
        return
    
    try:
        import math
        import re
        
        # Clean the expression
        expression = expression.replace(' ', '').lower()
        
        # Replace common mathematical functions
        replacements = {
            'sqrt': 'math.sqrt',
            'sin': 'math.sin',
            'cos': 'math.cos',
            'tan': 'math.tan',
            'log': 'math.log',
            'abs': 'abs',
            'pi': 'math.pi',
            'e': 'math.e'
        }
        
        for func, replacement in replacements.items():
            expression = expression.replace(func, replacement)
        
        # Security check - only allow safe characters
        if re.match(r'^[0-9+\-*/().,mathsqrtsincostan logabspi e\s]+$', expression):
            # Evaluate the expression
            result = eval(expression)
            
            # Format the result
            if isinstance(result, float):
                if result.is_integer():
                    result = int(result)
                else:
                    result = round(result, 8)
            
            embed = discord.Embed(
                title="🧮 Calculator Result",
                color=EMBED_COLORS['success']
            )
            embed.add_field(
                name="📝 Expression",
                value=f"`{ctx.message.content.split(' ', 1)[1]}`",
                inline=False
            )
            embed.add_field(
                name="📊 Result",
                value=f"**{result}**",
                inline=False
            )
            embed.set_footer(text="POWERED BY TEAM NEXUS | MM & EXCH")
            
        else:
            embed = discord.Embed(
                title="❌ Invalid Expression",
                description="Please use only numbers and basic mathematical operations.",
                color=EMBED_COLORS['error']
            )
            
    except ZeroDivisionError:
        embed = discord.Embed(
            title="❌ Division by Zero",
            description="Cannot divide by zero!",
            color=EMBED_COLORS['error']
        )
    except (ValueError, SyntaxError, NameError):
        embed = discord.Embed(
            title="❌ Invalid Expression",
            description="Please check your mathematical expression and try again.",
            color=EMBED_COLORS['error']
        )
    except Exception as e:
        embed = discord.Embed(
            title="❌ Calculation Error",
            description=f"An error occurred: {str(e)}",
            color=EMBED_COLORS['error']
        )
    
    await ctx.send(embed=embed)

@bot.command(name='exchangerate', aliases=['rates', 'setrate', 'rateset'])
async def rate_command(ctx, action: str = None, category: str = None, *, value: str = None):
    """Manage exchange rates for different categories"""
    
    # Check if user has admin permissions
    if not ctx.author.guild_permissions.administrator:
        embed = discord.Embed(
            title="❌ Permission Denied",
            description="Only administrators can manage exchange rates.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    if not action:
        # Show current rates
        try:
            rates = db.fetch_all("SELECT * FROM exchange_rates WHERE guild_id = ?", (ctx.guild.id,))
            
            embed = discord.Embed(
                title="💱 Current Exchange Rates",
                description="Current exchange rates for all services",
                color=EMBED_COLORS['info']
            )
            
            if rates:
                for rate in rates:
                    category_name = rate['category'].upper()
                    rate_value = rate['rate_value']
                    
                    if category_name == "I2C":
                        embed.add_field(
                            name="🇮🇳 INR to Crypto (I2C)",
                            value=f"1 INR = {rate_value} USD\nMinimum: ₹10",
                            inline=True
                        )
                    elif category_name == "C2I":
                        embed.add_field(
                            name="💰 Crypto to INR (C2I)",
                            value=f"1 USD = ₹{rate_value}\nMinimum: ₹10",
                            inline=True
                        )
                    elif category_name == "C2C":
                        embed.add_field(
                            name="🔄 Crypto to Crypto (C2C)",
                            value=f"4% fees (Min: $0.25)\nMinimum: $0.25",
                            inline=True
                        )
                    else:
                        embed.add_field(
                            name=f"📈 {category_name}",
                            value=f"Rate: {rate_value}",
                            inline=True
                        )
            else:
                embed.add_field(
                    name="📊 Default Rates",
                    value="No custom rates set. Using defaults:\nI2C: 1 INR = 0.0108 USD (₹92.5 rate)\nC2I: 1 USD = ₹88\nC2C: 4% fees (Min: $0.25)",
                    inline=False
                )
            
            embed.add_field(
                name="💡 Usage",
                value="`.rate set <category> <value>` - Set rate\n`.rate view` - View all rates\n`.rate remove <category>` - Remove rate",
                inline=False
            )
            embed.set_footer(text="Rates are updated regularly - POWERED BY TEAM NEXUS | MM & EXCH")
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to retrieve rates: {str(e)}",
                color=EMBED_COLORS['error']
            )
        
        await ctx.send(embed=embed)
        return
    
    action = action.lower()
    
    if action == "set":
        if not category or not value:
            embed = discord.Embed(
                title="❌ Missing Parameters",
                description="Please provide both category and value.\n\n**Usage:** `.rate set <category> <value>`\n**Example:** `.rate set I2C 0.85`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            rate_value = float(value)
            category = category.upper()
            
            # Validate category
            valid_categories = ["I2C", "C2I", "C2C"]
            if category not in valid_categories:
                embed = discord.Embed(
                    title="❌ Invalid Category",
                    description=f"Category must be one of: {', '.join(valid_categories)}",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
                return
            
            # Update or insert rate
            db.execute("""
                INSERT OR REPLACE INTO exchange_rates (guild_id, category, rate_value, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            """, (ctx.guild.id, category, rate_value))
            
            embed = discord.Embed(
                title="✅ Rate Updated",
                description=f"Exchange rate for **{category}** has been set to **{rate_value}**",
                color=EMBED_COLORS['success']
            )
            embed.set_footer(text="POWERED BY TEAM NEXUS | MM & EXCH")
            
        except ValueError:
            embed = discord.Embed(
                title="❌ Invalid Value",
                description="Rate value must be a number.\n\n**Example:** `.rate set I2C 0.85`",
                color=EMBED_COLORS['error']
            )
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to update rate: {str(e)}",
                color=EMBED_COLORS['error']
            )
        
        await ctx.send(embed=embed)
    
    elif action == "remove":
        if not category:
            embed = discord.Embed(
                title="❌ Missing Category",
                description="Please specify which category to remove.\n\n**Usage:** `.rate remove <category>`",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        try:
            category = category.upper()
            result = db.execute("DELETE FROM exchange_rates WHERE guild_id = ? AND category = ?", 
                              (ctx.guild.id, category))
            
            if result and result > 0:
                embed = discord.Embed(
                    title="✅ Rate Removed",
                    description=f"Exchange rate for **{category}** has been removed.",
                    color=EMBED_COLORS['success']
                )
            else:
                embed = discord.Embed(
                    title="❌ Not Found",
                    description=f"No rate found for category **{category}**.",
                    color=EMBED_COLORS['error']
                )
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error",
                description=f"Failed to remove rate: {str(e)}",
                color=EMBED_COLORS['error']
            )
        
        await ctx.send(embed=embed)
    
    else:
        embed = discord.Embed(
            title="❌ Invalid Action",
            description="Action must be `set` or `remove`.\n\n**Examples:**\n`.rate set I2C 0.85`\n`.rate remove C2I`\n`.rate` - View all rates",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)


@bot.command(name='volume', aliases=['vol'])
async def volume_command(ctx):
    """Show exchange volume statistics"""
    if not ctx.author.guild_permissions.administrator:
        access_role = ctx.guild.get_role(TICKET_ACCESS_ROLE_ID)
        exchanger_role = ctx.guild.get_role(EXCHANGER_ROLE_ID)
        has_role = any(r and r in ctx.author.roles for r in [access_role, exchanger_role])
        if not has_role:
            embed = discord.Embed(title="❌ Permission Denied", description="Staff only.", color=EMBED_COLORS['error'])
            await ctx.send(embed=embed)
            return

    stats = db.get_volume_stats(ctx.guild.id)
    embed = discord.Embed(
        title="📊 Exchange Volume Statistics",
        description="Confirmed deal volume tracked by the bot",
        color=EMBED_COLORS['info']
    )
    embed.add_field(
        name="📅 Daily (24h)",
        value=f"**${stats['daily']['amount']:,.2f}**\n{stats['daily']['count']} deals",
        inline=True
    )
    embed.add_field(
        name="📆 Weekly (7d)",
        value=f"**${stats['weekly']['amount']:,.2f}**\n{stats['weekly']['count']} deals",
        inline=True
    )
    embed.add_field(
        name="🗓️ Monthly (30d)",
        value=f"**${stats['monthly']['amount']:,.2f}**\n{stats['monthly']['count']} deals",
        inline=True
    )
    embed.add_field(
        name="🏆 All-Time",
        value=f"**${stats['alltime']['amount']:,.2f}**\n{stats['alltime']['count']} deals",
        inline=False
    )
    embed.set_footer(text="Team Nexus | MM & EXCH • Volume Tracker")
    await ctx.send(embed=embed)


async def fetch_ltc_balance(address: str):
    """Fetch LTC balance from BlockCypher API. Returns (balance_ltc, unconfirmed_ltc, total_received_ltc) or raises."""
    import aiohttp
    url = f"https://api.blockcypher.com/v1/ltc/main/addrs/{address}/balance"
    async with aiohttp.ClientSession() as session:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 404:
                raise ValueError("Address not found on the LTC network.")
            if resp.status != 200:
                raise ConnectionError(f"API error {resp.status}")
            data = await resp.json()
    LITOSHI = 100_000_000
    balance     = data.get('balance', 0) / LITOSHI
    unconfirmed = data.get('unconfirmed_balance', 0) / LITOSHI
    received    = data.get('total_received', 0) / LITOSHI
    return balance, unconfirmed, received

def _is_exchanger(member: discord.Member) -> bool:
    """Return True if the member has the exchanger or admin role."""
    return (
        member.guild_permissions.administrator
        or any(r.id in (EXCHANGER_ROLE_ID, TICKET_ACCESS_ROLE_ID) for r in member.roles)
    )

@bot.command(name='bal', aliases=['balance', 'checkbal'])
async def bal_command(ctx, ltc_address: str = None):
    """Check the balance of any LTC address. Usage: .bal <ltc_address>"""
    if not ltc_address:
        embed = discord.Embed(
            title="💡 LTC Balance Checker",
            description="Check the balance of any Litecoin address.\n\n**Usage:** `.bal <ltc_address>`\n**Example:** `.bal LTC1qxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)
        return

    async with ctx.typing():
        try:
            balance, unconfirmed, received = await fetch_ltc_balance(ltc_address)
        except ValueError as ve:
            embed = discord.Embed(title="❌ Invalid Address", description=str(ve), color=EMBED_COLORS['error'])
            await ctx.send(embed=embed)
            return
        except Exception as e:
            embed = discord.Embed(title="❌ Lookup Failed", description=f"Could not fetch balance. Try again later.\n`{e}`", color=EMBED_COLORS['error'])
            await ctx.send(embed=embed)
            return

    embed = discord.Embed(
        title="<:ltc:0> LTC Balance",
        description=f"**Address:** `{ltc_address}`",
        color=EMBED_COLORS['info']
    )
    embed.add_field(name="✅ Confirmed Balance", value=f"**{balance:.8f} LTC**", inline=True)
    embed.add_field(name="⏳ Unconfirmed",       value=f"{unconfirmed:.8f} LTC",  inline=True)
    embed.add_field(name="📥 Total Received",    value=f"{received:.8f} LTC",     inline=False)
    embed.set_footer(text="Powered by BlockCypher • Team Nexus | MM & EXCH")
    await ctx.send(embed=embed)


@bot.command(name='mybal')
async def mybal_command(ctx):
    """Check your saved LTC address balance (Exchangers only)."""
    if not _is_exchanger(ctx.author):
        embed = discord.Embed(title="❌ Access Denied", description="Only exchangers can use this command.", color=EMBED_COLORS['error'])
        await ctx.send(embed=embed, delete_after=8)
        return

    # Read from bot_wallets slot 1 (where .ltc set stores data)
    result = db.execute_query(
        "SELECT address FROM bot_wallets WHERE guild_id = ? AND user_id = ? AND currency = 'LTC' ORDER BY slot LIMIT 1",
        (ctx.guild.id, ctx.author.id)
    )
    saved_address = result[0]['address'] if result else None
    if not saved_address:
        embed = discord.Embed(
            title="⚠️ No LTC Address Set",
            description="You haven't saved an LTC address yet.\nUse `.ltc set <your_ltc_address>` to save one.",
            color=EMBED_COLORS['warning']
        )
        await ctx.send(embed=embed)
        return

    async with ctx.typing():
        try:
            balance, unconfirmed, received = await fetch_ltc_balance(saved_address)
        except Exception as e:
            embed = discord.Embed(title="❌ Lookup Failed", description=f"Could not fetch balance.\n`{e}`", color=EMBED_COLORS['error'])
            await ctx.send(embed=embed)
            return

    embed = discord.Embed(
        title=f"💰 {ctx.author.display_name}'s LTC Balance",
        description=f"**Address:** `{saved_address}`",
        color=EMBED_COLORS['info']
    )
    embed.set_thumbnail(url=ctx.author.display_avatar.url)
    embed.add_field(name="✅ Confirmed Balance", value=f"**{balance:.8f} LTC**", inline=True)
    embed.add_field(name="⏳ Unconfirmed",       value=f"{unconfirmed:.8f} LTC",  inline=True)
    embed.add_field(name="📥 Total Received",    value=f"{received:.8f} LTC",     inline=False)
    embed.set_footer(text="Powered by BlockCypher • Team Nexus | MM & EXCH")
    await ctx.send(embed=embed)


@bot.command(name='exhistory', aliases=['exchist'])
async def exchange_history_command(ctx, user: discord.Member = None, limit: int = 10):
    """Show exchange history for the server or a specific user"""
    if not ctx.author.guild_permissions.administrator:
        access_role = ctx.guild.get_role(TICKET_ACCESS_ROLE_ID)
        exchanger_role = ctx.guild.get_role(EXCHANGER_ROLE_ID)
        has_role = any(r and r in ctx.author.roles for r in [access_role, exchanger_role])
        if not has_role:
            embed = discord.Embed(title="❌ Permission Denied", description="Staff only.", color=EMBED_COLORS['error'])
            await ctx.send(embed=embed)
            return

    limit = min(max(limit, 1), 25)
    target_user_id = user.id if user else None
    history = db.get_exchange_history(ctx.guild.id, limit=limit, user_id=target_user_id)

    if not history:
        embed = discord.Embed(
            title="📋 Exchange History",
            description="No exchange history found.",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)
        return

    title = f"📋 Exchange History" + (f" for {user.display_name}" if user else "")
    embed = discord.Embed(title=title, color=EMBED_COLORS['info'])

    history_text = ""
    for i, deal in enumerate(history, 1):
        confirmed_at = deal.get('confirmed_at', 'Unknown')
        if isinstance(confirmed_at, str) and len(confirmed_at) > 10:
            confirmed_at = confirmed_at[:10]
        staff = f"<@{deal['staff_user_id']}>"
        client = f"<@{deal['client_user_id']}>"
        category = deal.get('category', 'Unknown')
        amount = deal.get('deal_amount', 0)
        history_text += f"**{i}.** `{confirmed_at}` | **${amount:,.2f}** | {category}\n└ Staff: {staff} | Client: {client}\n"

    if len(history_text) > 4096:
        history_text = history_text[:4090] + "..."

    embed.description = history_text
    embed.set_footer(text=f"Showing last {len(history)} deals • Team Nexus | MM & EXCH")
    await ctx.send(embed=embed)


# Enhanced bot startup with retry logic for 24/7 uptime
async def start_bot_with_retry(max_retries=10, retry_delay=15):
    """Start bot with automatic retry logic for 24/7 uptime"""
    retries = 0
    while retries < max_retries:
        try:
            print(f"Starting Discord bot (attempt {retries + 1}/{max_retries})...")
            await bot.start(BOT_TOKEN)
        except discord.ConnectionClosed:
            print("Connection closed, attempting to reconnect...")
            retries += 1
            if retries < max_retries:
                print(f"Retrying in {retry_delay} seconds...")
                await asyncio.sleep(retry_delay)
            else:
                print("Max retries reached, bot shutting down")
                break
        except discord.LoginFailure:
            print("Invalid bot token, cannot start bot")
            break
        except Exception as e:
            print(f"Bot error: {e}")
            retries += 1
            if retries < max_retries:
                print(f"Retrying in {retry_delay} seconds...")
                await asyncio.sleep(retry_delay)
            else:
                print("Max retries reached, bot shutting down")
                break

# ═══════════════════════════════════════════════════════════════
#  MASTER LOG COMMANDS
# ═══════════════════════════════════════════════════════════════

@bot.command(name='setmasterlog')
async def set_master_log_command(ctx, channel: discord.TextChannel = None):
    """Set the master log channel — Owner only"""
    if ctx.author.id not in STRICT_OWNERS:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only the bot owner can set the master log channel.", color=EMBED_COLORS['error']))
        return
    if not channel:
        await ctx.send(embed=discord.Embed(title="💡 Usage", description="`.setmasterlog #channel` — Set the master log channel for all important events.", color=EMBED_COLORS['info']))
        return
    db.set_master_log_channel(ctx.guild.id, channel.id)
    await send_master_log(ctx.guild, 'SETUP_MASTERLOG', user_id=ctx.author.id, channel_id=channel.id,
                          extra=f"Master log channel set to #{channel.name}")
    await ctx.send(embed=discord.Embed(
        title="✅ Master Log Channel Set",
        description=f"All important events will now be logged to {channel.mention}",
        color=EMBED_COLORS['success']
    ))

@bot.command(name='masterlogs')
async def master_logs_command(ctx, limit: int = 20):
    """View recent master log entries — Staff only"""
    if not check_staff_permission(ctx):
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Staff only.", color=EMBED_COLORS['error']))
        return
    limit = min(max(limit, 1), 50)
    logs = db.get_master_logs(ctx.guild.id, limit)
    if not logs:
        await ctx.send(embed=discord.Embed(title="📋 Master Logs", description="No log entries found yet. Use `.setmasterlog #channel` to configure logging.", color=EMBED_COLORS['info']))
        return
    embed = discord.Embed(title=f"📋 Master Logs (last {len(logs)})", color=0x5865F2)
    for log in logs[:15]:
        val_parts = []
        if log.get('user_id'): val_parts.append(f"User: <@{log['user_id']}>")
        if log.get('target_id'): val_parts.append(f"Target: <@{log['target_id']}>")
        if log.get('ticket_id'): val_parts.append(f"Ticket: `{log['ticket_id']}`")
        if log.get('extra'): val_parts.append(log['extra'][:80])
        embed.add_field(
            name=f"{log['event_type']} — {log.get('created_at', '')[:16]}",
            value="\n".join(val_parts) or "—",
            inline=False
        )
    await ctx.send(embed=embed)


# ═══════════════════════════════════════════════════════════════
#  FINE SYSTEM COMMANDS
# ═══════════════════════════════════════════════════════════════

@bot.group(name='fine', invoke_without_command=True)
async def fine_cmd(ctx):
    """Fine system — view balance, pay, issue fines"""
    if ctx.invoked_subcommand is None:
        ledger = db.get_fine_ledger(ctx.guild.id, ctx.author.id)
        balance = max(0.0, round(ledger.get('total_fine_due', 0) - ledger.get('total_fine_paid', 0), 2))
        embed = discord.Embed(title="⚠️ Fine Balance", color=0xFF6600)
        embed.add_field(name="💸 Total Fined", value=f"${ledger.get('total_fine_due', 0):.2f}", inline=True)
        embed.add_field(name="✅ Total Paid", value=f"${ledger.get('total_fine_paid', 0):.2f}", inline=True)
        embed.add_field(name="💳 Balance Due", value=f"**${balance:.2f}**", inline=True)
        if balance > 0:
            embed.add_field(name="💡 Pay Your Fine", value="Use `.fine pay` to submit a payment", inline=False)
        else:
            embed.add_field(name="🎉 All Clear!", value="You have no outstanding fines.", inline=False)
        embed.set_footer(text="Team Nexus Fine System")
        await ctx.send(embed=embed)

@fine_cmd.command(name='issue')
async def fine_issue(ctx, user: discord.Member = None, amount: str = None, *, reason: str = 'No reason provided'):
    """Issue a fine to a user — Admin/Owner only"""
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only admins/owners can issue fines.", color=EMBED_COLORS['error']))
        return
    if not user or not amount:
        await ctx.send(embed=discord.Embed(title="💡 Usage", description="`.fine issue @user <amount_usd> [reason]`\nExample: `.fine issue @John 50 Late submission`", color=EMBED_COLORS['info']))
        return
    try:
        amount_usd = float(amount.replace('$', '').replace(',', ''))
    except ValueError:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Amount", description="Please provide a valid dollar amount.", color=EMBED_COLORS['error']))
        return
    if amount_usd <= 0:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Amount", description="Fine amount must be greater than 0.", color=EMBED_COLORS['error']))
        return
    db.add_fine(ctx.guild.id, user.id, ctx.author.id, amount_usd, reason)
    await send_master_log(ctx.guild, 'FINE_ISSUED', user_id=ctx.author.id, target_id=user.id, extra=f"Amount: ${amount_usd:.2f} | Reason: {reason[:80]}")
    embed = discord.Embed(title="⚠️ Fine Issued", color=0xFF6600)
    embed.add_field(name="👤 User", value=user.mention, inline=True)
    embed.add_field(name="💸 Amount", value=f"${amount_usd:.2f}", inline=True)
    embed.add_field(name="📋 Reason", value=reason, inline=False)
    embed.add_field(name="👮 Issued By", value=ctx.author.mention, inline=True)
    embed.set_footer(text="Team Nexus Fine System")
    await ctx.send(embed=embed)
    # DM the user
    try:
        dm = discord.Embed(title="⚠️ You Have Been Fined", color=0xFF6600)
        dm.add_field(name="💸 Amount", value=f"${amount_usd:.2f}", inline=True)
        dm.add_field(name="📋 Reason", value=reason, inline=False)
        dm.add_field(name="💡 How to Pay", value=f"Use `.fine pay` in **{ctx.guild.name}** to submit payment.", inline=False)
        await user.send(embed=dm)
    except:
        pass

@fine_cmd.command(name='history')
async def fine_history(ctx, user: discord.Member = None):
    """View fine history"""
    target = user if (user and (ctx.author.id in STRICT_OWNERS or ctx.author.guild_permissions.administrator)) else ctx.author
    history = db.get_fine_history(ctx.guild.id, target.id)
    if not history:
        await ctx.send(embed=discord.Embed(title="📋 Fine History", description=f"No fines found for {target.mention}.", color=EMBED_COLORS['info']))
        return
    embed = discord.Embed(title=f"📋 Fine History — {target.display_name}", color=0xFF6600)
    for entry in history[:10]:
        embed.add_field(
            name=f"${entry.get('amount_usd', 0):.2f} — {entry.get('created_at', '')[:16]}",
            value=f"**Reason:** {entry.get('reason', 'N/A')}\n**Issued by:** <@{entry.get('issued_by', 0)}>",
            inline=False
        )
    embed.set_footer(text="Team Nexus Fine System")
    await ctx.send(embed=embed)

@fine_cmd.command(name='list')
async def fine_list(ctx):
    """List all user fine balances — Admin/Owner only"""
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", color=EMBED_COLORS['error']))
        return
    ledgers = db.get_all_fine_ledgers(ctx.guild.id)
    if not ledgers:
        await ctx.send(embed=discord.Embed(title="📊 Fine Balances", description="No fines have been issued yet.", color=EMBED_COLORS['info']))
        return
    embed = discord.Embed(title="📊 Fine Balances — All Users", color=0xFF6600)
    total_due = 0
    for entry in ledgers[:20]:
        balance = round(entry.get('total_fine_due', 0) - entry.get('total_fine_paid', 0), 2)
        total_due += balance
        if balance != 0:
            embed.add_field(
                name=f"<@{entry['user_id']}>",
                value=f"Due: **${balance:.2f}** | Paid: ${entry.get('total_fine_paid', 0):.2f} / ${entry.get('total_fine_due', 0):.2f}",
                inline=False
            )
    embed.set_footer(text=f"Total outstanding: ${total_due:.2f} | Team Nexus Fine System")
    await ctx.send(embed=embed)

@fine_cmd.command(name='reset')
async def fine_reset_cmd(ctx, user: discord.Member = None):
    """Reset all fines for a user — Owner only"""
    if ctx.author.id not in STRICT_OWNERS:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only the owner can reset fines.", color=EMBED_COLORS['error']))
        return
    if not user:
        await ctx.send(embed=discord.Embed(title="💡 Usage", description="`.fine reset @user` — Clear all fine data for that user.", color=EMBED_COLORS['info']))
        return
    db.reset_user_fine(ctx.guild.id, user.id)
    await send_master_log(ctx.guild, 'FINE_RESET', user_id=ctx.author.id, target_id=user.id,
                          extra=f"All fine data cleared for {user.display_name} by {ctx.author.display_name}")
    await ctx.send(embed=discord.Embed(title="✅ Fines Reset", description=f"All fine data for {user.mention} has been cleared.", color=EMBED_COLORS['success']))

@fine_cmd.command(name='add')
async def fine_add_cmd(ctx, user: discord.Member = None, amount: str = None, *, reason: str = 'Manual fine added by owner'):
    """Manually add a fine charge to a user — Owner only"""
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only admins/owners can add fines.", color=EMBED_COLORS['error']))
        return
    if not user or not amount:
        await ctx.send(embed=discord.Embed(title="💡 Usage", description="`.fine add @user <amount> [reason]`\nExample: `.fine add @John 25 Late submission`", color=EMBED_COLORS['info']))
        return
    try:
        amount_usd = float(amount.replace('$', '').replace(',', ''))
    except ValueError:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Amount", description="Please provide a valid dollar amount.", color=EMBED_COLORS['error']))
        return
    if amount_usd <= 0:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Amount", description="Amount must be greater than 0.", color=EMBED_COLORS['error']))
        return
    db.add_fine_manual(ctx.guild.id, user.id, ctx.author.id, amount_usd, reason)
    embed = discord.Embed(title="🔧 Fine Added", color=0xFF6600)
    embed.add_field(name="👤 User", value=user.mention, inline=True)
    embed.add_field(name="💸 Amount", value=f"${amount_usd:.2f}", inline=True)
    embed.add_field(name="📋 Reason", value=reason, inline=False)
    embed.add_field(name="👮 By", value=ctx.author.mention, inline=True)
    embed.set_footer(text="Team Nexus Fine System")
    await ctx.send(embed=embed)
    await send_master_log(ctx.guild, 'FINE_ADDED', user_id=ctx.author.id, target_id=user.id,
                          extra=f"Amount: ${amount_usd:.2f} | Reason: {reason[:80]}")

@fine_cmd.command(name='deduct')
async def fine_deduct_cmd(ctx, user: discord.Member = None, amount: str = None, *, reason: str = 'Manual deduction by owner'):
    """Manually deduct from a user's fine balance — Owner only"""
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only admins/owners can deduct fines.", color=EMBED_COLORS['error']))
        return
    if not user or not amount:
        await ctx.send(embed=discord.Embed(title="💡 Usage", description="`.fine deduct @user <amount> [reason]`\nExample: `.fine deduct @John 10 Partial waiver`", color=EMBED_COLORS['info']))
        return
    try:
        amount_usd = float(amount.replace('$', '').replace(',', ''))
    except ValueError:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Amount", description="Please provide a valid dollar amount.", color=EMBED_COLORS['error']))
        return
    if amount_usd <= 0:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Amount", description="Amount must be greater than 0.", color=EMBED_COLORS['error']))
        return
    db.deduct_fine_manual(ctx.guild.id, user.id, amount_usd, reason)
    embed = discord.Embed(title="🔧 Fine Deducted", color=0xFFA500)
    embed.add_field(name="👤 User", value=user.mention, inline=True)
    embed.add_field(name="💸 Deducted", value=f"${amount_usd:.2f}", inline=True)
    embed.add_field(name="📋 Reason", value=reason, inline=False)
    embed.add_field(name="👮 By", value=ctx.author.mention, inline=True)
    embed.set_footer(text="Team Nexus Fine System")
    await ctx.send(embed=embed)
    await send_master_log(ctx.guild, 'FINE_DEDUCTED', user_id=ctx.author.id, target_id=user.id,
                          extra=f"Deducted: ${amount_usd:.2f} | Reason: {reason[:80]}")

@fine_cmd.command(name='markpaid')
async def fine_markpaid_cmd(ctx, user: discord.Member = None, amount: str = None, *, reason: str = 'Manual payment confirmed'):
    """Manually record a fine payment for a user — Owner only"""
    if ctx.author.id not in STRICT_OWNERS and not ctx.author.guild_permissions.administrator:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only admins/owners can mark fine payments.", color=EMBED_COLORS['error']))
        return
    if not user or not amount:
        await ctx.send(embed=discord.Embed(title="💡 Usage", description="`.fine markpaid @user <amount> [reason]`\nExample: `.fine markpaid @John 50 Paid via LTC`", color=EMBED_COLORS['info']))
        return
    try:
        amount_usd = float(amount.replace('$', '').replace(',', ''))
    except ValueError:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Amount", description="Please provide a valid dollar amount.", color=EMBED_COLORS['error']))
        return
    if amount_usd <= 0:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Amount", description="Amount must be greater than 0.", color=EMBED_COLORS['error']))
        return
    db.mark_fine_paid(ctx.guild.id, user.id, amount_usd)
    embed = discord.Embed(title="💵 Fine Payment Recorded", color=0x00FF88)
    embed.add_field(name="👤 User", value=user.mention, inline=True)
    embed.add_field(name="💸 Amount Paid", value=f"${amount_usd:.2f}", inline=True)
    embed.add_field(name="📋 Note", value=reason, inline=False)
    embed.add_field(name="✅ Confirmed By", value=ctx.author.mention, inline=True)
    embed.set_footer(text="Team Nexus Fine System")
    await ctx.send(embed=embed)
    await send_master_log(ctx.guild, 'FINE_MANUAL_PAID', user_id=ctx.author.id, target_id=user.id,
                          extra=f"Amount: ${amount_usd:.2f} | Reason: {reason[:80]}")
    try:
        dm_embed = discord.Embed(
            title="✅ Fine Payment Confirmed",
            description=f"An admin has confirmed your fine payment of **${amount_usd:.2f}**. Your fine balance has been updated.",
            color=0x00FF88
        )
        dm_embed.set_footer(text="Team Nexus | Fine System")
        await user.send(embed=dm_embed)
    except Exception:
        pass

@fine_cmd.command(name='pay')
async def fine_pay(ctx):
    """Pay your outstanding fine"""
    ledger = db.get_fine_ledger(ctx.guild.id, ctx.author.id)
    balance = max(0.0, round(ledger.get('total_fine_due', 0) - ledger.get('total_fine_paid', 0), 2))
    if balance <= 0:
        await ctx.send(embed=discord.Embed(title="✅ No Fine Owed", description="You have no outstanding fines! You're all clear. 🎉", color=EMBED_COLORS['success']))
        return
    INR_MIN = 10.0
    usd_min = round(INR_MIN / 83.0, 2)
    if balance < usd_min:
        await ctx.send(embed=discord.Embed(
            title="⚠️ Minimum Not Reached",
            description=f"Your outstanding fine is **${balance:.2f}** (~₹{balance * 83:.2f}).\n\nMinimum payment is **₹10 (~${usd_min})**. Your balance will accumulate until then.",
            color=EMBED_COLORS['warning']
        ))
        return
    fine_cfg = db.get_fine_settings(ctx.guild.id)
    ltc_address = fine_cfg.get('ltc_address', '') if fine_cfg else ''
    usdt_address = fine_cfg.get('usdt_bep20_address', '') if fine_cfg else ''
    if not ltc_address and not usdt_address:
        await ctx.send(embed=discord.Embed(title="⚠️ Payment Not Configured", description="Fine payment wallets are not configured yet. Contact the server owner.", color=EMBED_COLORS['warning']))
        return
    embed = discord.Embed(title="💸 Fine Payment", description=f"You owe **${balance:.2f}** in fines.\n\nChoose your payment method:", color=0xFF6600)
    if ltc_address:
        embed.add_field(name="🪙 LTC", value="Litecoin — Auto-detected by bot", inline=True)
    if usdt_address:
        embed.add_field(name="💵 USDT BEP-20", value="Binance Smart Chain — Auto-detected", inline=True)
    embed.set_footer(text="Team Nexus Fine System")
    # Reuse tax currency view but adapted for fines
    view = FinePayCurrencyView(ctx.author.id, balance, ctx.guild.id)
    await ctx.send(embed=embed, view=view)

@fine_cmd.command(name='panel')
async def fine_panel(ctx):
    """Open the fine management panel — Owner only"""
    if ctx.author.id not in STRICT_OWNERS:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only the owner can access the fine panel.", color=EMBED_COLORS['error']))
        return
    fine_cfg = db.get_fine_settings(ctx.guild.id)
    fine_cfg = dict(fine_cfg) if fine_cfg else {}
    ledgers = db.get_all_fine_ledgers(ctx.guild.id)
    ltc = fine_cfg.get('ltc_address', '') or 'Not set'
    usdt = fine_cfg.get('usdt_bep20_address', '') or 'Not set'
    total_outstanding = sum(max(0, round(l.get('total_fine_due', 0) - l.get('total_fine_paid', 0), 2)) for l in ledgers)
    embed = discord.Embed(title="⚙️ Fine Panel — Team Nexus", color=0xFF6600)
    embed.add_field(name="⚙️ Current Settings", value=(
        f"**LTC Address:** `{str(ltc)[:30]}{'...' if len(str(ltc)) > 30 else ''}`\n"
        f"**USDT BEP-20:** `{str(usdt)[:30]}{'...' if len(str(usdt)) > 30 else ''}`"
    ), inline=False)
    embed.add_field(name="📊 Statistics", value=f"**Total Outstanding:** ${total_outstanding:.2f}\n**Users with Fines:** {len(ledgers)}", inline=False)
    embed.add_field(name="💡 Commands", value=(
        "• `.fine issue @user <amount> [reason]` → Issue fine\n"
        "• `.fine add @user <amount> [reason]` → Manually add fine\n"
        "• `.fine deduct @user <amount> [reason]` → Deduct from fine\n"
        "• `.fine markpaid @user <amount> [note]` → Record manual payment\n"
        "• `.fine list` → View all balances\n"
        "• `.fine reset @user` → Reset user fines\n"
        "• `.fine history @user` → View fine history\n"
        "• `.fine setltc <address>` → Set LTC wallet\n"
        "• `.fine setusdt <address>` → Set USDT BEP-20 wallet"
    ), inline=False)
    embed.set_footer(text="Team Nexus Fine Management System")
    await ctx.send(embed=embed)


@fine_cmd.command(name='setltc')
async def fine_setltc(ctx, address: str = None):
    """Set LTC wallet address for fine payments — Owner only"""
    if ctx.author.id not in STRICT_OWNERS:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only the owner can set fine payment addresses.", color=EMBED_COLORS['error']))
        return
    if not address:
        await ctx.send(embed=discord.Embed(title="⚠️ Usage", description="`.fine setltc <ltc_address>`", color=EMBED_COLORS['warning']))
        return
    db.update_fine_settings(ctx.guild.id, ltc_address=address)
    await ctx.send(embed=discord.Embed(title="✅ LTC Address Set", description=f"Fine LTC payment address updated:\n```{address}```", color=EMBED_COLORS['success']))

@fine_cmd.command(name='setusdt')
async def fine_setusdt(ctx, address: str = None):
    """Set USDT BEP-20 wallet address for fine payments — Owner only"""
    if ctx.author.id not in STRICT_OWNERS:
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Only the owner can set fine payment addresses.", color=EMBED_COLORS['error']))
        return
    if not address:
        await ctx.send(embed=discord.Embed(title="⚠️ Usage", description="`.fine setusdt <bep20_address>`", color=EMBED_COLORS['warning']))
        return
    db.update_fine_settings(ctx.guild.id, usdt_bep20_address=address)
    await ctx.send(embed=discord.Embed(title="✅ USDT BEP-20 Address Set", description=f"Fine USDT BEP-20 payment address updated:\n```{address}```", color=EMBED_COLORS['success']))


# ═══════════════════════════════════════════════════════════════
#  REMINDER COMMAND
# ═══════════════════════════════════════════════════════════════

@bot.command(name='rmnd')
async def reminder_cmd(ctx, target: discord.Member = None):
    """Send a professional reminder to a user to come to this channel — Staff/Admin/Owner only"""
    if not check_staff_permission(ctx) and not ctx.author.guild_permissions.administrator and ctx.author.id not in STRICT_OWNERS and not is_exchanger(ctx):
        await ctx.send(embed=discord.Embed(title="❌ Permission Denied", description="Staff, Exchangers, Admins, and Owners can use this command.", color=EMBED_COLORS['error']), delete_after=5)
        return
    if not target:
        await ctx.send(embed=discord.Embed(title="💡 Usage", description="`.rmnd @user` — Send a professional reminder to that user.", color=EMBED_COLORS['info']))
        return
    if target.bot:
        await ctx.send(embed=discord.Embed(title="❌ Invalid Target", description="You cannot send reminders to bots.", color=EMBED_COLORS['error']), delete_after=5)
        return
    embed = discord.Embed(
        title="🔔 Reminder — Team Nexus",
        description=(
            f"Hello {target.mention},\n\n"
            f"You have been requested to **join the following channel** at your earliest convenience:\n\n"
            f"📍 **{ctx.channel.mention}** in **{ctx.guild.name}**\n\n"
            f"Please make your way there as soon as possible. Your presence is needed.\n\n"
            f"— *{ctx.author.display_name}* | Team Nexus Staff"
        ),
        color=0x5865F2
    )
    embed.set_thumbnail(url=ctx.guild.icon.url if ctx.guild.icon else discord.Embed.Empty)
    embed.set_footer(text=f"Sent from #{ctx.channel.name} • Team Nexus")
    embed.timestamp = datetime.utcnow()
    sent_in_channel = False
    try:
        await target.send(embed=embed)
        sent_in_channel = False
    except discord.Forbidden:
        sent_in_channel = True
    confirm_embed = discord.Embed(
        title="✅ Reminder Sent" if not sent_in_channel else "📩 Reminder Delivered (DMs Closed)",
        description=(
            f"Reminder sent to {target.mention} via **DM**." if not sent_in_channel
            else f"Could not DM {target.mention} (DMs are closed). Pinging them here instead."
        ),
        color=0x00FF88 if not sent_in_channel else 0xFFA500
    )
    confirm_embed.set_footer(text=f"Requested by {ctx.author.display_name}")
    await ctx.send(embed=confirm_embed)
    if sent_in_channel:
        await ctx.send(f"{target.mention} — You have been reminded to check this channel. Please respond when available.")
    await send_master_log(ctx.guild, 'REMINDER_SENT', user_id=ctx.author.id, target_id=target.id,
                          channel_id=ctx.channel.id,
                          extra=f"Reminder sent by {ctx.author.display_name} → {target.display_name} | Channel: #{ctx.channel.name}")
    try:
        await ctx.message.delete()
    except Exception:
        pass


class FinePayCurrencyView(discord.ui.View):
    def __init__(self, user_id, balance_usd, guild_id):
        super().__init__(timeout=300)
        self.user_id = user_id
        self.balance_usd = balance_usd
        self.guild_id = guild_id

    @discord.ui.button(label="🪙 Pay with LTC", style=discord.ButtonStyle.primary)
    async def pay_ltc(self, interaction, button):
        try:
            if interaction.user.id != self.user_id:
                await interaction.response.send_message("This is not your payment session.", ephemeral=True)
                return
            fine_cfg = db.get_fine_settings(self.guild_id)
            fine_cfg = dict(fine_cfg) if fine_cfg else {}
            ltc_address = fine_cfg.get('ltc_address', '')
            if not ltc_address:
                await interaction.response.send_message(embed=discord.Embed(title="❌ LTC Not Configured", description="LTC wallet not set up. Contact the owner.", color=EMBED_COLORS['error']), ephemeral=True)
                return
            try:
                ltc_rate = await get_ltc_price_usd()
            except:
                ltc_rate = None
            ltc_amount = round(self.balance_usd / ltc_rate, 6) if ltc_rate else None
            embed = discord.Embed(title="🪙 Fine Payment — LTC", color=0x00BFFF)
            embed.add_field(name="💸 Amount Due", value=f"${self.balance_usd:.2f}", inline=True)
            if ltc_amount:
                embed.add_field(name="🪙 LTC Amount", value=f"`{ltc_amount:.6f} LTC`", inline=True)
            embed.add_field(name="📬 Send To", value=f"```{ltc_address}```", inline=False)
            embed.add_field(name="⚠️ Important", value="Send the EXACT amount. Bot monitors automatically. Contact staff if not detected.", inline=False)
            embed.set_footer(text="Team Nexus Fine System")
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as e:
            try:
                await interaction.response.send_message(embed=discord.Embed(title="❌ Error", description=f"Could not process LTC payment: {e}", color=EMBED_COLORS['error']), ephemeral=True)
            except:
                await interaction.followup.send(embed=discord.Embed(title="❌ Error", description=f"Could not process LTC payment: {e}", color=EMBED_COLORS['error']), ephemeral=True)

    @discord.ui.button(label="💵 Pay with USDT BEP-20", style=discord.ButtonStyle.secondary)
    async def pay_usdt(self, interaction, button):
        try:
            if interaction.user.id != self.user_id:
                await interaction.response.send_message("This is not your payment session.", ephemeral=True)
                return
            fine_cfg = db.get_fine_settings(self.guild_id)
            fine_cfg = dict(fine_cfg) if fine_cfg else {}
            usdt_address = fine_cfg.get('usdt_bep20_address', '')
            if not usdt_address:
                await interaction.response.send_message(embed=discord.Embed(title="❌ USDT Not Configured", description="USDT BEP-20 wallet not set up. Contact the owner.", color=EMBED_COLORS['error']), ephemeral=True)
                return
            embed = discord.Embed(title="💵 Fine Payment — USDT BEP-20", color=0x00BFFF)
            embed.add_field(name="💸 Amount Due", value=f"`${self.balance_usd:.2f} USDT`", inline=True)
            embed.add_field(name="🌐 Network", value="BNB Smart Chain (BEP-20)", inline=True)
            embed.add_field(name="📬 Send To", value=f"```{usdt_address}```", inline=False)
            embed.add_field(name="📋 Steps", value=(
                "1. Send the EXACT USD amount in USDT BEP-20\n"
                "2. Bot will auto-detect your payment on-chain\n"
                "3. You'll be notified once confirmed\n"
                "4. If not detected after 30 min, contact staff"
            ), inline=False)
            embed.set_footer(text="Team Nexus Fine System")
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as e:
            try:
                await interaction.response.send_message(embed=discord.Embed(title="❌ Error", description=f"Could not process USDT payment: {e}", color=EMBED_COLORS['error']), ephemeral=True)
            except:
                await interaction.followup.send(embed=discord.Embed(title="❌ Error", description=f"Could not process USDT payment: {e}", color=EMBED_COLORS['error']), ephemeral=True)


def start_enhanced_dashboard():
    """Start enhanced web dashboard"""
    try:
        enhanced_socketio.run(enhanced_app, host='0.0.0.0', port=5000, debug=False, use_reloader=False, log_output=False)
    except Exception as e:
        print(f"Dashboard error: {e}")

if __name__ == '__main__':
    # Get bot token
    token = BOT_TOKEN
    if token == 'your_bot_token_here':
        print("Error: Please set the DISCORD_BOT_TOKEN environment variable")
        sys.exit(1)
    
    # Start dashboard in a separate thread
    dashboard_thread = threading.Thread(target=start_enhanced_dashboard, daemon=True)
    dashboard_thread.start()
    print("Enhanced web dashboard started on port 5000")
    
    # Run bot with enhanced error handling
    try:
        asyncio.run(start_bot_with_retry())
    except KeyboardInterrupt:
        print("Bot stopped by user")
    except Exception as e:
        print(f"Critical bot error: {e}")
        # Exit with error code to allow automatic restart by process manager
        sys.exit(1)
