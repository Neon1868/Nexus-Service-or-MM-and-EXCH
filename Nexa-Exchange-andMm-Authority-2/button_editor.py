import discord
from discord.ext import commands
import json
import os
from config import EMBED_COLORS

class ButtonConfigManager:
    def __init__(self):
        self.config_file = "button_config.json"
        self.load_config()
    
    def load_config(self):
        """Load button configuration from file"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    self.config = json.load(f)
            except:
                self.config = self.get_default_config()
        else:
            self.config = self.get_default_config()
    
    def save_config(self):
        """Save button configuration to file"""
        try:
            with open(self.config_file, 'w') as f:
                json.dump(self.config, f, indent=2)
            return True
        except Exception as e:
            print(f"Error saving button config: {e}")
            return False
    
    def get_default_config(self):
        """Get default button configuration"""
        return {
            "claim_button": {
                "label": "Claim Ticket",
                "emoji": "🎫",
                "color": "primary"
            },
            "unclaim_button": {
                "label": "Unclaim Ticket", 
                "emoji": "🔓",
                "color": "secondary"
            },
            "close_button": {
                "label": "Close Ticket",
                "emoji": "🔒",
                "color": "danger"
            },
            "done_button": {
                "label": "Mark as Done",
                "emoji": "✅",
                "color": "success"
            },
            "delete_button": {
                "label": "Delete Ticket",
                "emoji": "🗑️",
                "color": "danger"
            },
            "create_ticket_button": {
                "label": "Create Ticket",
                "emoji": "📋",
                "color": "success"
            },
            "rates_button": {
                "label": "Rates",
                "emoji": "💰",
                "color": "primary"
            }
        }
    
    def get_button_config(self, button_type):
        """Get configuration for a specific button"""
        return self.config.get(button_type, self.get_default_config().get(button_type, {}))
    
    def update_button_config(self, button_type, label=None, emoji=None, color=None):
        """Update button configuration"""
        if button_type not in self.config:
            self.config[button_type] = self.get_default_config().get(button_type, {})
        
        if label is not None:
            self.config[button_type]["label"] = label
        if emoji is not None:
            self.config[button_type]["emoji"] = emoji
        if color is not None:
            self.config[button_type]["color"] = color
        
        return self.save_config()
    
    def get_discord_color(self, color_name):
        """Convert color name to Discord ButtonStyle"""
        color_map = {
            "primary": discord.ButtonStyle.primary,
            "secondary": discord.ButtonStyle.secondary,
            "success": discord.ButtonStyle.success,
            "danger": discord.ButtonStyle.danger,
            "red": discord.ButtonStyle.danger,
            "green": discord.ButtonStyle.success,
            "blue": discord.ButtonStyle.primary,
            "gray": discord.ButtonStyle.secondary,
            "grey": discord.ButtonStyle.secondary
        }
        return color_map.get(color_name.lower(), discord.ButtonStyle.primary)

class ButtonEditModal(discord.ui.Modal):
    def __init__(self, button_type, config_manager):
        super().__init__(title=f"Edit {button_type.replace('_', ' ').title()}")
        self.button_type = button_type
        self.config_manager = config_manager
        
        current_config = config_manager.get_button_config(button_type)
        
        self.label_input = discord.ui.TextInput(
            label="Button Label",
            placeholder="Enter button text",
            default=current_config.get("label", ""),
            max_length=80,
            required=True
        )
        self.add_item(self.label_input)
        
        self.emoji_input = discord.ui.TextInput(
            label="Button Emoji",
            placeholder="Enter emoji (optional)",
            default=current_config.get("emoji", ""),
            max_length=10,
            required=False
        )
        self.add_item(self.emoji_input)
        
        self.color_input = discord.ui.TextInput(
            label="Button Color",
            placeholder="primary, secondary, success, danger, red, green, blue, gray",
            default=current_config.get("color", "primary"),
            max_length=20,
            required=True
        )
        self.add_item(self.color_input)
    
    async def on_submit(self, interaction):
        """Handle button edit submission"""
        success = self.config_manager.update_button_config(
            self.button_type,
            label=self.label_input.value,
            emoji=self.emoji_input.value if self.emoji_input.value else None,
            color=self.color_input.value
        )
        
        if success:
            embed = discord.Embed(
                title="✅ Button Updated",
                description=f"**{self.button_type.replace('_', ' ').title()}** has been updated successfully!\n\n**Label:** {self.label_input.value}\n**Emoji:** {self.emoji_input.value or 'None'}\n**Color:** {self.color_input.value}",
                color=EMBED_COLORS['success']
            )
        else:
            embed = discord.Embed(
                title="❌ Update Failed",
                description="Failed to save button configuration. Please try again.",
                color=EMBED_COLORS['error']
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

class ButtonEditView(discord.ui.View):
    def __init__(self, config_manager):
        super().__init__(timeout=300)
        self.config_manager = config_manager
    
    @discord.ui.button(label="🎫 Claim Button", style=discord.ButtonStyle.primary, row=0)
    async def edit_claim_button(self, interaction, button):
        modal = ButtonEditModal("claim_button", self.config_manager)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔓 Unclaim Button", style=discord.ButtonStyle.secondary, row=0)
    async def edit_unclaim_button(self, interaction, button):
        modal = ButtonEditModal("unclaim_button", self.config_manager)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🔒 Close Button", style=discord.ButtonStyle.danger, row=0)
    async def edit_close_button(self, interaction, button):
        modal = ButtonEditModal("close_button", self.config_manager)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="✅ Done Button", style=discord.ButtonStyle.success, row=1)
    async def edit_done_button(self, interaction, button):
        modal = ButtonEditModal("done_button", self.config_manager)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="🗑️ Delete Button", style=discord.ButtonStyle.danger, row=1)
    async def edit_delete_button(self, interaction, button):
        modal = ButtonEditModal("delete_button", self.config_manager)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="📋 Create Ticket Button", style=discord.ButtonStyle.success, row=1)
    async def edit_create_button(self, interaction, button):
        modal = ButtonEditModal("create_ticket_button", self.config_manager)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="💰 Rates Button", style=discord.ButtonStyle.primary, row=2)
    async def edit_rates_button(self, interaction, button):
        modal = ButtonEditModal("rates_button", self.config_manager)
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="📋 View All Buttons", style=discord.ButtonStyle.secondary, row=2)
    async def view_all_buttons(self, interaction, button):
        embed = discord.Embed(
            title="🎨 Current Button Configuration",
            description="Current settings for all buttons",
            color=EMBED_COLORS['info']
        )
        
        for button_type, config in self.config_manager.config.items():
            button_name = button_type.replace('_', ' ').title()
            embed.add_field(
                name=f"{config.get('emoji', '')} {button_name}",
                value=f"**Label:** {config.get('label', 'N/A')}\n**Color:** {config.get('color', 'N/A')}",
                inline=True
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @discord.ui.button(label="🔄 Reset to Default", style=discord.ButtonStyle.danger, row=2)
    async def reset_buttons(self, interaction, button):
        self.config_manager.config = self.config_manager.get_default_config()
        success = self.config_manager.save_config()
        
        if success:
            embed = discord.Embed(
                title="✅ Buttons Reset",
                description="All buttons have been reset to default configuration.",
                color=EMBED_COLORS['success']
            )
        else:
            embed = discord.Embed(
                title="❌ Reset Failed",
                description="Failed to reset button configuration.",
                color=EMBED_COLORS['error']
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

# Global instance
button_config_manager = ButtonConfigManager()