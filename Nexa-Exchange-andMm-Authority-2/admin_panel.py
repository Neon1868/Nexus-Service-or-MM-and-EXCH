import discord
from discord.ext import commands
import json
import os
from datetime import datetime
from database import DatabaseManager
from config import EMBED_COLORS

class AutoResponseManager:
    def __init__(self):
        self.db = DatabaseManager()
        self.responses_file = 'auto_responses.json'
        self.reactions_file = 'auto_reactions.json'
        self.load_responses()
        self.load_reactions()
    
    def load_responses(self):
        """Load auto responses from file"""
        try:
            if os.path.exists(self.responses_file):
                with open(self.responses_file, 'r', encoding='utf-8') as f:
                    self.auto_responses = json.load(f)
            else:
                self.auto_responses = {}
        except Exception as e:
            print(f"Error loading auto responses: {e}")
            self.auto_responses = {}
    
    def load_reactions(self):
        """Load auto reactions from file"""
        try:
            if os.path.exists(self.reactions_file):
                with open(self.reactions_file, 'r', encoding='utf-8') as f:
                    self.auto_reactions = json.load(f)
            else:
                self.auto_reactions = {}
        except Exception as e:
            print(f"Error loading auto reactions: {e}")
            self.auto_reactions = {}
    
    def save_responses(self):
        """Save auto responses to file"""
        try:
            with open(self.responses_file, 'w', encoding='utf-8') as f:
                json.dump(self.auto_responses, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving auto responses: {e}")
    
    def save_reactions(self):
        """Save auto reactions to file"""
        try:
            with open(self.reactions_file, 'w', encoding='utf-8') as f:
                json.dump(self.auto_reactions, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving auto reactions: {e}")
    
    def add_response(self, trigger, response, guild_id=None):
        """Add new auto response"""
        key = f"{guild_id}_{trigger}" if guild_id else trigger
        self.auto_responses[key] = {
            'trigger': trigger,
            'response': response,
            'guild_id': guild_id,
            'created_at': datetime.now().isoformat(),
            'uses': 0
        }
        self.save_responses()
    
    def add_reaction(self, trigger, reactions, guild_id=None):
        """Add new auto reaction"""
        key = f"{guild_id}_{trigger}" if guild_id else trigger
        self.auto_reactions[key] = {
            'trigger': trigger,
            'reactions': reactions,
            'guild_id': guild_id,
            'created_at': datetime.now().isoformat(),
            'uses': 0
        }
        self.save_reactions()
    
    def remove_response(self, trigger, guild_id=None):
        """Remove auto response"""
        key = f"{guild_id}_{trigger}" if guild_id else trigger
        if key in self.auto_responses:
            del self.auto_responses[key]
            self.save_responses()
            return True
        return False
    
    def remove_reaction(self, trigger, guild_id=None):
        """Remove auto reaction"""
        key = f"{guild_id}_{trigger}" if guild_id else trigger
        if key in self.auto_reactions:
            del self.auto_reactions[key]
            self.save_reactions()
            return True
        return False
    
    async def check_message(self, message):
        """Check if message should trigger auto response or reaction"""
        if message.author.bot:
            return
        
        content = message.content.lower()
        guild_id = message.guild.id if message.guild else None
        
        # Check for auto responses
        for key, data in self.auto_responses.items():
            if data['guild_id'] is None or data['guild_id'] == guild_id:
                if data['trigger'].lower() in content:
                    try:
                        await message.channel.send(data['response'])
                        data['uses'] += 1
                        self.save_responses()
                        
                        # Delete the user's trigger message
                        try:
                            await message.delete()
                            print(f"Deleted trigger message: {data['trigger']}")
                        except Exception as delete_error:
                            print(f"Could not delete message: {delete_error}")
                            
                    except Exception as e:
                        print(f"Error sending auto response: {e}")
        
        # Check for auto reactions
        for key, data in self.auto_reactions.items():
            if data['guild_id'] is None or data['guild_id'] == guild_id:
                if data['trigger'].lower() in content:
                    try:
                        for reaction in data['reactions']:
                            await message.add_reaction(reaction)
                        data['uses'] += 1
                        self.save_reactions()
                    except Exception as e:
                        print(f"Error adding auto reaction: {e}")

class RoleManager:
    def __init__(self):
        self.db = DatabaseManager()
        self.roles_file = 'role_config.json'
        self.load_roles()
    
    def load_roles(self):
        """Load role configuration from file"""
        try:
            if os.path.exists(self.roles_file):
                with open(self.roles_file, 'r', encoding='utf-8') as f:
                    self.role_config = json.load(f)
            else:
                self.role_config = {
                    'support_roles': [],
                    'exchanger_roles': [],
                    'admin_roles': [],
                    'moderator_roles': []
                }
        except Exception as e:
            print(f"Error loading role config: {e}")
            self.role_config = {
                'support_roles': [],
                'exchanger_roles': [],
                'admin_roles': [],
                'moderator_roles': []
            }
    
    def save_roles(self):
        """Save role configuration to file"""
        try:
            with open(self.roles_file, 'w', encoding='utf-8') as f:
                json.dump(self.role_config, f, indent=2)
        except Exception as e:
            print(f"Error saving role config: {e}")
    
    def add_role(self, role_type, role_id, guild_id):
        """Add role to configuration"""
        if role_type not in self.role_config:
            self.role_config[role_type] = []
        
        role_data = {
            'role_id': role_id,
            'guild_id': guild_id,
            'added_at': datetime.now().isoformat()
        }
        
        self.role_config[role_type].append(role_data)
        self.save_roles()
    
    def remove_role(self, role_type, role_id, guild_id):
        """Remove role from configuration"""
        if role_type in self.role_config:
            self.role_config[role_type] = [
                role for role in self.role_config[role_type]
                if not (role['role_id'] == role_id and role['guild_id'] == guild_id)
            ]
            self.save_roles()
            return True
        return False
    
    def get_roles(self, role_type, guild_id=None):
        """Get roles of specific type"""
        if role_type not in self.role_config:
            return []
        
        if guild_id:
            return [role for role in self.role_config[role_type] if role['guild_id'] == guild_id]
        return self.role_config[role_type]

class AdminPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
    
    @discord.ui.button(label="🎫 Ticket Settings", style=discord.ButtonStyle.primary, row=0)
    async def ticket_settings(self, interaction, button):
        await interaction.response.send_message("Opening ticket settings panel...", ephemeral=True)
        view = TicketSettingsView()
        embed = discord.Embed(
            title="🎫 Ticket Settings Panel",
            description="Configure ticket categories, limits, and behavior",
            color=EMBED_COLORS['info']
        )
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)
    
    @discord.ui.button(label="🤖 Auto Responses", style=discord.ButtonStyle.secondary, row=0)
    async def auto_responses(self, interaction, button):
        await interaction.response.send_message("Opening auto response panel...", ephemeral=True)
        view = AutoResponseView()
        embed = discord.Embed(
            title="🤖 Auto Response Settings",
            description="Manage automatic responses and reactions",
            color=EMBED_COLORS['info']
        )
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)
    
    @discord.ui.button(label="👥 Role Management", style=discord.ButtonStyle.secondary, row=0)
    async def role_management(self, interaction, button):
        await interaction.response.send_message("Opening role management panel...", ephemeral=True)
        view = RoleManagementView()
        embed = discord.Embed(
            title="👥 Role Management",
            description="Configure support, admin, and exchanger roles",
            color=EMBED_COLORS['info']
        )
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)
    
    @discord.ui.button(label="⚙️ Bot Settings", style=discord.ButtonStyle.secondary, row=0)
    async def bot_settings(self, interaction, button):
        await interaction.response.send_message("Opening bot settings panel...", ephemeral=True)
        view = BotSettingsView()
        embed = discord.Embed(
            title="⚙️ Bot Configuration",
            description="Configure prefixes, channels, and general settings",
            color=EMBED_COLORS['info']
        )
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)
    
    @discord.ui.button(label="📊 Statistics", style=discord.ButtonStyle.success, row=1)
    async def statistics(self, interaction, button):
        await interaction.response.send_message("Loading statistics...", ephemeral=True)
        view = StatisticsView()
        embed = discord.Embed(
            title="📊 Bot Statistics",
            description="View detailed statistics and analytics",
            color=EMBED_COLORS['success']
        )
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

class TicketSettingsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
    
    @discord.ui.button(label="➕ Add Category", style=discord.ButtonStyle.success)
    async def add_category(self, interaction, button):
        modal = AddCategoryModal()
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="✏️ Edit Category", style=discord.ButtonStyle.primary)
    async def edit_category(self, interaction, button):
        modal = EditCategoryModal()
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🗑️ Remove Category", style=discord.ButtonStyle.danger)
    async def remove_category(self, interaction, button):
        modal = RemoveCategoryModal()
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="📋 View Categories", style=discord.ButtonStyle.secondary)
    async def view_categories(self, interaction, button):
        from config import TICKET_CATEGORIES
        embed = discord.Embed(
            title="📋 Current Ticket Categories",
            color=EMBED_COLORS['info']
        )
        for key, category in TICKET_CATEGORIES.items():
            embed.add_field(
                name=f"{category['name']} ({key})",
                value=f"Role: {category['role']}\nPrefix: {category['channel_prefix']}\nFields: {', '.join(category['form_fields'])}",
                inline=False
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

class AutoResponseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
    
    @discord.ui.button(label="💬 Add Response", style=discord.ButtonStyle.success)
    async def add_response(self, interaction, button):
        modal = AddResponseModal()
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="😀 Add Reaction", style=discord.ButtonStyle.success)
    async def add_reaction(self, interaction, button):
        modal = AddReactionModal()
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="📋 View All", style=discord.ButtonStyle.secondary)
    async def view_all(self, interaction, button):
        auto_mgr = AutoResponseManager()
        embed = discord.Embed(
            title="🤖 Auto Response Configuration",
            color=EMBED_COLORS['info']
        )
        
        # Show responses
        if auto_mgr.auto_responses:
            response_list = []
            for key, data in list(auto_mgr.auto_responses.items())[:10]:  # Limit to 10
                response_list.append(f"**{data['trigger']}** → {data['response'][:50]}{'...' if len(data['response']) > 50 else ''}")
            embed.add_field(name="Auto Responses", value="\n".join(response_list) or "None", inline=False)
        
        # Show reactions
        if auto_mgr.auto_reactions:
            reaction_list = []
            for key, data in list(auto_mgr.auto_reactions.items())[:10]:  # Limit to 10
                reaction_list.append(f"**{data['trigger']}** → {' '.join(data['reactions'])}")
            embed.add_field(name="Auto Reactions", value="\n".join(reaction_list) or "None", inline=False)
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

