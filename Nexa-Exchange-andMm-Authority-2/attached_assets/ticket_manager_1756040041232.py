import discord
from discord.ext import commands
import asyncio
from datetime import datetime
import json
from database import DatabaseManager
from transcript_manager import TranscriptManager
from panel_manager import TicketFormModal
from config import TICKET_CATEGORIES, MAX_TICKETS_PER_USER, EMBED_COLORS

class TicketControlView(discord.ui.View):
    def __init__(self, ticket_data):
        super().__init__(timeout=None)
        self.ticket_data = ticket_data
    
    @discord.ui.button(label="Claim Ticket", style=discord.ButtonStyle.green, emoji="✋")
    async def claim_ticket(self, interaction, button):
        from main import bot  # Import here to avoid circular imports
        ticket_manager = TicketManager(bot)
        await ticket_manager.claim_ticket_interaction(interaction, self.ticket_data['ticket_id'])
    
    @discord.ui.button(label="Unclaim Ticket", style=discord.ButtonStyle.secondary, emoji="🚫")
    async def unclaim_ticket(self, interaction, button):
        from main import bot
        ticket_manager = TicketManager(bot)
        await ticket_manager.unclaim_ticket_interaction(interaction, self.ticket_data['ticket_id'])
    
    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.red, emoji="🔒")
    async def close_ticket(self, interaction, button):
        from main import bot
        ticket_manager = TicketManager(bot)
        await ticket_manager.close_ticket_interaction(interaction, self.ticket_data['ticket_id'])

