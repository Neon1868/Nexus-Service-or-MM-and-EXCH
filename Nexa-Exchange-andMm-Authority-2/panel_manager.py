import discord
from discord.ext import commands
import json
from database import DatabaseManager
from config import TICKET_CATEGORIES, EMBED_COLORS, RATES_EMBED

class ExchangePanelView(discord.ui.View):
    def __init__(self, panel_data):
        super().__init__(timeout=None)
        self.panel_data = panel_data
        
        # Create Ticket Button
        create_button = discord.ui.Button(
            label="Create Ticket",
            style=discord.ButtonStyle.success,
            custom_id=f"create_ticket_{panel_data['panel_name']}"
        )
        create_button.callback = self.create_ticket_callback
        self.add_item(create_button)
        
        # Rates Button
        rates_button = discord.ui.Button(
            label="Rates",
            style=discord.ButtonStyle.primary,
            custom_id=f"show_rates_{panel_data['panel_name']}"
        )
        rates_button.callback = self.show_rates_callback
        self.add_item(rates_button)
    
    async def show_rates_callback(self, interaction):
        """Show exchange rates from database"""
        db = DatabaseManager()
        guild_id = interaction.guild.id
        
        try:
            rates = db.get_all_rates(guild_id)
            
            i2c_rate = None
            c2i_rate = None
            c2c_rate = None
            
            if rates:
                for rate in rates:
                    cat = rate.get('category', '')
                    val = rate.get('rate_value', 0)
                    if cat == 'I2C':
                        i2c_rate = val
                    elif cat == 'C2I':
                        c2i_rate = val
                    elif cat == 'C2C':
                        c2c_rate = val
            
            inr_section = ""
            if i2c_rate is not None:
                inr_section += f"INR To Crypto: ₹{i2c_rate}/$ | Any Amount\n"
            else:
                inr_section += "INR To Crypto: Contact Staff | Any Amount\n"
            if c2i_rate is not None:
                inr_section += f"Crypto To INR: ₹{c2i_rate}/$ | Any Amount"
            else:
                inr_section += "Crypto To INR: Contact Staff | Any Amount"
            
            crypto_section = ""
            if c2c_rate is not None:
                crypto_section = f"Crypto To Crypto: {c2c_rate}% Fees"
            else:
                crypto_section = "Crypto To Crypto: 5% Fees"
            
            embed = discord.Embed(
                title="💱 Current Exchange Rates",
                color=EMBED_COLORS['info']
            )
            embed.add_field(
                name="🇮🇳 INR Exchanges",
                value=inr_section,
                inline=False
            )
            embed.add_field(
                name="🔄 Crypto Exchanges",
                value=crypto_section,
                inline=False
            )
        except Exception as e:
            print(f"Error fetching rates: {e}")
            embed = discord.Embed(
                title="💱 Current Exchange Rates",
                color=EMBED_COLORS['info']
            )
            embed.add_field(name="🇮🇳 INR Exchanges", value="INR To Crypto: Contact Staff | Any Amount\nCrypto To INR: Contact Staff | Any Amount", inline=False)
            embed.add_field(name="🔄 Crypto Exchanges", value="Crypto To Crypto: 5% Fees", inline=False)
        
        embed.set_footer(text="Rates are updated regularly • Team Nexus | MM & EXCH")
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    async def create_ticket_callback(self, interaction):
        """Handle create ticket button click"""
        custom_id_parts = interaction.data['custom_id'].split('_')
        panel_name = '_'.join(custom_id_parts[2:])
        
        # Show category selection
        view = CategorySelectionView(panel_name)
        embed = discord.Embed(
            title="📝 Select Exchange Type",
            description="Please select the type of exchange you want to make:",
            color=EMBED_COLORS['info']
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

class CategorySelectionView(discord.ui.View):
    def __init__(self, panel_name):
        super().__init__(timeout=300)
        self.panel_name = panel_name
        
        # Add category buttons
        i2c_button = discord.ui.Button(
            label="INR → Crypto (I2C)",
            style=discord.ButtonStyle.success,
            custom_id=f"category_I2C_{panel_name}",
            emoji="🏦"
        )
        i2c_button.callback = self.category_callback
        self.add_item(i2c_button)
        
        c2i_button = discord.ui.Button(
            label="Crypto → INR (C2I)",
            style=discord.ButtonStyle.primary,
            custom_id=f"category_C2I_{panel_name}",
            emoji="💎"
        )
        c2i_button.callback = self.category_callback
        self.add_item(c2i_button)
        
        c2c_button = discord.ui.Button(
            label="Crypto ⇄ Crypto (C2C)",
            style=discord.ButtonStyle.secondary,
            custom_id=f"category_C2C_{panel_name}",
            emoji="🔀"
        )
        c2c_button.callback = self.category_callback
        self.add_item(c2c_button)
    
    async def category_callback(self, interaction):
        """Handle category selection"""
        custom_id_parts = interaction.data['custom_id'].split('_')
        category = custom_id_parts[1]
        panel_name = '_'.join(custom_id_parts[2:])
        
        if category == 'I2C':
            # Show payment method selection for I2C
            view = PaymentMethodSelectionView(category, panel_name)
            embed = discord.Embed(
                title="💳 Select Payment Method",
                description="Please select your preferred payment method:",
                color=EMBED_COLORS['I2C']
            )
        else:
            # Show crypto type selection for C2I and C2C
            view = CryptoSelectionView(category, panel_name)
            embed = discord.Embed(
                title="₿ Select Cryptocurrency",
                description="Please select the cryptocurrency:",
                color=EMBED_COLORS[category]
            )
        
        await interaction.response.edit_message(embed=embed, view=view)

class PaymentMethodSelectionView(discord.ui.View):
    def __init__(self, category, panel_name):
        super().__init__(timeout=300)
        self.category = category
        self.panel_name = panel_name
        
        payment_methods = TICKET_CATEGORIES[category]['payment_methods']
        
        # Create buttons for payment methods
        for i, method in enumerate(payment_methods):
            if i < 24:  # Discord limit of 25 buttons per view
                button = discord.ui.Button(
                    label=method,
                    style=discord.ButtonStyle.secondary,
                    custom_id=f"payment_{method}_{category}_{panel_name}",
                    row=i // 5  # Distribute across rows
                )
                button.callback = self.payment_callback
                self.add_item(button)
    
    async def payment_callback(self, interaction):
        """Handle payment method selection"""
        custom_id_parts = interaction.data['custom_id'].split('_')
        payment_method = custom_id_parts[1]
        category = custom_id_parts[2]
        panel_name = '_'.join(custom_id_parts[3:])
        
        # For I2C, show receiving crypto selection
        if category == 'I2C':
            view = ReceivingCryptoSelectionView(category, panel_name, payment_method)
            embed = discord.Embed(
                title="₿ Select Receiving Crypto",
                description=f"**Payment Method:** {payment_method}\n\nPlease select the cryptocurrency you want to receive:",
                color=EMBED_COLORS[category]
            )
            await interaction.response.edit_message(embed=embed, view=view)
        else:
            # For other categories, proceed to amount selection
            from ticket_manager import AmountSelectorView
            # Get ticket manager from bot instance
            ticket_manager = getattr(interaction.client, 'ticket_manager', None)
            view = AmountSelectorView(interaction.user, category, panel_name, ticket_manager)
            view.payment_method = payment_method  # Store the selected payment method
            
            embed = discord.Embed(
                title=f"💰 Enter Amount - {TICKET_CATEGORIES[category]['name']}",
                description=f"**Payment Method:** {payment_method}\n\nUse the buttons below to enter your INR amount:",
                color=EMBED_COLORS[category]
            )
            
            await interaction.response.edit_message(embed=embed, view=view)

class ReceivingCryptoSelectionView(discord.ui.View):
    def __init__(self, category, panel_name, payment_method):
        super().__init__(timeout=300)
        self.category = category
        self.panel_name = panel_name
        self.payment_method = payment_method
        
        # The 5 receiving crypto options as requested
        crypto_options = ['Litecoin', 'Bitcoin', 'USDT', 'Ethereum', 'Others']
        
        # Create buttons for crypto options
        for i, crypto in enumerate(crypto_options):
            button = discord.ui.Button(
                label=crypto,
                style=discord.ButtonStyle.secondary,
                custom_id=f"receiving_crypto_{crypto}_{category}_{panel_name}",
                row=i // 5  # Distribute across rows
            )
            button.callback = self.receiving_crypto_callback
            self.add_item(button)
    
    async def receiving_crypto_callback(self, interaction):
        """Handle receiving crypto selection"""
        custom_id_parts = interaction.data['custom_id'].split('_')
        crypto_type = custom_id_parts[2]
        category = custom_id_parts[3]
        panel_name = '_'.join(custom_id_parts[4:])
        
        # Now proceed to amount selection with both payment method and crypto type stored
        from ticket_manager import AmountSelectorView
        # Get ticket manager from bot instance
        ticket_manager = interaction.client.get_cog('TicketManager') or getattr(interaction.client, 'ticket_manager', None)
        view = AmountSelectorView(interaction.user, category, panel_name, ticket_manager)
        view.payment_method = self.payment_method  # Store the selected payment method
        view.receiving_crypto = crypto_type  # Store the selected receiving crypto
        
        embed = discord.Embed(
            title=f"💰 Enter Amount - {TICKET_CATEGORIES[category]['name']}",
            description=f"**Payment Method:** {self.payment_method}\n**Receiving Crypto:** {crypto_type}\n\nUse the buttons below to enter your INR amount:",
            color=EMBED_COLORS[category]
        )
        
        await interaction.response.edit_message(embed=embed, view=view)

class CryptoSelectionView(discord.ui.View):
    def __init__(self, category, panel_name):
        super().__init__(timeout=300)
        self.category = category
        self.panel_name = panel_name
        
        crypto_types = TICKET_CATEGORIES[category]['crypto_types']
        
        # Create buttons for crypto types
        for i, crypto in enumerate(crypto_types):
            button = discord.ui.Button(
                label=crypto,
                style=discord.ButtonStyle.secondary,
                custom_id=f"crypto_{crypto}_{category}_{panel_name}",
                row=i // 5  # Distribute across rows
            )
            button.callback = self.crypto_callback
            self.add_item(button)
    
    async def crypto_callback(self, interaction):
        """Handle crypto selection"""
        custom_id_parts = interaction.data['custom_id'].split('_')
        crypto_type = custom_id_parts[1]
        category = custom_id_parts[2]
        panel_name = '_'.join(custom_id_parts[3:])
        
        # Store selection and proceed to amount selection
        from ticket_manager import AmountSelectorView
        # Get ticket manager from bot instance
        ticket_manager = interaction.client.get_cog('TicketManager') or getattr(interaction.client, 'ticket_manager', None)
        view = AmountSelectorView(interaction.user, category, panel_name, ticket_manager)
        view.crypto_type = crypto_type  # Store the selected crypto type
        
        embed = discord.Embed(
            title=f"💰 Enter Amount - {TICKET_CATEGORIES[category]['name']}",
            description=f"**Cryptocurrency:** {crypto_type}\n\nUse the buttons below to enter your amount:",
            color=EMBED_COLORS[category]
        )
        
        await interaction.response.edit_message(embed=embed, view=view)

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
                )
                button.callback = self.create_ticket_callback
                self.add_item(button)
    
    async def create_ticket_callback(self, interaction):
        """Handle create ticket button click"""
        custom_id_parts = interaction.data['custom_id'].split('_')
        category = custom_id_parts[2]
        panel_name = '_'.join(custom_id_parts[3:])
        
        # Import here to avoid circular imports
        from ticket_manager import TicketManager
        ticket_manager = TicketManager(interaction.client)
        
        # Create ticket directly with the selected category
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
        
        # Create embed for the new exchange panel
        embed = discord.Embed(
            title="💱 Exchange System",
            description="Please check #📈│tos before starting an exchange.\n\nClick **Create Ticket** to start an exchange or **Rates** to view current rates.",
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
        
        embed.set_footer(text="Support Team • Ticket System - Team Nexus | MM & EXCH")
        
        # Create view with buttons - use ExchangePanelView for exchange panels
        if panel_name.lower() in ['exchange', 'main', 'crypto']:
            view = ExchangePanelView(panel_data)
        else:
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