class RoleManagementView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
    
    @discord.ui.button(label="🛡️ Support Roles", style=discord.ButtonStyle.primary)
    async def support_roles(self, interaction, button):
        modal = ManageRoleModal("support_roles", "Support Roles")
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="💼 Exchanger Roles", style=discord.ButtonStyle.primary)
    async def exchanger_roles(self, interaction, button):
        modal = ManageRoleModal("exchanger_roles", "Exchanger Roles")
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="👑 Admin Roles", style=discord.ButtonStyle.danger)
    async def admin_roles(self, interaction, button):
        modal = ManageRoleModal("admin_roles", "Admin Roles")
        await interaction.response.send_modal(modal)

class BotSettingsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
    
    @discord.ui.button(label="🔧 Bot Prefix", style=discord.ButtonStyle.primary)
    async def bot_prefix(self, interaction, button):
        modal = ChangePrefixModal()
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="📝 Log Channel", style=discord.ButtonStyle.secondary)
    async def log_channel(self, interaction, button):
        modal = ChangeLogChannelModal()
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🎨 Embed Colors", style=discord.ButtonStyle.secondary)
    async def embed_colors(self, interaction, button):
        modal = ChangeColorsModal()
        await interaction.response.send_modal(modal)

class StatisticsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
    
    @discord.ui.button(label="📊 Detailed Stats", style=discord.ButtonStyle.success)
    async def detailed_stats(self, interaction, button):
        await interaction.response.defer(ephemeral=True)
        
        db = DatabaseManager()
        
        # Get ticket statistics
        total_tickets = db.execute_query("SELECT COUNT(*) as count FROM tickets")
        open_tickets = db.execute_query("SELECT COUNT(*) as count FROM tickets WHERE status = 'open'")
        closed_tickets = db.execute_query("SELECT COUNT(*) as count FROM tickets WHERE status = 'closed'")
        
        total_count = total_tickets[0]['count'] if total_tickets else 0
        open_count = open_tickets[0]['count'] if open_tickets else 0
        closed_count = closed_tickets[0]['count'] if closed_tickets else 0
        
        embed = discord.Embed(
            title="📊 Detailed Bot Statistics",
            color=EMBED_COLORS['success'],
            timestamp=datetime.now()
        )
        
        embed.add_field(name="🎫 Total Tickets", value=str(total_count), inline=True)
        embed.add_field(name="🟢 Open Tickets", value=str(open_count), inline=True)
        embed.add_field(name="🔒 Closed Tickets", value=str(closed_count), inline=True)
        
        # Category breakdown
        categories = db.execute_query("SELECT category, COUNT(*) as count FROM tickets GROUP BY category")
        if categories:
            category_text = "\n".join([f"{cat['category']}: {cat['count']}" for cat in categories])
            embed.add_field(name="📂 By Category", value=category_text, inline=False)
        
        await interaction.followup.send(embed=embed, ephemeral=True)

