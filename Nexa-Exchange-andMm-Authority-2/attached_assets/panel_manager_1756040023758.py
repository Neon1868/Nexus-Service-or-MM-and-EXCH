import discord
from discord.ext import commands
import json
from database import DatabaseManager
from config import TICKET_CATEGORIES, EMBED_COLORS

class TicketPanelView(discord.ui.View):
    def __init__(self, panel_data):
        super().__init__(timeout=None)
        self.panel_data = panel_data
        self.categories = json.loads(panel_data['categories']) if panel_data['categories'] else []
        
        # Add buttons for each category
        for category in self.categories:
            if category in TICKET_CATEGORIES:
                button = discord.ui.Button(
                    label=f"Create {category} Ticket",
                    style=discord.ButtonStyle.primary,
                    custom_id=f"create_ticket_{category}_{panel_data['panel_name']}",
                    emoji="🎫"
                )
                button.callback = self.create_ticket_callback
                self.add_item(button)
    
    async def create_ticket_callback(self, interaction):
        """Handle ticket creation button clicks"""
        custom_id_parts = interaction.data['custom_id'].split('_')
        category = custom_id_parts[2]
        panel_name = '_'.join(custom_id_parts[3:])
        
        # Import here to avoid circular imports
        from ticket_manager import TicketManager
        ticket_manager = TicketManager(interaction.client)
        
        await ticket_manager.create_ticket_from_panel(interaction, category, panel_name)

class TicketFormModal(discord.ui.Modal):
    def __init__(self, category, panel_name, ticket_manager):
        super().__init__(title=f"Create {category} Ticket")
        self.category = category
        self.panel_name = panel_name
        self.ticket_manager = ticket_manager
        
        # Add form fields based on category
        category_info = TICKET_CATEGORIES.get(category, {})
        form_fields = category_info.get('form_fields', [])
        
        if 'inr_amount' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="INR Amount",
                placeholder="Enter the amount in INR",
                required=True,
                max_length=20
            ))
        
        if 'usd_amount' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="USD Amount", 
                placeholder="Enter the amount in USD",
                required=True,
                max_length=20
            ))
        
        if 'sending_crypto' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Sending Cryptocurrency",
                placeholder="e.g., Bitcoin, Ethereum, etc.",
                required=True,
                max_length=50
            ))
        
        if 'receiving_crypto' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Receiving Cryptocurrency", 
                placeholder="e.g., Bitcoin, Ethereum, etc.",
                required=True,
                max_length=50
            ))
    
    async def on_submit(self, interaction):
        """Handle form submission"""
        # Collect form data
        form_data = {}
        for item in self.children:
            if isinstance(item, discord.ui.TextInput) and item.label:
                key = item.label.lower().replace(' ', '_')
                form_data[key] = item.value
        
        # Create the ticket
        await self.ticket_manager.create_ticket_with_form(
            interaction, self.category, self.panel_name, form_data
        )

class PanelManager:
    def __init__(self, bot):
        self.bot = bot
        self.db = DatabaseManager()
    
    def create_panel(self, panel_name, guild_id):
        """Create a new ticket panel"""
        try:
            return self.db.create_panel(panel_name, guild_id)
        except Exception as e:
            print(f"Error creating panel: {e}")
            return False
    
    def get_panel(self, panel_name, guild_id):
        """Get panel information"""
        return self.db.get_panel(panel_name, guild_id)
    
    def add_category_to_panel(self, panel_name, guild_id, category):
        """Add a category to the panel"""
        if category not in TICKET_CATEGORIES:
            return False
        return self.db.add_panel_category(panel_name, guild_id, category)
    
    def add_support_role_to_panel(self, panel_name, guild_id, role_id):
        """Add a support role to the panel"""
        return self.db.add_panel_support_role(panel_name, guild_id, role_id)
    
    async def deploy_panel(self, channel, panel_name, guild_id):
        """Deploy a panel to a channel"""
        panel_data = self.get_panel(panel_name, guild_id)
        if not panel_data:
            return None
        
        # Create embed for the panel
        embed = discord.Embed(
            title="🎫 Ticket System",
            description=f"**{panel_name}** Support Panel\n\nClick a button below to create a ticket for the specific category.",
            color=EMBED_COLORS['info']
        )
        
        categories = json.loads(panel_data['categories']) if panel_data['categories'] else []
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
        
        embed.set_footer(text="Support Team • Ticket System")
        
        # Create view with buttons
        view = TicketPanelView(panel_data)
        
        try:
            message = await channel.send(embed=embed, view=view)
            
            # Update panel with message info
            self.db.update_panel_message(panel_name, guild_id, channel.id, message.id)
            
            return message
            
        except Exception as e:
            print(f"Error deploying panel: {e}")
            return None
    
    def get_panel_info_embed(self, panel_data):
        """Create an info embed for a panel"""
        embed = discord.Embed(
            title=f"📊 Panel: {panel_data['panel_name']}",
            color=EMBED_COLORS['info']
        )
        
        # Categories
        categories = json.loads(panel_data['categories']) if panel_data['categories'] else []
        if categories:
            category_names = [TICKET_CATEGORIES.get(cat, {}).get('name', cat) for cat in categories]
            embed.add_field(
                name="Categories",
                value="\n".join([f"• {name}" for name in category_names]) or "None",
                inline=True
            )
        else:
            embed.add_field(name="Categories", value="None", inline=True)
        
        # Support Roles
        support_roles = json.loads(panel_data['support_roles']) if panel_data['support_roles'] else []
        if support_roles:
            role_mentions = [f"<@&{role_id}>" for role_id in support_roles]
            embed.add_field(
                name="Support Roles",
                value="\n".join(role_mentions) or "None",
                inline=True
            )
        else:
            embed.add_field(name="Support Roles", value="None", inline=True)
        
        # Status
        status = "🟢 Deployed" if panel_data['channel_id'] else "🔴 Not Deployed"
        embed.add_field(name="Status", value=status, inline=True)
        
        if panel_data['channel_id']:
            embed.add_field(name="Deployed In", value=f"<#{panel_data['channel_id']}>", inline=True)
        
        embed.add_field(name="Created", value=panel_data['created_at'], inline=True)
        
        return embed