class TicketManager:
    def __init__(self, bot):
        self.bot = bot
        self.db = DatabaseManager()
        self.transcript_manager = TranscriptManager(bot)
    
    async def create_ticket_from_panel(self, interaction, category, panel_name):
        """Handle ticket creation from panel button click"""
        # Show modal for form input
        modal = TicketFormModal(category, panel_name, self)
        await interaction.response.send_modal(modal)
    
    async def create_ticket_with_form(self, interaction, category, panel_name, form_data):
        """Create ticket after form submission"""
        user = interaction.user
        guild = interaction.guild
        
        # Check user limits
        user_limits = self.db.get_user_limits(user.id)
        if user_limits['open_tickets'] >= MAX_TICKETS_PER_USER:
            embed = discord.Embed(
                title="❌ Ticket Limit Reached",
                description=f"You can only have {MAX_TICKETS_PER_USER} open tickets at a time.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Generate ticket ID
        ticket_count = user_limits['total_tickets'] + 1
        ticket_id = f"{category.lower()}-{user.id}-{ticket_count:04d}"
        
        # Create ticket channel
        category_info = TICKET_CATEGORIES.get(category, {})
        channel_name = f"{category_info['channel_prefix']}{user.display_name}-{ticket_count:04d}".lower()
        
        # Find or create category for tickets
        ticket_category = discord.utils.get(guild.categories, name=f"{category} Tickets")
        if not ticket_category:
            try:
                ticket_category = await guild.create_category(f"{category} Tickets")
            except discord.Forbidden:
                embed = discord.Embed(
                    title="❌ Permission Error",
                    description="I don't have permission to create categories.",
                    color=EMBED_COLORS['error']
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
        
        # Set channel permissions
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True)
        }
        
        # Add support roles to permissions
        panel_data = self.db.get_panel(panel_name, guild.id)
        if panel_data and panel_data['support_roles']:
            support_roles = json.loads(panel_data['support_roles'])
            for role_id in support_roles:
                role = guild.get_role(role_id)
                if role:
                    overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
        
        try:
            channel = await guild.create_text_channel(
                channel_name,
                category=ticket_category,
                overwrites=overwrites
            )
        except discord.Forbidden:
            embed = discord.Embed(
                title="❌ Permission Error",
                description="I don't have permission to create channels.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Save ticket to database
        self.db.create_ticket(ticket_id, user.id, channel.id, category, form_data, panel_name)
        self.db.update_user_limits(user.id, 1, 1)
        
        # Create ticket embed
        embed = discord.Embed(
            title=f"🎫 Ticket: {ticket_id}",
            description=f"**Category:** {category_info['name']}\n**Created by:** {user.mention}",
            color=EMBED_COLORS.get(category, EMBED_COLORS['info']),
            timestamp=datetime.now()
        )
        
        # Add form data to embed
        if form_data:
            form_text = []
            for key, value in form_data.items():
                formatted_key = key.replace('_', ' ').title()
                form_text.append(f"**{formatted_key}:** {value}")
            embed.add_field(name="Ticket Details", value="\n".join(form_text), inline=False)
        
        embed.add_field(name="Status", value="🟢 Open", inline=True)
        embed.add_field(name="Claimed by", value="None", inline=True)
        
        # Get ticket data for view
        ticket_data = self.db.get_ticket(ticket_id)
        view = TicketControlView(ticket_data)
        
        # Send ticket message
        ticket_message = await channel.send(embed=embed, view=view)
        
        # Pin the ticket message
        try:
            await ticket_message.pin()
        except discord.Forbidden:
            pass
        
        # Ping ticket owner and support role
        ping_message = f"{user.mention}"
        role_name = category_info.get('role')
        if role_name:
            support_role = discord.utils.get(guild.roles, name=role_name)
            if support_role:
                ping_message += f" {support_role.mention}"
        
        ping_message += " New ticket created!"
        await channel.send(ping_message)
        
        # Send welcome message
        welcome_embed = discord.Embed(
            title="Welcome to your ticket!",
            description="A support member will be with you shortly. Please describe your issue in detail.",
            color=EMBED_COLORS['success']
        )
        await channel.send(embed=welcome_embed)
        
        # Respond to interaction
        embed = discord.Embed(
            title="✅ Ticket Created",
            description=f"Your ticket has been created: {channel.mention}",
            color=EMBED_COLORS['success']
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    async def create_ticket_command(self, ctx, category=None):
        """Create ticket via command"""
        if not category or category.upper() not in TICKET_CATEGORIES:
            available_categories = ", ".join(TICKET_CATEGORIES.keys())
            embed = discord.Embed(
                title="❌ Invalid Category",
                description=f"Please specify a valid category: {available_categories}",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        category = category.upper()
        user = ctx.author
        guild = ctx.guild
        
        # Check user limits
        user_limits = self.db.get_user_limits(user.id)
        if user_limits['open_tickets'] >= MAX_TICKETS_PER_USER:
            embed = discord.Embed(
                title="❌ Ticket Limit Reached",
                description=f"You can only have {MAX_TICKETS_PER_USER} open tickets at a time.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Generate ticket ID
        ticket_count = user_limits['total_tickets'] + 1
        ticket_id = f"{category.lower()}-{user.id}-{ticket_count:04d}"
        
        # Create ticket channel (similar to above but without form data)
        category_info = TICKET_CATEGORIES.get(category, {})
        channel_name = f"{category_info['channel_prefix']}{user.display_name}-{ticket_count:04d}".lower()
        
        # Find or create category for tickets
        ticket_category = discord.utils.get(guild.categories, name=f"{category} Tickets")
        if not ticket_category:
            try:
                ticket_category = await guild.create_category(f"{category} Tickets")
            except discord.Forbidden:
                embed = discord.Embed(
                    title="❌ Permission Error",
                    description="I don't have permission to create categories.",
                    color=EMBED_COLORS['error']
                )
                await ctx.send(embed=embed)
                return
        
        # Set channel permissions
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True)
        }
        
        try:
            channel = await guild.create_text_channel(
                channel_name,
                category=ticket_category,
                overwrites=overwrites
            )
        except discord.Forbidden:
            embed = discord.Embed(
                title="❌ Permission Error",
                description="I don't have permission to create channels.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Save ticket to database
        self.db.create_ticket(ticket_id, user.id, channel.id, category)
        self.db.update_user_limits(user.id, 1, 1)
        
        # Create and send ticket embed
        embed = discord.Embed(
            title=f"🎫 Ticket: {ticket_id}",
            description=f"**Category:** {category_info['name']}\n**Created by:** {user.mention}",
            color=EMBED_COLORS.get(category, EMBED_COLORS['info']),
            timestamp=datetime.now()
        )
        embed.add_field(name="Status", value="🟢 Open", inline=True)
        embed.add_field(name="Claimed by", value="None", inline=True)
        
        ticket_data = self.db.get_ticket(ticket_id)
        view = TicketControlView(ticket_data)
        
        ticket_message = await channel.send(embed=embed, view=view)
        
        try:
            await ticket_message.pin()
        except discord.Forbidden:
            pass
        
        # Ping ticket owner and support role
        ping_message = f"{user.mention}"
        role_name = category_info.get('role')
        if role_name:
            support_role = discord.utils.get(guild.roles, name=role_name)
            if support_role:
                ping_message += f" {support_role.mention}"
        
        ping_message += " New ticket created!"
        await channel.send(ping_message)
        
        # Send welcome message
        welcome_embed = discord.Embed(
            title="Welcome to your ticket!",
            description="A support member will be with you shortly. Please describe your issue in detail.",
            color=EMBED_COLORS['success']
        )
        await channel.send(embed=welcome_embed)
        
        # Success message
        embed = discord.Embed(
            title="✅ Ticket Created",
            description=f"Your ticket has been created: {channel.mention}",
            color=EMBED_COLORS['success']
        )
        await ctx.send(embed=embed)
    
    async def claim_ticket_interaction(self, interaction, ticket_id):
        """Handle claim ticket button interaction"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if ticket owner is trying to claim their own ticket
        if ticket_data['user_id'] == interaction.user.id:
            embed = discord.Embed(
                title="❌ Cannot Claim",
                description="You cannot claim your own ticket.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if already claimed
        if ticket_data['claimed_by']:
            claimer = await self.bot.fetch_user(ticket_data['claimed_by'])
            embed = discord.Embed(
                title="❌ Already Claimed",
                description=f"This ticket is already claimed by {claimer.display_name}.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Claim the ticket
        self.db.claim_ticket(ticket_id, interaction.user.id)
        
        # Update the ticket embed
        await self.update_ticket_embed(interaction.channel, ticket_id)
        
        embed = discord.Embed(
            title="✅ Ticket Claimed",
            description=f"You have successfully claimed ticket `{ticket_id}`.",
            color=EMBED_COLORS['success']
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        
        # Notify in channel
        await interaction.followup.send(f"🎯 {interaction.user.mention} has claimed this ticket.")
    
    async def unclaim_ticket_interaction(self, interaction, ticket_id):
        """Handle unclaim ticket button interaction"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if ticket is claimed by this user
        if ticket_data['claimed_by'] != interaction.user.id:
            embed = discord.Embed(
                title="❌ Cannot Unclaim",
                description="You can only unclaim tickets that you have claimed.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Unclaim the ticket
        self.db.unclaim_ticket(ticket_id)
        
        # Update the ticket embed
        await self.update_ticket_embed(interaction.channel, ticket_id)
        
        embed = discord.Embed(
            title="✅ Ticket Unclaimed",
            description=f"You have unclaimed ticket `{ticket_id}`.",
            color=EMBED_COLORS['success']
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        
        # Notify in channel
        await interaction.followup.send(f"🔓 {interaction.user.mention} has unclaimed this ticket.")
    
    async def close_ticket_interaction(self, interaction, ticket_id):
        """Handle close ticket button interaction"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error", 
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check permissions (ticket owner or staff)
        is_owner = ticket_data['user_id'] == interaction.user.id
        is_staff = any(role.name in ['Admin', 'Moderator', 'Support'] for role in interaction.user.roles)
        
        if not (is_owner or is_staff):
            embed = discord.Embed(
                title="❌ No Permission",
                description="Only the ticket owner or staff can close tickets.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Confirm closure
        embed = discord.Embed(
            title="🔒 Close Ticket",
            description="Are you sure you want to close this ticket? This action cannot be undone.",
            color=EMBED_COLORS['warning']
        )
        
        view = discord.ui.View()
        
        async def confirm_close(interaction):
            await self.close_ticket(interaction.channel, ticket_id)
            await interaction.response.send_message("✅ Ticket is being closed...", ephemeral=True)
        
        async def cancel_close(interaction):
            await interaction.response.send_message("❌ Ticket closure cancelled.", ephemeral=True)
        
        confirm_button = discord.ui.Button(label="Confirm Close", style=discord.ButtonStyle.danger)
        cancel_button = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.secondary)
        
        confirm_button.callback = confirm_close
        cancel_button.callback = cancel_close
        
        view.add_item(confirm_button)
        view.add_item(cancel_button)
        
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
    
    async def close_ticket(self, channel, ticket_id):
        """Close a ticket"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            return
        
        # Mark as closed in database
        self.db.close_ticket(ticket_id)
        self.db.update_user_limits(ticket_data['user_id'], -1, 0)  # Decrease open ticket count
        
        # Generate and distribute transcript
        transcript_path = await self.transcript_manager.generate_transcript(channel, ticket_data)
        if transcript_path:
            await self.transcript_manager.distribute_transcript(channel.guild, ticket_data, transcript_path)
            # Clean up file after 5 minutes
            asyncio.create_task(self.transcript_manager.cleanup_transcript_file(transcript_path))
        
        # Send closing message
        embed = discord.Embed(
            title="🔒 Ticket Closed",
            description=f"Ticket `{ticket_id}` has been closed.\nTranscripts have been sent to relevant parties.",
            color=EMBED_COLORS['warning']
        )
        await channel.send(embed=embed)
        
        # Delete channel after delay
        await asyncio.sleep(5)
        try:
            await channel.delete(reason=f"Ticket {ticket_id} closed")
        except discord.NotFound:
            pass  # Channel already deleted
        except Exception as e:
            print(f"Error deleting channel: {e}")
    
    async def update_ticket_embed(self, channel, ticket_id):
        """Update the ticket embed with current information"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            return
        
        # Find the pinned message (ticket embed)
        pinned_messages = await channel.pins()
        ticket_message = None
        
        for message in pinned_messages:
            if message.author == self.bot.user and message.embeds:
                embed = message.embeds[0]
                if f"Ticket: {ticket_id}" in embed.title:
                    ticket_message = message
                    break
        
        if not ticket_message:
            return
        
        # Update embed
        embed = ticket_message.embeds[0]
        
        # Update status field
        for i, field in enumerate(embed.fields):
            if field.name == "Status":
                embed.set_field_at(i, name="Status", value="🟢 Open", inline=True)
            elif field.name == "Claimed by":
                if ticket_data['claimed_by']:
                    claimer = await self.bot.fetch_user(ticket_data['claimed_by'])
                    embed.set_field_at(i, name="Claimed by", value=claimer.mention, inline=True)
                else:
                    embed.set_field_at(i, name="Claimed by", value="None", inline=True)
        
        # Update the message
        view = TicketControlView(ticket_data)
        try:
            await ticket_message.edit(embed=embed, view=view)
        except Exception as e:
            print(f"Error updating ticket embed: {e}")