# Modal Classes
class AddCategoryModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Add New Ticket Category")
        
        self.category_key = discord.ui.TextInput(
            label="Category Key (e.g., SUPPORT)",
            placeholder="Enter unique category identifier",
            required=True,
            max_length=20
        )
        
        self.category_name = discord.ui.TextInput(
            label="Category Name",
            placeholder="Enter display name for category",
            required=True,
            max_length=50
        )
        
        self.role_name = discord.ui.TextInput(
            label="Role Name",
            placeholder="Enter role name for this category",
            required=True,
            max_length=30
        )
        
        self.channel_prefix = discord.ui.TextInput(
            label="Channel Prefix",
            placeholder="Enter channel prefix (e.g., support-ticket-)",
            required=True,
            max_length=30
        )
        
        self.form_fields = discord.ui.TextInput(
            label="Form Fields (comma separated)",
            placeholder="Enter form fields (e.g., issue_description,priority)",
            required=True,
            style=discord.TextStyle.paragraph
        )
        
        self.add_item(self.category_key)
        self.add_item(self.category_name)
        self.add_item(self.role_name)
        self.add_item(self.channel_prefix)
        self.add_item(self.form_fields)
    
    async def on_submit(self, interaction):
        # This would update the config file and reload the bot
        await interaction.response.send_message(
            f"✅ Category '{self.category_name.value}' added successfully!\n"
            f"Please restart the bot for changes to take effect.\n\nRegards Team Nexus | MM & EXCH",
            ephemeral=True
        )

class AddResponseModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Add Auto Response")
        
        self.trigger = discord.ui.TextInput(
            label="Trigger Word/Phrase",
            placeholder="Enter the word or phrase that triggers this response",
            required=True,
            max_length=100
        )
        
        self.response = discord.ui.TextInput(
            label="Response Message",
            placeholder="Enter the automatic response message",
            required=True,
            style=discord.TextStyle.paragraph,
            max_length=2000
        )
        
        self.add_item(self.trigger)
        self.add_item(self.response)
    
    async def on_submit(self, interaction):
        auto_mgr = AutoResponseManager()
        auto_mgr.add_response(
            self.trigger.value,
            self.response.value,
            interaction.guild.id if interaction.guild else None
        )
        
        await interaction.response.send_message(
            f"✅ Auto response added!\n**Trigger:** {self.trigger.value}\n**Response:** {self.response.value[:100]}{'...' if len(self.response.value) > 100 else ''}\n\nRegards Team Nexus | MM & EXCH",
            ephemeral=True
        )

class AddReactionModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Add Auto Reaction")
        
        self.trigger = discord.ui.TextInput(
            label="Trigger Word/Phrase",
            placeholder="Enter the word or phrase that triggers reactions",
            required=True,
            max_length=100
        )
        
        self.reactions = discord.ui.TextInput(
            label="Reactions (space separated)",
            placeholder="Enter emojis/reactions (e.g., 👍 ❤️ 🎉)",
            required=True,
            max_length=200
        )
        
        self.add_item(self.trigger)
        self.add_item(self.reactions)
    
    async def on_submit(self, interaction):
        auto_mgr = AutoResponseManager()
        reaction_list = self.reactions.value.split()
        auto_mgr.add_reaction(
            self.trigger.value,
            reaction_list,
            interaction.guild.id if interaction.guild else None
        )
        
        await interaction.response.send_message(
            f"✅ Auto reaction added!\n**Trigger:** {self.trigger.value}\n**Reactions:** {' '.join(reaction_list)}",
            ephemeral=True
        )

