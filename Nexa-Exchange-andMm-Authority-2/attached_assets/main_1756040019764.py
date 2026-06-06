import discord
from discord.ext import commands
import asyncio
import os
from database import DatabaseManager
from ticket_manager import TicketManager
from panel_manager import PanelManager
from config import BOT_TOKEN, BOT_PREFIX, TICKET_CATEGORIES, EMBED_COLORS

# Bot setup
intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.members = True

bot = commands.Bot(command_prefix=BOT_PREFIX, intents=intents, help_command=None)

# Initialize managers
db = DatabaseManager()
ticket_manager = TicketManager(bot)
panel_manager = PanelManager(bot)

@bot.event
async def on_ready():
    print(f'{bot.user} has connected to Discord!')
    print(f'Bot is in {len(bot.guilds)} guilds')
    
    # Sync slash commands
    try:
        synced = await bot.tree.sync()
        print(f'Synced {len(synced)} slash commands')
    except Exception as e:
        print(f'Failed to sync slash commands: {e}')
    
    # Sync views for persistent components
    for guild in bot.guilds:
        print(f'Connected to guild: {guild.name} (id: {guild.id})')

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    elif isinstance(error, commands.MissingRequiredArgument):
        embed = discord.Embed(
            title="❌ Missing Required Argument",
            description=f"Please provide all required arguments. Use `{BOT_PREFIX}help` for command usage.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
    elif isinstance(error, commands.MissingPermissions):
        embed = discord.Embed(
            title="❌ Missing Permissions",
            description="You don't have the required permissions to use this command.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
    else:
        print(f"Unhandled error: {error}")
        embed = discord.Embed(
            title="❌ An Error Occurred",
            description="An unexpected error occurred. Please try again later.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Help Command
@bot.command(name='help')
async def help_command(ctx, command_name=None):
    """Comprehensive help command"""
    if command_name:
        # Specific command help
        if command_name == 'panel':
            embed = discord.Embed(
                title="📋 Panel Commands Help",
                color=EMBED_COLORS['info']
            )
            embed.add_field(
                name=f"{BOT_PREFIX}panel create <name>",
                value="Create a new ticket panel",
                inline=False
            )
            embed.add_field(
                name=f"{BOT_PREFIX}panel <name>",
                value="Show panel information",
                inline=False
            )
            embed.add_field(
                name=f"{BOT_PREFIX}panel deploy <name> [channel]",
                value="Deploy panel to a channel (current channel if not specified)",
                inline=False
            )
            embed.add_field(
                name=f"{BOT_PREFIX}panel add-category <name> <category>",
                value=f"Add category to panel (Available: {', '.join(TICKET_CATEGORIES.keys())})",
                inline=False
            )
            embed.add_field(
                name=f"{BOT_PREFIX}panel add-support-role <name> <role>",
                value="Add support role to panel",
                inline=False
            )
        elif command_name == 'ticket':
            embed = discord.Embed(
                title="🎫 Ticket Commands Help",
                color=EMBED_COLORS['info']
            )
            embed.add_field(
                name=f"{BOT_PREFIX}ticket create <category>",
                value=f"Create a ticket (Categories: {', '.join(TICKET_CATEGORIES.keys())})",
                inline=False
            )
            embed.add_field(
                name="Ticket Categories:",
                value="\n".join([f"**{k}**: {v['name']}" for k, v in TICKET_CATEGORIES.items()]),
                inline=False
            )
        else:
            embed = discord.Embed(
                title="❌ Command Not Found",
                description=f"Command `{command_name}` not found. Use `{BOT_PREFIX}help` to see all commands.",
                color=EMBED_COLORS['error']
            )
    else:
        # General help
        embed = discord.Embed(
            title="🤖 Discord Ticket Bot Help",
            description="Advanced ticket management system with panels, categories, and workflows.",
            color=EMBED_COLORS['info']
        )
        
        embed.add_field(
            name="📋 Panel Management",
            value=f"`{BOT_PREFIX}help panel` - Panel command help\n"
                  f"`{BOT_PREFIX}panel create <name>` - Create panel\n"
                  f"`{BOT_PREFIX}panel <name>` - View panel info\n"
                  f"`{BOT_PREFIX}panel deploy <name>` - Deploy panel",
            inline=False
        )
        
        embed.add_field(
            name="🎫 Ticket System",
            value=f"`{BOT_PREFIX}help ticket` - Ticket command help\n"
                  f"`{BOT_PREFIX}ticket create <category>` - Create ticket",
            inline=False
        )
        
        embed.add_field(
            name="📊 Categories",
            value="\n".join([f"**{k}**: {v['name']}" for k, v in TICKET_CATEGORIES.items()]),
            inline=False
        )
        
        embed.add_field(
            name="✨ Features",
            value="• Interactive panels with buttons\n"
                  "• Category-specific forms\n"
                  "• Claim/unclaim system\n"
                  "• Auto transcript generation\n"
                  "• User limits (max 3 tickets)\n"
                  "• Role-based notifications",
            inline=False
        )
        
        embed.set_footer(text=f"Use {BOT_PREFIX}help <command> for detailed help on specific commands")
    
    await ctx.send(embed=embed)

# Panel Commands
@bot.group(name='panel', invoke_without_command=True)
async def panel_group(ctx, panel_name=None):
    """Panel management commands"""
    if panel_name:
        # Show panel info
        panel_data = panel_manager.get_panel(panel_name, ctx.guild.id)
        if not panel_data:
            embed = discord.Embed(
                title="❌ Panel Not Found",
                description=f"Panel `{panel_name}` was not found.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        embed = panel_manager.get_panel_info_embed(panel_data)
        await ctx.send(embed=embed)
    else:
        # Show available subcommands
        embed = discord.Embed(
            title="📋 Panel Commands",
            description=f"Use `{BOT_PREFIX}help panel` for detailed help.",
            color=EMBED_COLORS['info']
        )
        await ctx.send(embed=embed)

@panel_group.command(name='create')
async def panel_create(ctx, *, panel_name):
    """Create a new ticket panel"""
    if len(panel_name) > 50:
        embed = discord.Embed(
            title="❌ Invalid Name",
            description="Panel name must be 50 characters or less.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if panel already exists
    existing_panel = panel_manager.get_panel(panel_name, ctx.guild.id)
    if existing_panel:
        embed = discord.Embed(
            title="❌ Panel Already Exists",
            description=f"A panel with the name `{panel_name}` already exists.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Create panel
    success = panel_manager.create_panel(panel_name, ctx.guild.id)
    if success:
        embed = discord.Embed(
            title="✅ Panel Created",
            description=f"Panel `{panel_name}` has been created successfully!\n\n"
                       f"**Next steps:**\n"
                       f"1. Add categories: `{BOT_PREFIX}panel add-category {panel_name} <category>`\n"
                       f"2. Add support roles: `{BOT_PREFIX}panel add-support-role {panel_name} <role>`\n"
                       f"3. Deploy panel: `{BOT_PREFIX}panel deploy {panel_name}`",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
    else:
        embed = discord.Embed(
            title="❌ Creation Failed",
            description="Failed to create the panel. Please try again.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@panel_group.command(name='deploy')
async def panel_deploy(ctx, panel_name, channel: discord.TextChannel = None):
    """Deploy a panel to a channel"""
    if channel is None:
        channel = ctx.channel
    
    panel_data = panel_manager.get_panel(panel_name, ctx.guild.id)
    if not panel_data:
        embed = discord.Embed(
            title="❌ Panel Not Found",
            description=f"Panel `{panel_name}` was not found.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Check if panel has categories
    if not panel_data['categories']:
        embed = discord.Embed(
            title="❌ No Categories",
            description="Panel must have at least one category before deployment.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    # Deploy panel
    message = await panel_manager.deploy_panel(channel, panel_name, ctx.guild.id)
    if message:
        embed = discord.Embed(
            title="✅ Panel Deployed",
            description=f"Panel `{panel_name}` has been deployed to {channel.mention}",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
    else:
        embed = discord.Embed(
            title="❌ Deployment Failed",
            description="Failed to deploy the panel. Check bot permissions.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@panel_group.command(name='add-category')
async def panel_add_category(ctx, panel_name, category):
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
    
    panel_data = panel_manager.get_panel(panel_name, ctx.guild.id)
    if not panel_data:
        embed = discord.Embed(
            title="❌ Panel Not Found",
            description=f"Panel `{panel_name}` was not found.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    success = panel_manager.add_category_to_panel(panel_name, ctx.guild.id, category)
    if success:
        embed = discord.Embed(
            title="✅ Category Added",
            description=f"Category `{category}` has been added to panel `{panel_name}`.",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
    else:
        embed = discord.Embed(
            title="❌ Failed to Add Category",
            description="Could not add the category. It may already exist in the panel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@panel_group.command(name='add-support-role')
async def panel_add_support_role(ctx, panel_name, role: discord.Role):
    """Add a support role to a panel"""
    panel_data = panel_manager.get_panel(panel_name, ctx.guild.id)
    if not panel_data:
        embed = discord.Embed(
            title="❌ Panel Not Found",
            description=f"Panel `{panel_name}` was not found.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)
        return
    
    success = panel_manager.add_support_role_to_panel(panel_name, ctx.guild.id, role.id)
    if success:
        embed = discord.Embed(
            title="✅ Support Role Added",
            description=f"Role {role.mention} has been added as a support role to panel `{panel_name}`.",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
    else:
        embed = discord.Embed(
            title="❌ Failed to Add Role",
            description="Could not add the support role. It may already exist in the panel.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Ticket Commands
@bot.group(name='ticket', invoke_without_command=True)
async def ticket_group(ctx):
    """Ticket management commands"""
    embed = discord.Embed(
        title="🎫 Ticket Commands",
        description=f"Use `{BOT_PREFIX}help ticket` for detailed help.",
        color=EMBED_COLORS['info']
    )
    await ctx.send(embed=embed)

@ticket_group.command(name='create')
async def ticket_create(ctx, category=None):
    """Create a new ticket"""
    await ticket_manager.create_ticket_command(ctx, category)

# Slash Commands for Panel Management
@bot.tree.command(name="panel", description="Manage ticket panels")
@discord.app_commands.describe(
    action="Action to perform",
    name="Panel name",
    category="Category to add (I2C, C2I, C2C)",
    role="Support role to add"
)
async def slash_panel(interaction: discord.Interaction, action: str, name: str, category: str = None, role: discord.Role = None):
    """Slash command for panel management"""
    
    if action == "create":
        # Check if panel already exists
        existing_panel = panel_manager.get_panel(name, interaction.guild.id)
        if existing_panel:
            embed = discord.Embed(
                title="❌ Panel Already Exists",
                description=f"A panel with the name `{name}` already exists.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Create panel
        success = panel_manager.create_panel(name, interaction.guild.id)
        if success:
            embed = discord.Embed(
                title="✅ Panel Created",
                description=f"Panel `{name}` has been created successfully!\n\n"
                           f"**Next steps:**\n"
                           f"• Add categories: `/panel add-category {name} <category>`\n"
                           f"• Add support roles: `/panel add-support-role {name} <role>`\n"
                           f"• Deploy panel: `/panel deploy {name}`",
                color=EMBED_COLORS['success']
            )
            await interaction.response.send_message(embed=embed)
        else:
            embed = discord.Embed(
                title="❌ Creation Failed",
                description="Failed to create the panel. Please try again.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    elif action == "add-category":
        if not category:
            embed = discord.Embed(
                title="❌ Missing Category",
                description="Please specify a category (I2C, C2I, C2C).",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        category = category.upper()
        if category not in TICKET_CATEGORIES:
            available = ", ".join(TICKET_CATEGORIES.keys())
            embed = discord.Embed(
                title="❌ Invalid Category",
                description=f"Available categories: {available}",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        panel_data = panel_manager.get_panel(name, interaction.guild.id)
        if not panel_data:
            embed = discord.Embed(
                title="❌ Panel Not Found",
                description=f"Panel `{name}` was not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        success = panel_manager.add_category_to_panel(name, interaction.guild.id, category)
        if success:
            embed = discord.Embed(
                title="✅ Category Added",
                description=f"Category `{category}` has been added to panel `{name}`.",
                color=EMBED_COLORS['success']
            )
            await interaction.response.send_message(embed=embed)
        else:
            embed = discord.Embed(
                title="❌ Failed to Add Category",
                description="Could not add the category. It may already exist in the panel.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    elif action == "add-support-role":
        if not role:
            embed = discord.Embed(
                title="❌ Missing Role",
                description="Please specify a support role.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        panel_data = panel_manager.get_panel(name, interaction.guild.id)
        if not panel_data:
            embed = discord.Embed(
                title="❌ Panel Not Found",
                description=f"Panel `{name}` was not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        success = panel_manager.add_support_role_to_panel(name, interaction.guild.id, role.id)
        if success:
            embed = discord.Embed(
                title="✅ Support Role Added",
                description=f"Role {role.mention} has been added as a support role to panel `{name}`.",
                color=EMBED_COLORS['success']
            )
            await interaction.response.send_message(embed=embed)
        else:
            embed = discord.Embed(
                title="❌ Failed to Add Role",
                description="Could not add the support role. It may already exist in the panel.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    elif action == "deploy":
        panel_data = panel_manager.get_panel(name, interaction.guild.id)
        if not panel_data:
            embed = discord.Embed(
                title="❌ Panel Not Found",
                description=f"Panel `{name}` was not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if panel has categories
        if not panel_data['categories']:
            embed = discord.Embed(
                title="❌ No Categories",
                description="Panel must have at least one category before deployment.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Deploy panel
        message = await panel_manager.deploy_panel(interaction.channel, name, interaction.guild.id)
        if message:
            embed = discord.Embed(
                title="✅ Panel Deployed",
                description=f"Panel `{name}` has been deployed to {interaction.channel.mention}",
                color=EMBED_COLORS['success']
            )
            await interaction.response.send_message(embed=embed)
        else:
            embed = discord.Embed(
                title="❌ Deployment Failed",
                description="Failed to deploy the panel. Check bot permissions.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
    
    elif action == "info":
        panel_data = panel_manager.get_panel(name, interaction.guild.id)
        if not panel_data:
            embed = discord.Embed(
                title="❌ Panel Not Found",
                description=f"Panel `{name}` was not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        embed = panel_manager.get_panel_info_embed(panel_data)
        await interaction.response.send_message(embed=embed)
    
    else:
        embed = discord.Embed(
            title="❌ Invalid Action",
            description="Available actions: create, add-category, add-support-role, deploy, info",
            color=EMBED_COLORS['error']
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

# Slash command for ticket creation
@bot.tree.command(name="ticket", description="Create a new ticket")
@discord.app_commands.describe(category="Ticket category (I2C, C2I, C2C)")
async def slash_ticket(interaction: discord.Interaction, category: str):
    """Slash command for ticket creation"""
    
    class SlashTicketContext:
        def __init__(self, interaction):
            self.author = interaction.user
            self.guild = interaction.guild
            self.send = interaction.response.send_message
    
    ctx = SlashTicketContext(interaction)
    await ticket_manager.create_ticket_command(ctx, category)

# Error handling for subcommands
@panel_group.error
async def panel_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        embed = discord.Embed(
            title="❌ Missing Argument",
            description=f"Please provide the required arguments. Use `{BOT_PREFIX}help panel` for usage.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

@ticket_group.error
async def ticket_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        embed = discord.Embed(
            title="❌ Missing Argument",
            description=f"Please provide the required arguments. Use `{BOT_PREFIX}help ticket` for usage.",
            color=EMBED_COLORS['error']
        )
        await ctx.send(embed=embed)

# Run the bot
if __name__ == '__main__':
    if not BOT_TOKEN or BOT_TOKEN == 'your_bot_token_here':
        print("Error: Please set the DISCORD_BOT_TOKEN environment variable")
        exit(1)
    
    try:
        bot.run(BOT_TOKEN)
    except discord.LoginFailure:
        print("Error: Invalid bot token")
    except Exception as e:
        print(f"Error starting bot: {e}")