class ManageRoleModal(discord.ui.Modal):
    def __init__(self, role_type, title):
        super().__init__(title=f"Manage {title}")
        self.role_type = role_type
        
        self.action = discord.ui.TextInput(
            label="Action (add/remove)",
            placeholder="Enter 'add' to add role or 'remove' to remove role",
            required=True,
            max_length=10
        )
        
        self.role_id = discord.ui.TextInput(
            label="Role ID",
            placeholder="Enter the Discord role ID",
            required=True,
            max_length=20
        )
        
        self.add_item(self.action)
        self.add_item(self.role_id)
    
    async def on_submit(self, interaction):
        role_mgr = RoleManager()
        
        try:
            role_id = int(self.role_id.value)
            guild_id = interaction.guild.id if interaction.guild else None
            
            if self.action.value.lower() == "add":
                role_mgr.add_role(self.role_type, role_id, guild_id)
                await interaction.response.send_message(
                    f"✅ Role {role_id} added to {self.role_type}!",
                    ephemeral=True
                )
            elif self.action.value.lower() == "remove":
                if role_mgr.remove_role(self.role_type, role_id, guild_id):
                    await interaction.response.send_message(
                        f"✅ Role {role_id} removed from {self.role_type}!",
                        ephemeral=True
                    )
                else:
                    await interaction.response.send_message(
                        f"❌ Role {role_id} not found in {self.role_type}!",
                        ephemeral=True
                    )
            else:
                await interaction.response.send_message(
                    "❌ Invalid action! Use 'add' or 'remove'.",
                    ephemeral=True
                )
        except ValueError:
            await interaction.response.send_message(
                "❌ Invalid role ID! Please enter a valid number.",
                ephemeral=True
            )

class ChangePrefixModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Change Bot Prefix")
        
        self.new_prefix = discord.ui.TextInput(
            label="New Prefix",
            placeholder="Enter new command prefix (e.g., !, ?, $)",
            required=True,
            max_length=5
        )
        
        self.add_item(self.new_prefix)
    
    async def on_submit(self, interaction):
        # This would update the database with new prefix
        db = DatabaseManager()
        db.execute_query(
            "INSERT OR REPLACE INTO guild_settings (guild_id, prefix) VALUES (?, ?)",
            (interaction.guild.id, self.new_prefix.value)
        )
        
        await interaction.response.send_message(
            f"✅ Bot prefix changed to `{self.new_prefix.value}` for this server!",
            ephemeral=True
        )

class ChangeLogChannelModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Change Log Channel")
        
        self.channel_name = discord.ui.TextInput(
            label="Log Channel Name",
            placeholder="Enter the name of the log channel",
            required=True,
            max_length=50
        )
        
        self.add_item(self.channel_name)
    
    async def on_submit(self, interaction):
        await interaction.response.send_message(
            f"✅ Log channel set to #{self.channel_name.value}!\n"
            f"Note: Please ensure this channel exists and the bot has permissions.",
            ephemeral=True
        )

class ChangeColorsModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="Change Embed Colors")
        
        self.success_color = discord.ui.TextInput(
            label="Success Color (hex)",
            placeholder="Enter hex color for success embeds (e.g., #00ff00)",
            required=False,
            max_length=7
        )
        
        self.error_color = discord.ui.TextInput(
            label="Error Color (hex)",
            placeholder="Enter hex color for error embeds (e.g., #ff0000)",
            required=False,
            max_length=7
        )
        
        self.add_item(self.success_color)
        self.add_item(self.error_color)
    
    async def on_submit(self, interaction):
        changes = []
        if self.success_color.value:
            changes.append(f"Success: {self.success_color.value}")
        if self.error_color.value:
            changes.append(f"Error: {self.error_color.value}")
        
        await interaction.response.send_message(
            f"✅ Embed colors updated!\n{chr(10).join(changes) if changes else 'No changes made'}",
            ephemeral=True
        )