import discord
from discord.ext import commands
import asyncio
from datetime import datetime
import json
from database import DatabaseManager
from transcript_manager import TranscriptManager
from panel_manager import TicketFormModal
from config import TICKET_CATEGORIES, MAX_TICKETS_PER_USER, EMBED_COLORS, PING_ROLE_ID, TICKET_ACCESS_ROLE_ID, EXCHANGER_ROLE_ID, CLOSED_TICKETS_CATEGORY_ID, DELETE_TICKETS_ROLE_ID
from button_editor import button_config_manager

class AmountSelectorView(discord.ui.View):
    def __init__(self, user, category, panel_name, ticket_manager):
        super().__init__(timeout=300)
        self.user = user
        self.category = category
        self.panel_name = panel_name
        self.ticket_manager = ticket_manager
        self.current_amount = ""
        self.payment_method = None  # Will be set when payment method is selected
        self.crypto_type = None  # Will be set when crypto type is selected
        self.receiving_crypto = None  # Will be set when receiving crypto is selected for I2C
        
        # Add number buttons in rows
        # Row 1: 1, 2, 3
        for i in range(1, 4):
            button = discord.ui.Button(label=str(i), style=discord.ButtonStyle.secondary, row=0)
            button.callback = self.create_number_callback(str(i))
            self.add_item(button)
        
        # Row 2: 4, 5, 6
        for i in range(4, 7):
            button = discord.ui.Button(label=str(i), style=discord.ButtonStyle.secondary, row=1)
            button.callback = self.create_number_callback(str(i))
            self.add_item(button)
        
        # Row 3: 7, 8, 9
        for i in range(7, 10):
            button = discord.ui.Button(label=str(i), style=discord.ButtonStyle.secondary, row=2)
            button.callback = self.create_number_callback(str(i))
            self.add_item(button)
        
        # Row 4: Clear, 0, Decimal Point, Backspace
        clear_button = discord.ui.Button(label="Clear", style=discord.ButtonStyle.danger, row=3, emoji="🗑️")
        clear_button.callback = self.clear_amount
        self.add_item(clear_button)
        
        zero_button = discord.ui.Button(label="0", style=discord.ButtonStyle.secondary, row=3)
        zero_button.callback = self.create_number_callback("0")
        self.add_item(zero_button)
        
        decimal_button = discord.ui.Button(label=".", style=discord.ButtonStyle.secondary, row=3)
        decimal_button.callback = self.add_decimal_point
        self.add_item(decimal_button)
        
        backspace_button = discord.ui.Button(label="⬅️", style=discord.ButtonStyle.secondary, row=3)
        backspace_button.callback = self.backspace
        self.add_item(backspace_button)
        
        # Row 5: Confirm button
        confirm_button = discord.ui.Button(label="Confirm Amount", style=discord.ButtonStyle.success, row=4, emoji="✅")
        confirm_button.callback = self.confirm_amount
        self.add_item(confirm_button)
    
    def create_number_callback(self, number):
        async def callback(interaction):
            if interaction.user != self.user:
                await interaction.response.send_message("❌ This is not your ticket creation!", ephemeral=True)
                return
            
            # Limit amount to reasonable length
            if len(self.current_amount) >= 12:  # Increased to allow for decimals
                await interaction.response.send_message("❌ Amount too long! Maximum 12 characters.", ephemeral=True)
                return
            
            self.current_amount += number
            await self.update_embed(interaction)
        return callback
    
    async def clear_amount(self, interaction):
        if interaction.user != self.user:
            await interaction.response.send_message("❌ This is not your ticket creation!", ephemeral=True)
            return
        
        self.current_amount = ""
        await self.update_embed(interaction)
    
    async def add_decimal_point(self, interaction):
        if interaction.user != self.user:
            await interaction.response.send_message("❌ This is not your ticket creation!", ephemeral=True)
            return
        
        # Only allow one decimal point
        if "." in self.current_amount:
            await interaction.response.send_message("❌ Only one decimal point allowed!", ephemeral=True)
            return
        
        # Don't allow decimal point as first character
        if not self.current_amount:
            await interaction.response.send_message("❌ Enter a number before decimal point!", ephemeral=True)
            return
        
        # Limit total length including decimal point
        if len(self.current_amount) >= 10:
            await interaction.response.send_message("❌ Amount too long! Maximum 10 characters.", ephemeral=True)
            return
        
        self.current_amount += "."
        await self.update_embed(interaction)
    
    async def backspace(self, interaction):
        if interaction.user != self.user:
            await interaction.response.send_message("❌ This is not your ticket creation!", ephemeral=True)
            return
        
        self.current_amount = self.current_amount[:-1]
        await self.update_embed(interaction)
    
    async def update_embed(self, interaction):
        category_info = TICKET_CATEGORIES.get(self.category, {})
        amount_type = "USD" if self.category == "C2I" else ("INR" if 'inr_amount' in category_info.get('form_fields', []) else "USD")
        
        embed = discord.Embed(
            title=f"💰 Enter {amount_type} Amount - {category_info['name']}",
            description=f"Use the buttons below to enter your {amount_type} amount",
            color=EMBED_COLORS['info']
        )
        
        # Show current amount
        display_amount = self.current_amount if self.current_amount else "0"
        embed.add_field(
            name=f"Current Amount",
            value=f"**{amount_type} {display_amount}**",
            inline=False
        )
        
        # Show calculation if amount is entered
        if self.current_amount and self.current_amount != "0":
            from main import calculate_amount
            calculated_amount, calculation_msg = calculate_amount(
                self.current_amount, self.category, interaction.guild.id
            )
            
            if calculated_amount and calculation_msg:
                if self.category == "I2C":
                    conv_display = f"**${calculated_amount:.2f}**\n{calculation_msg}"
                elif self.category == "C2I":
                    conv_display = f"**₹{calculated_amount:.2f}**\n{calculation_msg}"
                else:
                    conv_display = f"**₹{calculated_amount:.2f}**\n{calculation_msg}"
                
                embed.add_field(
                    name="💱 Calculated Conversion",
                    value=conv_display,
                    inline=False
                )
                
                # Show confirmation message as user requested for all categories
                if self.category == "I2C":
                    embed.add_field(
                        name="📋 Confirmation Preview",
                        value=f"You Are Doing I2C\nPaying INR = ₹{self.current_amount}\nReceiving Crypto = ${calculated_amount:.2f}",
                        inline=False
                    )
                elif self.category == "C2I":
                    embed.add_field(
                        name="📋 Confirmation Preview", 
                        value=f"You Are Doing C2I\nPaying Crypto = ${self.current_amount}\nReceiving INR = ₹{calculated_amount:.2f}",
                        inline=False
                    )
                elif self.category == "C2C":
                    embed.add_field(
                        name="📋 Confirmation Preview",
                        value=f"You Are Doing C2C\nExchange Amount = ₹{self.current_amount}\nFee = ₹{calculated_amount:.2f}",
                        inline=False
                    )
        
        embed.set_footer(text="Click numbers to build amount • Click ✅ to confirm - Team Nexus | MM & EXCH")
        
        await interaction.response.edit_message(embed=embed, view=self)
    
    async def confirm_amount(self, interaction):
        try:
            if interaction.user != self.user:
                await interaction.response.send_message("❌ This is not your ticket creation!", ephemeral=True)
                return
            
            if not self.current_amount or self.current_amount == "0" or self.current_amount.endswith("."):
                await interaction.response.send_message("❌ Please enter a valid amount first!", ephemeral=True)
                return
            
            # Validate decimal format
            try:
                float_amount = float(self.current_amount)
                if float_amount <= 0:
                    await interaction.response.send_message("❌ Amount must be greater than 0!", ephemeral=True)
                    return
                        
            except ValueError:
                await interaction.response.send_message("❌ Invalid amount format!", ephemeral=True)
                return
            
            # Create form data with amount and selection
            form_data = {
                'inr_amount': self.current_amount
            }
            
            # Add payment method or crypto type based on what was selected
            if hasattr(self, 'payment_method') and self.payment_method:
                form_data['payment_method'] = self.payment_method
            if hasattr(self, 'crypto_type') and self.crypto_type:
                form_data['crypto_type'] = self.crypto_type
            if hasattr(self, 'receiving_crypto') and self.receiving_crypto:
                form_data['receiving_crypto'] = self.receiving_crypto
            
            # Create the ticket directly with the collected data
            await self.ticket_manager.create_ticket_with_form(
                interaction, self.category, self.panel_name, form_data
            )
        except Exception as e:
            print(f"Error in confirm_amount: {e}")
            if not interaction.response.is_done():
                await interaction.response.send_message("❌ An error occurred while creating your ticket. Please try again.", ephemeral=True)
            else:
                await interaction.followup.send("❌ An error occurred while creating your ticket. Please try again.", ephemeral=True)
    
    async def handle_additional_fields(self, interaction, form_data):
        """Handle additional fields like crypto types for C2C tickets"""
        category_info = TICKET_CATEGORIES.get(self.category, {})
        form_fields = category_info.get('form_fields', [])
        
        remaining_fields = [field for field in form_fields if 'amount' not in field]
        
        if remaining_fields:
            # Show modal for remaining fields
            modal = AdditionalFieldsModal(self.category, self.panel_name, self.ticket_manager, form_data)
            await interaction.response.send_modal(modal)
        else:
            # No additional fields, proceed with ticket creation
            await self.ticket_manager.create_ticket_with_form(
                interaction, self.category, self.panel_name, form_data
            )

class AdditionalFieldsModal(discord.ui.Modal):
    def __init__(self, category, panel_name, ticket_manager, form_data):
        super().__init__(title=f"Additional Info - {category}")
        self.category = category
        self.panel_name = panel_name
        self.ticket_manager = ticket_manager
        self.form_data = form_data
        
        # Add fields based on category (excluding amount fields)
        category_info = TICKET_CATEGORIES.get(category, {})
        form_fields = category_info.get('form_fields', [])
        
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
        
        if 'issue_description' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Issue Description",
                placeholder="Please describe your issue in detail...",
                required=True,
                max_length=500,
                style=discord.TextStyle.paragraph
            ))
        
        if 'application_details' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Application Details",
                placeholder="Why do you want to join our staff? Include experience...",
                required=True,
                max_length=500,
                style=discord.TextStyle.paragraph
            ))
        
        if 'report_details' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Report Details",
                placeholder="Please provide details about what you want to report...",
                required=True,
                max_length=500,
                style=discord.TextStyle.paragraph
            ))
        
        if 'donation_amount' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Donation Amount",
                placeholder="Enter donation amount (e.g., $50, ₹500)",
                required=True,
                max_length=20
            ))
    
    async def on_submit(self, interaction):
        # Collect additional form data
        for item in self.children:
            if isinstance(item, discord.ui.TextInput) and item.label:
                key = item.label.lower().replace(' ', '_')
                self.form_data[key] = item.value
        
        # Create the ticket with all data
        await self.ticket_manager.create_ticket_with_form(
            interaction, self.category, self.panel_name, self.form_data
        )

class PaymentConfirmationView(discord.ui.View):
    def __init__(self, owner_id, ticket_id, claimer_id):
        super().__init__(timeout=600)  # 10 minutes timeout
        self.owner_id = owner_id
        self.ticket_id = ticket_id
        self.claimer_id = claimer_id
    
    @discord.ui.button(label="✅ Payment Received", style=discord.ButtonStyle.green, emoji="💰")
    async def confirm_payment_received(self, interaction, button):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("❌ Only the ticket owner can confirm payment received!", ephemeral=True)
            return
        
        # Get ticket data and claimer info
        from main import db
        ticket_data = db.get_ticket(self.ticket_id)
        claimer = interaction.guild.get_member(self.claimer_id)
        
        if not ticket_data or not claimer:
            await interaction.response.send_message("❌ Error: Could not find ticket or claimer data.", ephemeral=True)
            return
        
        try:
            # 1. Rename the channel to indicate deal completion
            new_name = f"deal-completed-{interaction.user.display_name.lower()}-{claimer.display_name.lower()}"
            await interaction.channel.edit(name=new_name)
            
            # 2. Close the ticket in database
            db.close_ticket(self.ticket_id)
            
            # 3. Create deal record for profiles
            form_data = json.loads(ticket_data.get('form_data', '{}'))
            deal_amount = 0.0
            for key, value in form_data.items():
                if 'amount' in key.lower():
                    try:
                        deal_amount = float(value)
                        break
                    except:
                        pass
            
            # Add deal to database
            db.execute_query("""
                INSERT INTO deals (guild_id, ticket_id, staff_user_id, client_user_id, deal_amount, category)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (interaction.guild.id, self.ticket_id, self.claimer_id, self.owner_id, deal_amount, ticket_data['category']))
            
            # 4. Record successful deal for staff member
            db.record_successful_deal(interaction.guild.id, self.claimer_id, deal_amount)
            
            # 5. Generate and distribute transcript properly
            from transcript_manager import TranscriptManager
            transcript_manager = TranscriptManager(interaction.client)
            transcript_path = await transcript_manager.generate_transcript(interaction.channel, ticket_data)
            
            if transcript_path:
                # Properly distribute transcript to owner, claimer, and logs
                ticket_data['channel_id'] = interaction.channel.id
                await transcript_manager.distribute_transcript(interaction.guild, ticket_data, transcript_path)
                print(f"✅ Transcript distributed: {transcript_path}")
            else:
                print("❌ Failed to generate transcript")
            
            # 6. Generate vouch message based on category
            vouch_message = self.generate_vouch_message(ticket_data, claimer, form_data, deal_amount)
            
            # 7. Move ticket to closed category
            await self.move_to_closed_category(interaction.channel, interaction.guild)
            
            # 8. Confirmation message with vouch
            embed = discord.Embed(
                title="✅ Deal Completed Successfully",
                description=f"**Payment confirmed by:** {interaction.user.mention}\n**Deal handled by:** {claimer.mention}\n**Amount:** ₹{deal_amount}\n\n✅ Profiles updated\n✅ Deal recorded\n✅ Transcript sent",
                color=EMBED_COLORS['success']
            )
            
            if vouch_message:
                embed.add_field(
                    name="📝 Vouch Message",
                    value=f"```{vouch_message}```",
                    inline=False
                )
            
            embed.set_footer(text="Moderators can now use !delete to remove this ticket")
            
            await interaction.response.edit_message(embed=embed, view=None)
            
            # Send vouch message to the channel
            if vouch_message:
                await interaction.followup.send(vouch_message)
            
        except Exception as e:
            await interaction.response.send_message(f"❌ Error completing deal: {e}", ephemeral=True)
    
    @discord.ui.button(label="❌ Payment NOT Received", style=discord.ButtonStyle.red, emoji="🚫")
    async def deny_payment(self, interaction, button):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("❌ Only the ticket owner can respond!", ephemeral=True)
            return
        
        embed = discord.Embed(
            title="❌ Payment Not Confirmed",
            description=f"{interaction.user.mention} has indicated payment was **NOT** received.\n\nPlease resolve this issue before marking the deal as complete.",
            color=EMBED_COLORS['error']
        )
        embed.set_footer(text="Contact support if needed")
        
        await interaction.response.edit_message(embed=embed, view=None)
    
    def generate_vouch_message(self, ticket_data, claimer, form_data, deal_amount):
        """Generate vouch message based on ticket category"""
        category = ticket_data['category'].upper()
        
        # Extract payment method and crypto types from form data
        payment_method = form_data.get('payment_method', 'Unknown')
        crypto_type = form_data.get('crypto_type', 'Unknown')
        receiving_crypto = form_data.get('receiving_crypto', 'Unknown')
        
        # Format decimal amount properly - remove trailing zeros and handle very small/large numbers
        if deal_amount == int(deal_amount):
            # If it's a whole number, display without decimals
            formatted_amount = f"{int(deal_amount)}"
        else:
            # For decimals, use appropriate precision and remove trailing zeros
            formatted_amount = f"{deal_amount:.10f}".rstrip('0').rstrip('.')
        
        if category == "I2C":
            # I2C: "+vouch [claimer_id] LEGIT EXCHANGED ₹[amount] [payment_method TO crypto]"
            return f"+vouch {claimer.id} LEGIT EXCHANGED ₹{formatted_amount} {payment_method} TO {crypto_type}"
        elif category == "C2I":
            # C2I: "+vouch [claimer_id] LEGIT EXCHANGED $[amount] [crypto TO INR]"
            return f"+vouch {claimer.id} LEGIT EXCHANGED ₹{formatted_amount} {crypto_type} TO INR"
        elif category == "C2C":
            # C2C: "+vouch [claimer_id] LEGIT EXCHANGED $[amount] [crypto TO crypto]"
            sending_crypto = crypto_type
            return f"+vouch {claimer.id} LEGIT EXCHANGED ₹{formatted_amount} {sending_crypto} TO {receiving_crypto}"
        
        return None
    
    async def move_to_closed_category(self, channel, guild):
        """Move ticket to closed tickets category"""
        try:
            closed_category = guild.get_channel(CLOSED_TICKETS_CATEGORY_ID)
            if closed_category and closed_category != channel.category:
                await channel.edit(category=closed_category)
        except Exception as e:
            print(f"Error moving ticket to closed category: {e}")
    
    async def update_user_profiles(self, guild_id, staff_user_id, client_user_id, deal_amount):
        """Update both staff and client profiles with completed deal"""
        from main import db
        
        # Update staff profile
        db.execute_query("""
            INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, total_amount)
            VALUES (?, ?, 'staff', 1, ?)
            ON CONFLICT(guild_id, user_id, profile_type) DO UPDATE SET
                deals_completed = deals_completed + 1,
                total_amount = total_amount + ?,
                last_activity = CURRENT_TIMESTAMP
        """, (guild_id, staff_user_id, deal_amount, deal_amount))
        
        # Update client profile
        db.execute_query("""
            INSERT INTO user_profiles (guild_id, user_id, profile_type, deals_completed, total_amount)
            VALUES (?, ?, 'client', 1, ?)
            ON CONFLICT(guild_id, user_id, profile_type) DO UPDATE SET
                deals_completed = deals_completed + 1,
                total_amount = total_amount + ?,
                last_activity = CURRENT_TIMESTAMP
        """, (guild_id, client_user_id, deal_amount, deal_amount))
    
    async def send_transcript(self, interaction, ticket_data, claimer):
        """Generate and send transcript as txt file"""
        transcript_manager = TranscriptManager(interaction.client)
        
        # Generate transcript file
        transcript_file = await transcript_manager.generate_transcript(
            interaction.channel, 
            ticket_data
        )
        
        if transcript_file:
            # Send to ticket owner via DM
            try:
                ticket_owner = interaction.guild.get_member(ticket_data['user_id'])
                if ticket_owner:
                    await ticket_owner.send(
                        content=f"📋 **Transcript for ticket {ticket_data['ticket_id']}**\nDeal completed successfully!",
                        file=discord.File(transcript_file)
                    )
            except:
                pass
            
            # Send to ticket claimer via DM
            try:
                await claimer.send(
                    content=f"📋 **Transcript for ticket {ticket_data['ticket_id']}**\nDeal completed successfully!",
                    file=discord.File(transcript_file)
                )
            except:
                pass
            
            # Send to logs channel
            from config import TICKET_LOGS_CHANNEL
            logs_channel = interaction.guild.get_channel(TICKET_LOGS_CHANNEL)
            if logs_channel:
                try:
                    await logs_channel.send(
                        content=f"📋 **Deal Completed Transcript**\nTicket: {ticket_data['ticket_id']}\nOwner: <@{ticket_data['user_id']}>\nHandler: {claimer.mention}",
                        file=discord.File(transcript_file)
                    )
                except:
                    pass


class TicketControlView(discord.ui.View):
    def __init__(self, ticket_data):
        super().__init__(timeout=None)
        self.ticket_data = ticket_data
        
        # Get button configurations
        claim_config = button_config_manager.get_button_config("claim_button")
        unclaim_config = button_config_manager.get_button_config("unclaim_button")
        close_config = button_config_manager.get_button_config("close_button")
        done_config = button_config_manager.get_button_config("done_button")
        delete_config = button_config_manager.get_button_config("delete_button")
        
        # Create customizable buttons
        claim_button = discord.ui.Button(
            label=claim_config.get("label", "Claim Ticket"),
            style=button_config_manager.get_discord_color(claim_config.get("color", "success")),
            emoji=claim_config.get("emoji", "✋"),
            custom_id=f"claim_{ticket_data['ticket_id']}"
        )
        claim_button.callback = self.claim_ticket
        self.add_item(claim_button)
        
        unclaim_button = discord.ui.Button(
            label=unclaim_config.get("label", "Unclaim Ticket"),
            style=button_config_manager.get_discord_color(unclaim_config.get("color", "secondary")),
            emoji=unclaim_config.get("emoji", "🚫"),
            custom_id=f"unclaim_{ticket_data['ticket_id']}"
        )
        unclaim_button.callback = self.unclaim_ticket
        self.add_item(unclaim_button)
        
        close_button = discord.ui.Button(
            label=close_config.get("label", "Close Ticket"),
            style=button_config_manager.get_discord_color(close_config.get("color", "danger")),
            emoji=close_config.get("emoji", "🔒"),
            custom_id=f"close_{ticket_data['ticket_id']}"
        )
        close_button.callback = self.close_ticket
        self.add_item(close_button)
        
        done_button = discord.ui.Button(
            label=done_config.get("label", "Mark as Done"),
            style=button_config_manager.get_discord_color(done_config.get("color", "success")),
            emoji=done_config.get("emoji", "✅"),
            custom_id=f"done_{ticket_data['ticket_id']}"
        )
        done_button.callback = self.mark_done
        self.add_item(done_button)
        
        delete_button = discord.ui.Button(
            label=delete_config.get("label", "Delete Ticket"),
            style=button_config_manager.get_discord_color(delete_config.get("color", "danger")),
            emoji=delete_config.get("emoji", "🗑️"),
            custom_id=f"delete_{ticket_data['ticket_id']}"
        )
        delete_button.callback = self.delete_ticket
        self.add_item(delete_button)
    
    async def claim_ticket(self, interaction):
        from main import bot  # Import here to avoid circular imports
        ticket_manager = TicketManager(bot)
        await ticket_manager.claim_ticket_interaction(interaction, self.ticket_data['ticket_id'])
    
    async def unclaim_ticket(self, interaction):
        from main import bot
        ticket_manager = TicketManager(bot)
        await ticket_manager.unclaim_ticket_interaction(interaction, self.ticket_data['ticket_id'])
    
    async def close_ticket(self, interaction):
        from main import bot
        ticket_manager = TicketManager(bot)
        await ticket_manager.close_ticket_interaction(interaction, self.ticket_data['ticket_id'])
    
    async def mark_done(self, interaction):
        from main import bot
        ticket_manager = TicketManager(bot)
        await ticket_manager.done_ticket_interaction(interaction, self.ticket_data['ticket_id'])
    
    async def delete_ticket(self, interaction):
        from main import bot
        ticket_manager = TicketManager(bot)
        await ticket_manager.delete_ticket_interaction(interaction, self.ticket_data['ticket_id'])

class EditTicketModal(discord.ui.Modal):
    def __init__(self, ticket_data, category):
        super().__init__(title=f"Edit {category} Ticket")
        self.ticket_data = ticket_data
        self.category = category
        
        # Parse existing form data
        existing_data = {}
        if ticket_data.get('form_data'):
            existing_data = json.loads(ticket_data['form_data'])
        
        # Add form fields based on category
        category_info = TICKET_CATEGORIES.get(category, {})
        form_fields = category_info.get('form_fields', [])
        
        if 'inr_amount' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="INR Amount",
                placeholder="Enter the amount in INR",
                required=True,
                max_length=20,
                default=existing_data.get('inr_amount', '')
            ))
        
        
        if 'sending_crypto' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Sending Cryptocurrency",
                placeholder="e.g., Bitcoin, Ethereum, etc.",
                required=True,
                max_length=50,
                default=existing_data.get('sending_crypto', '')
            ))
        
        if 'receiving_crypto' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Receiving Cryptocurrency",
                placeholder="e.g., Bitcoin, Ethereum, etc.",
                required=True,
                max_length=50,
                default=existing_data.get('receiving_crypto', '')
            ))
        
        if 'issue_description' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Issue Description",
                placeholder="Please describe your issue in detail...",
                required=True,
                max_length=500,
                style=discord.TextStyle.paragraph,
                default=existing_data.get('issue_description', '')
            ))
        
        if 'application_details' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Application Details",
                placeholder="Why do you want to join our staff? Include experience...",
                required=True,
                max_length=500,
                style=discord.TextStyle.paragraph,
                default=existing_data.get('application_details', '')
            ))
        
        if 'report_details' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Report Details",
                placeholder="Please provide details about what you want to report...",
                required=True,
                max_length=500,
                style=discord.TextStyle.paragraph,
                default=existing_data.get('report_details', '')
            ))
        
        if 'donation_amount' in form_fields:
            self.add_item(discord.ui.TextInput(
                label="Donation Amount",
                placeholder="Enter donation amount (e.g., $50, ₹500)",
                required=True,
                max_length=20,
                default=existing_data.get('donation_amount', '')
            ))
    
    async def on_submit(self, interaction):
        """Handle form submission for ticket editing"""
        # Collect form data from TextInput components
        form_data = {}
        for item in self.children:
            if isinstance(item, discord.ui.TextInput) and item.label:
                key = item.label.lower().replace(' ', '_')
                form_data[key] = item.value
        
        # Import here to avoid circular imports
        from main import bot
        ticket_manager = TicketManager(bot)
        await ticket_manager.update_ticket_data(interaction, self.ticket_data['ticket_id'], form_data)

class TicketManager:
    def __init__(self, bot):
        self.bot = bot
        self.db = DatabaseManager()
        self.transcript_manager = TranscriptManager(bot)
    
    async def create_ticket_from_panel(self, interaction, category, panel_name):
        """Handle ticket creation from panel button click"""
        category_info = TICKET_CATEGORIES.get(category, {})
        form_fields = category_info.get('form_fields', [])
        
        # Check if this category needs amount input
        has_amount = any('amount' in field for field in form_fields)
        
        if has_amount:
            # Use the new button-based amount selector
            amount_type = "USD" if category == "C2I" else ("INR" if 'inr_amount' in form_fields else "USD")
            
            embed = discord.Embed(
                title=f"💰 Enter {amount_type} Amount - {category_info['name']}",
                description=f"Use the buttons below to enter your {amount_type} amount",
                color=EMBED_COLORS.get(category, EMBED_COLORS['info'])
            )
            
            embed.add_field(
                name=f"Current Amount",
                value=f"**{amount_type} 0**",
                inline=False
            )
            
            embed.set_footer(text="Click numbers to build amount • Click ✅ to confirm - Team Nexus | MM & EXCH")
            
            # Create and send the amount selector view
            view = AmountSelectorView(interaction.user, category, panel_name, self)
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            # Categories without amount fields - show modal directly
            modal = AdditionalFieldsModal(category, panel_name, self, {})
            await interaction.response.send_modal(modal)
    
    async def collect_form_responses(self, user, channel, category, panel_name, form_fields):
        """Collect form responses via messages"""
        def check(message):
            return message.author == user and message.channel == channel
        
        form_data = {}
        field_names = []
        
        # Map form fields to readable names
        field_mapping = {
            'inr_amount': 'INR Amount',
 
            'sending_crypto': 'Sending Cryptocurrency',
            'receiving_crypto': 'Receiving Cryptocurrency'
        }
        
        for field in form_fields:
            field_names.append(field_mapping.get(field, field))
        
        try:
            for i, field in enumerate(form_fields):
                field_name = field_mapping.get(field, field)
                
                # Send prompt for this field
                prompt_embed = discord.Embed(
                    title=f"Step {i+1}/{len(form_fields)}",
                    description=f"Please provide: **{field_name}**",
                    color=EMBED_COLORS['info']
                )
                prompt_embed.set_footer(text="Type 'cancel' to cancel ticket creation")
                
                await channel.send(embed=prompt_embed, delete_after=30)
                
                # Wait for response
                message = await self.bot.wait_for('message', check=check, timeout=300)
                
                if message.content.lower() == 'cancel':
                    cancel_embed = discord.Embed(
                        title="❌ Ticket Creation Cancelled",
                        description="Ticket creation has been cancelled.",
                        color=EMBED_COLORS['error']
                    )
                    await channel.send(embed=cancel_embed, delete_after=10)
                    return
                
                form_data[field] = message.content
                
                # Delete user's response for cleaner channel
                try:
                    await message.delete()
                except:
                    pass
            
            # Create the ticket with collected data
            await self.create_ticket_with_form_data(user, channel.guild, category, panel_name, form_data)
            
        except asyncio.TimeoutError:
            timeout_embed = discord.Embed(
                title="⏱️ Timeout",
                description="Ticket creation timed out. Please try again.",
                color=EMBED_COLORS['error']
            )
            await channel.send(embed=timeout_embed, delete_after=10)
    
    async def create_ticket_with_form_data(self, user, guild, category, panel_name, form_data):
        """Create ticket with collected form data"""
        # Check user limits
        user_limits = self.db.get_user_limits(user.id)
        open_count = self.db.get_open_tickets_count(user.id)
        
        if open_count >= MAX_TICKETS_PER_USER:
            embed = discord.Embed(
                title="❌ Ticket Limit Reached",
                description=f"You can only have {MAX_TICKETS_PER_USER} open tickets at a time.",
                color=EMBED_COLORS['error']
            )
            await guild.get_channel().send(embed=embed)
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
            return
        
        # Save ticket to database and finalize creation
        self.db.create_ticket(ticket_id, user.id, channel.id, category, form_data, panel_name, guild.id)
        self.db.update_user_limits(user.id, 1, 1)
        
        # Calculate amount if possible for display
        calculated_amount = None
        calculation_msg = None
        amount_field = None
        
        for key, value in form_data.items():
            if 'amount' in key.lower() or 'inr' in key.lower():
                amount_field = value
                break
        
        if amount_field:
            from main import calculate_amount
            calculated_amount, calculation_msg = calculate_amount(
                amount_field, category, guild.id
            )
        
        # Create ticket embed with calculations
        category_info = TICKET_CATEGORIES.get(category, {})
        embed = discord.Embed(
            title=f"🎫 Ticket: {ticket_id}",
            description=f"**Category:** {category_info['name']}\\n**Created by:** {user.mention}",
            color=EMBED_COLORS.get(category, EMBED_COLORS['info']),
            timestamp=datetime.now()
        )
        
        # Add form data to embed
        if form_data:
            form_text = []
            for key, value in form_data.items():
                if key != 'calculated_amount':
                    formatted_key = key.replace('_', ' ').title()
                    form_text.append(f"**{formatted_key}:** {value}")
            embed.add_field(name="Ticket Details", value="\\n".join(form_text), inline=False)
        
        # Add calculation result if available
        if calculated_amount and calculation_msg:
            embed.add_field(
                name="💱 Calculated Amount",
                value=f"**${calculated_amount:.2f}**\\n{calculation_msg}",
                inline=False
            )
            form_data['calculated_amount'] = calculated_amount
        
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
        
        # Send success message to user
        success_embed = discord.Embed(
            title="✅ Ticket Created",
            description=f"Your {category} ticket has been created: {channel.mention}",
            color=EMBED_COLORS['success']
        )
        try:
            await user.send(embed=success_embed)
        except:
            pass  # User has DMs disabled
    
    async def create_ticket_with_form(self, interaction, category, panel_name, form_data):
        """Create ticket after form submission"""
        user = interaction.user
        guild = interaction.guild
        
        # Check user limits
        user_limits = self.db.get_user_limits(user.id)
        open_count = self.db.get_open_tickets_count(user.id)
        
        if open_count >= MAX_TICKETS_PER_USER:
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
        self.db.create_ticket(ticket_id, user.id, channel.id, category, form_data, panel_name, guild.id)
        self.db.update_user_limits(user.id, 1, 1)
        
        # Create ticket embed
        embed = discord.Embed(
            title=f"🎫 Ticket: {ticket_id}",
            description=f"**Category:** {category_info['name']}\n**Created by:** {user.mention}",
            color=EMBED_COLORS.get(category, EMBED_COLORS['info']),
            timestamp=datetime.now()
        )
        
        # Calculate amount if possible
        calculated_amount = None
        calculation_msg = None
        amount_field = None
        
        # Look for amount in form data for calculation
        for key, value in form_data.items():
            if 'amount' in key.lower() or 'inr' in key.lower():
                amount_field = value
                break
        
        if amount_field:
            from main import calculate_amount
            calculated_amount, calculation_msg = calculate_amount(
                amount_field, category, guild.id
            )
        
        # Add form data to embed
        if form_data:
            form_text = []
            for key, value in form_data.items():
                if key != 'calculated_amount':  # Skip calculated amount as we'll show it separately
                    formatted_key = key.replace('_', ' ').title()
                    form_text.append(f"**{formatted_key}:** {value}")
            embed.add_field(name="Ticket Details", value="\n".join(form_text), inline=False)
        
        # Add calculation result if available
        if calculated_amount and calculation_msg:
            embed.add_field(
                name="💱 Calculated Amount",
                value=f"**${calculated_amount:.2f}**\n{calculation_msg}",
                inline=False
            )
            # Store calculated amount in form data for limit checking
            form_data['calculated_amount'] = calculated_amount
        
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
        
        # Ping ticket owner + exchanger role + any extra roles
        pinged_role_ids = set()
        ping_message = f"{user.mention}"

        # Always ping exchanger role
        exchanger_role = guild.get_role(EXCHANGER_ROLE_ID)
        if exchanger_role:
            ping_message += f" {exchanger_role.mention}"
            pinged_role_ids.add(exchanger_role.id)

        # Ping PING_ROLE_ID if different
        special_role = guild.get_role(PING_ROLE_ID)
        if special_role and special_role.id not in pinged_role_ids:
            ping_message += f" {special_role.mention}"
            pinged_role_ids.add(special_role.id)

        # Ping category-specific role if any
        role_name = category_info.get('role')
        if role_name:
            support_role = discord.utils.get(guild.roles, name=role_name)
            if support_role and support_role.id not in pinged_role_ids:
                ping_message += f" {support_role.mention}"

        ping_message += " 🎫 New ticket created!"
        await channel.send(ping_message)
        
        # Send welcome message
        welcome_embed = discord.Embed(
            title="🎫 Welcome to your ticket!",
            description="An exchanger will be with you shortly.\nPlease **describe your issue in detail** and wait for a staff member.",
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
        open_count = self.db.get_open_tickets_count(user.id)
        if open_count >= MAX_TICKETS_PER_USER:
            embed = discord.Embed(
                title="❌ Ticket Limit Reached",
                description=f"You can only have {MAX_TICKETS_PER_USER} open tickets at a time.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        user_limits = self.db.get_user_limits(user.id)
        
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
        self.db.create_ticket(ticket_id, user.id, channel.id, category, None, None, guild.id)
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
        
        # Ping ticket owner + exchanger role + any extra roles
        pinged_role_ids = set()
        ping_message = f"{user.mention}"

        # Always ping exchanger role
        exchanger_role = guild.get_role(EXCHANGER_ROLE_ID)
        if exchanger_role:
            ping_message += f" {exchanger_role.mention}"
            pinged_role_ids.add(exchanger_role.id)

        # Ping PING_ROLE_ID if different
        special_role = guild.get_role(PING_ROLE_ID)
        if special_role and special_role.id not in pinged_role_ids:
            ping_message += f" {special_role.mention}"
            pinged_role_ids.add(special_role.id)

        # Ping category-specific role if any
        role_name = category_info.get('role')
        if role_name:
            support_role = discord.utils.get(guild.roles, name=role_name)
            if support_role and support_role.id not in pinged_role_ids:
                ping_message += f" {support_role.mention}"

        ping_message += " 🎫 New ticket created!"
        await channel.send(ping_message)
        
        # Send welcome message
        welcome_embed = discord.Embed(
            title="🎫 Welcome to your ticket!",
            description="An exchanger will be with you shortly.\nPlease **describe your issue in detail** and wait for a staff member.",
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
        
        # Check if user is trying to claim their own ticket
        if ticket_data['user_id'] == interaction.user.id:
            embed = discord.Embed(
                title="❌ Cannot Claim Own Ticket",
                description="You cannot claim your own ticket. Please wait for a support member to claim it.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        if ticket_data['status'] != 'open':
            embed = discord.Embed(
                title="❌ Cannot Claim",
                description="This ticket is not open.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        if ticket_data['claimed_by']:
            claimer = interaction.guild.get_member(ticket_data['claimed_by'])
            claimer_name = claimer.display_name if claimer else "Unknown User"
            embed = discord.Embed(
                title="❌ Already Claimed",
                description=f"This ticket is already claimed by {claimer_name}.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # ── Max 2 active claims check ──────────────────────────────────────
        if not self.db.can_claim_ticket(interaction.guild.id, interaction.user.id):
            current_count = self.db.get_claimed_tickets_count(interaction.guild.id, interaction.user.id)
            embed = discord.Embed(
                title="❌ Cannot Claim — Ticket Limit Reached",
                description=(
                    f"You already have **{current_count}/2** tickets claimed.\n\n"
                    f"Complete or close an existing ticket first."
                ),
                color=EMBED_COLORS['error']
            )
            embed.set_footer(text="Maximum 2 active tickets per staff member")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        # ── Staff limit (security) check ───────────────────────────────────
        from main import get_ticket_usd_amount
        ticket_usd = None
        if ticket_data.get('form_data'):
            try:
                fd = json.loads(ticket_data['form_data'])
                ticket_usd = get_ticket_usd_amount(fd, ticket_data.get('category', ''), interaction.guild.id)
            except Exception:
                pass

        staff_limit = self.db.get_staff_limit(interaction.guild.id, interaction.user.id)

        if staff_limit <= 0:
            embed = discord.Embed(
                title="❌ Cannot Claim — No Limit Set",
                description=(
                    "You don't have a limit assigned yet.\n"
                    "Ask the server owner to set it with `.set limite @you <amount>`."
                ),
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        if ticket_usd is not None and ticket_usd > staff_limit:
            security = staff_limit * 2
            embed = discord.Embed(
                title="❌ Cannot Claim — Ticket Exceeds Your Limit",
                description=(
                    f"**Ticket Amount:** ${ticket_usd:.2f}\n"
                    f"**Your Limit:** ${staff_limit:.2f}\n"
                    f"**Your Security:** ${security:.2f}\n\n"
                    f"You can only claim tickets up to **${staff_limit:.2f}**.\n"
                    f"Ask the server owner to increase your limit."
                ),
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Claim the ticket
        self.db.claim_ticket(ticket_id, interaction.user.id)
        
        # Update channel permissions for claimed ticket - restrict access
        await self.update_claimed_ticket_permissions(interaction.channel, ticket_data['user_id'], interaction.user.id)
        
        # Rename the channel to show it was claimed
        try:
            new_name = f"ticket-claimed-by-{interaction.user.display_name.lower()}"
            await interaction.channel.edit(name=new_name)
        except Exception as e:
            print(f"Error renaming claimed ticket: {e}")
        
        embed = discord.Embed(
            title="✅ Ticket Claimed",
            description=f"Ticket has been claimed by {interaction.user.mention}",
            color=EMBED_COLORS['success']
        )
        
        await interaction.response.send_message(embed=embed)
        
        # Update the original embed if possible
        try:
            # Find the pinned message (ticket embed) and update it
            async for message in interaction.channel.history(limit=50):
                if message.pinned and message.author == self.bot.user and message.embeds:
                    embed = message.embeds[0]
                    # Update the claimed by field
                    for i, field in enumerate(embed.fields):
                        if field.name == "Claimed by":
                            embed.set_field_at(i, name="Claimed by", value=interaction.user.mention, inline=True)
                            break
                    await message.edit(embed=embed)
                    break
        except:
            pass
    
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
        
        if not ticket_data['claimed_by']:
            embed = discord.Embed(
                title="❌ Not Claimed",
                description="This ticket is not claimed by anyone.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        if ticket_data['claimed_by'] != interaction.user.id:
            embed = discord.Embed(
                title="❌ Permission Denied",
                description="You can only unclaim tickets that you have claimed.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Record unsuccessful deal for staff member who unclaimed
        self.db.record_unsuccessful_deal(interaction.guild.id, ticket_data['claimed_by'])
        
        # Unclaim the ticket
        self.db.unclaim_ticket(ticket_id)
        
        # Restore original permissions
        await self.restore_unclaimed_ticket_permissions(interaction.channel, ticket_data, ticket_data.get('panel_name'))
        
        embed = discord.Embed(
            title="✅ Ticket Unclaimed",
            description=f"Ticket has been unclaimed by {interaction.user.mention}\n\n**Unsuccessful deal recorded**",
            color=EMBED_COLORS['warning']
        )
        
        await interaction.response.send_message(embed=embed)
        
        # Ping Team Nexus about the unclaim
        team_focus_role = discord.utils.get(interaction.guild.roles, name="Team Nexus")
        if team_focus_role:
            ping_embed = discord.Embed(
                title="🚨 Ticket Unclaimed Alert",
                description=f"**Ticket:** {ticket_id}\n**Unclaimed by:** {interaction.user.mention}\n**Category:** {ticket_data.get('category', 'Unknown')}\n**Channel:** {interaction.channel.mention}",
                color=EMBED_COLORS['error']
            )
            ping_embed.add_field(name="Action Required", value="Please check if assistance is needed", inline=False)
            ping_embed.set_footer(text="Team Nexus Notification System")
            
            await interaction.followup.send(f"{team_focus_role.mention}", embed=ping_embed)
        
        # Update the original embed if possible
        try:
            async for message in interaction.channel.history(limit=50):
                if message.pinned and message.author == self.bot.user and message.embeds:
                    embed = message.embeds[0]
                    for i, field in enumerate(embed.fields):
                        if field.name == "Claimed by":
                            embed.set_field_at(i, name="Claimed by", value="None", inline=True)
                            break
                    await message.edit(embed=embed)
                    break
        except:
            pass
    
    async def done_ticket_interaction(self, interaction, ticket_id):
        """Handle done ticket button interaction"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if user is the claimer
        if not ticket_data.get('claimed_by') or ticket_data['claimed_by'] != interaction.user.id:
            embed = discord.Embed(
                title="❌ Permission Denied",
                description="Only the person who claimed this ticket can mark it as done.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if ticket is already marked as done
        if ticket_data.get('status') == 'done':
            embed = discord.Embed(
                title="❌ Already Marked Done",
                description="This ticket is already marked as done.",
                color=EMBED_COLORS['warning']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Create approval embed for ticket owner
        approval_embed = discord.Embed(
            title="✅ Ticket Completion Confirmation",
            description=f"<@{ticket_data['claimed_by']}> has marked this ticket as completed.\n\n**Please approve to generate the vouch:**",
            color=EMBED_COLORS['info']
        )
        
        # Import here to avoid circular imports
        from main import TicketDoneApprovalView
        
        # Create approval view
        view = TicketDoneApprovalView(ticket_data, interaction.user.id)
        
        await interaction.response.send_message(f"<@{ticket_data['user_id']}>", embed=approval_embed, view=view)

    async def claim_ticket_command(self, ctx, ticket_id):
        """Handle claim ticket command (from text commands)"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Check if user is trying to claim their own ticket
        if ticket_data['user_id'] == ctx.author.id:
            embed = discord.Embed(
                title="❌ Cannot Claim Own Ticket",
                description="You cannot claim your own ticket. Please wait for a support member to claim it.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if ticket_data['status'] != 'open':
            embed = discord.Embed(
                title="❌ Cannot Claim",
                description="This ticket is not open.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if ticket_data['claimed_by']:
            claimer = ctx.guild.get_member(ticket_data['claimed_by'])
            claimer_name = claimer.display_name if claimer else "Unknown User"
            embed = discord.Embed(
                title="❌ Already Claimed",
                description=f"This ticket is already claimed by {claimer_name}.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # ── Max 2 active claims check ──────────────────────────────────────
        if not self.db.can_claim_ticket(ctx.guild.id, ctx.author.id):
            current_count = self.db.get_claimed_tickets_count(ctx.guild.id, ctx.author.id)
            embed = discord.Embed(
                title="❌ Cannot Claim — Ticket Limit Reached",
                description=(
                    f"You already have **{current_count}/2** tickets claimed.\n\n"
                    f"Complete or close an existing ticket first."
                ),
                color=EMBED_COLORS['error']
            )
            embed.set_footer(text="Maximum 2 active tickets per staff member")
            await ctx.send(embed=embed)
            return

        # ── Staff limit (security) check ───────────────────────────────────
        from main import get_ticket_usd_amount
        ticket_usd = None
        if ticket_data.get('form_data'):
            try:
                fd = json.loads(ticket_data['form_data'])
                ticket_usd = get_ticket_usd_amount(fd, ticket_data.get('category', ''), ctx.guild.id)
            except Exception:
                pass

        staff_limit = self.db.get_staff_limit(ctx.guild.id, ctx.author.id)

        if staff_limit <= 0:
            embed = discord.Embed(
                title="❌ Cannot Claim — No Limit Set",
                description=(
                    "You don't have a limit assigned yet.\n"
                    "Ask the server owner to set it with `.set limite @you <amount>`."
                ),
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return

        if ticket_usd is not None and ticket_usd > staff_limit:
            security = staff_limit * 2
            embed = discord.Embed(
                title="❌ Cannot Claim — Ticket Exceeds Your Limit",
                description=(
                    f"**Ticket Amount:** ${ticket_usd:.2f}\n"
                    f"**Your Limit:** ${staff_limit:.2f}\n"
                    f"**Your Security:** ${security:.2f}\n\n"
                    f"You can only claim tickets up to **${staff_limit:.2f}**.\n"
                    f"Ask the server owner to increase your limit."
                ),
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Claim the ticket
        self.db.claim_ticket(ticket_id, ctx.author.id)
        
        # Update channel permissions for claimed ticket - restrict access
        await self.update_claimed_ticket_permissions(ctx.channel, ticket_data['user_id'], ctx.author.id)
        
        # Rename the channel to show it was claimed
        try:
            new_name = f"ticket-claimed-by-{ctx.author.display_name.lower()}"
            await ctx.channel.edit(name=new_name)
        except Exception as e:
            print(f"Error renaming claimed ticket: {e}")
        
        embed = discord.Embed(
            title="✅ Ticket Claimed",
            description=f"Ticket has been claimed by {ctx.author.mention}",
            color=EMBED_COLORS['success']
        )
        
        await ctx.send(embed=embed)
        
        # Update the original embed if possible
        try:
            # Find the pinned message (ticket embed) and update it
            async for message in ctx.channel.history(limit=50):
                if message.pinned and message.author == self.bot.user and message.embeds:
                    embed = message.embeds[0]
                    # Update the claimed by field
                    for i, field in enumerate(embed.fields):
                        if field.name == "Claimed by":
                            embed.set_field_at(i, name="Claimed by", value=ctx.author.mention, inline=True)
                            break
                    await message.edit(embed=embed)
                    break
        except:
            pass
    
    async def close_ticket_interaction(self, interaction, ticket_id):
        """Handle close ticket button interaction with Exchanger role restriction"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            if hasattr(interaction, 'response'):
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.send(embed=embed)
            return
        
        if ticket_data['status'] == 'closed':
            embed = discord.Embed(
                title="❌ Already Closed",
                description="This ticket is already closed.",
                color=EMBED_COLORS['error']
            )
            if hasattr(interaction, 'response'):
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.send(embed=embed)
            return
        
        # Check if user has permission to close (admin, or has any staff role)
        can_close = interaction.user.guild_permissions.administrator
        if not can_close:
            exchanger_role = interaction.guild.get_role(EXCHANGER_ROLE_ID)
            access_role = interaction.guild.get_role(TICKET_ACCESS_ROLE_ID)
            delete_role = interaction.guild.get_role(DELETE_TICKETS_ROLE_ID)
            for role in [exchanger_role, access_role, delete_role]:
                if role and role in interaction.user.roles:
                    can_close = True
                    break
        if not can_close:
            embed = discord.Embed(
                title="❌ Permission Denied",
                description="Only staff members can close tickets.",
                color=EMBED_COLORS['error']
            )
            if hasattr(interaction, 'response'):
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.send(embed=embed)
            return
        
        # Close the ticket
        self.db.close_ticket(ticket_id)
        self.db.update_user_limits(ticket_data['user_id'], -1, 0)  # Decrease open tickets count
        
        # Generate transcript
        channel = interaction.channel if hasattr(interaction, 'channel') else interaction.channel
        try:
            transcript_path = await self.transcript_manager.generate_transcript(channel, ticket_data)
        except Exception as te:
            print(f"Transcript generation error: {te}")
            transcript_path = None
        
        # Auto-distribute transcript to owner, claimer (if any), and logs
        if transcript_path:
            await self.transcript_manager.distribute_transcript(interaction.guild, ticket_data, transcript_path)
        
        # Move channel to closed tickets category
        try:
            closed_category = interaction.guild.get_channel(CLOSED_TICKETS_CATEGORY_ID)
            if closed_category:
                await channel.edit(category=closed_category)
                
                # Rename channel to indicate closure
                new_name = f"closed-{channel.name}"
                await channel.edit(name=new_name)
        except discord.Forbidden:
            print(f"Missing permissions to move channel to closed category for ticket {ticket_id}")
        except Exception as e:
            print(f"Error moving channel to closed category: {e}")
        
        embed = discord.Embed(
            title="🔒 Ticket Closed",
            description=f"Ticket `{ticket_id}` has been closed and moved to closed tickets category.",
            color=EMBED_COLORS['error'],
            timestamp=datetime.now()
        )
        
        if hasattr(interaction, 'response'):
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.send(embed=embed)
        
        # Master log — ticket closed
        try:
            from main import send_master_log
            user_id = interaction.user.id if hasattr(interaction, 'user') else None
            await send_master_log(interaction.guild, 'TICKET_CLOSED',
                                  user_id=user_id,
                                  channel_id=interaction.channel.id if hasattr(interaction, 'channel') else None,
                                  ticket_id=ticket_id)
        except Exception as _mle:
            print(f"Master log error (close): {_mle}")
    
    async def close_ticket_command(self, ctx, ticket_id):
        """Handle close ticket from command with Exchanger role restriction"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        if ticket_data['status'] == 'closed':
            embed = discord.Embed(
                title="❌ Already Closed",
                description="This ticket is already closed.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Check if user has permission to close (admin or any staff role)
        can_close = ctx.author.guild_permissions.administrator
        if not can_close:
            exchanger_role = ctx.guild.get_role(EXCHANGER_ROLE_ID)
            access_role = ctx.guild.get_role(TICKET_ACCESS_ROLE_ID)
            delete_role = ctx.guild.get_role(DELETE_TICKETS_ROLE_ID)
            for role in [exchanger_role, access_role, delete_role]:
                if role and role in ctx.author.roles:
                    can_close = True
                    break
        if not can_close:
            embed = discord.Embed(
                title="❌ Permission Denied",
                description="Only staff members can close tickets.",
                color=EMBED_COLORS['error']
            )
            await ctx.send(embed=embed)
            return
        
        # Close the ticket
        self.db.close_ticket(ticket_id)
        self.db.update_user_limits(ticket_data['user_id'], -1, 0)  # Decrease open tickets count
        
        # Generate transcript
        try:
            transcript_path = await self.transcript_manager.generate_transcript(ctx.channel, ticket_data)
        except Exception as te:
            print(f"Transcript generation error: {te}")
            transcript_path = None
        
        # Auto-distribute transcript to owner, claimer (if any), and logs
        if transcript_path:
            try:
                await self.transcript_manager.distribute_transcript(ctx.guild, ticket_data, transcript_path)
            except Exception as de:
                print(f"Transcript distribute error: {de}")
        
        # Move channel to closed tickets category
        try:
            closed_category = ctx.guild.get_channel(CLOSED_TICKETS_CATEGORY_ID)
            if closed_category:
                await ctx.channel.edit(category=closed_category)
                
                # Rename channel to indicate closure
                new_name = f"closed-{ctx.channel.name}"
                await ctx.channel.edit(name=new_name)
        except discord.Forbidden:
            print(f"Missing permissions to move channel to closed category for ticket {ticket_id}")
        except Exception as e:
            print(f"Error moving channel to closed category: {e}")
        
        embed = discord.Embed(
            title="🔒 Ticket Closed",
            description=f"Ticket `{ticket_id}` has been closed and moved to closed tickets category.",
            color=EMBED_COLORS['error'],
            timestamp=datetime.now()
        )
        
        await ctx.send(embed=embed)
    
    async def update_claimed_ticket_permissions(self, channel, ticket_owner_id, claimer_id):
        """Update channel permissions after ticket is claimed to restrict access"""
        try:
            # Get guild and members
            guild = channel.guild
            ticket_owner = guild.get_member(ticket_owner_id)
            claimer = guild.get_member(claimer_id)
            special_role = guild.get_role(TICKET_ACCESS_ROLE_ID)
            
            # Create new overwrites - start with denying everyone
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(read_messages=False),
                guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True)
            }
            
            # Allow ticket owner
            if ticket_owner:
                overwrites[ticket_owner] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
            
            # Allow claimer
            if claimer:
                overwrites[claimer] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
            
            # Allow special access role
            if special_role:
                overwrites[special_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
            
            # Update channel permissions
            await channel.edit(overwrites=overwrites)
            
        except discord.Forbidden:
            print(f"Missing permissions to update channel permissions for ticket")
        except Exception as e:
            print(f"Error updating ticket permissions: {e}")
    
    async def restore_unclaimed_ticket_permissions(self, channel, ticket_data, panel_name):
        """Restore original permissions when ticket is unclaimed"""
        try:
            guild = channel.guild
            ticket_owner = guild.get_member(ticket_data['user_id'])
            
            # Restore original permissions (similar to ticket creation)
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(read_messages=False),
                guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True)
            }
            
            if ticket_owner:
                overwrites[ticket_owner] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
            
            # Add support roles back if panel exists
            if panel_name:
                panel_data = self.db.get_panel(panel_name, guild.id)
                if panel_data and panel_data['support_roles']:
                    support_roles = json.loads(panel_data['support_roles'])
                    for role_id in support_roles:
                        role = guild.get_role(role_id)
                        if role:
                            overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
            
            await channel.edit(overwrites=overwrites)
            
        except discord.Forbidden:
            print(f"Missing permissions to restore channel permissions for ticket")
        except Exception as e:
            print(f"Error restoring ticket permissions: {e}")
    
    async def edit_ticket_interaction(self, interaction, ticket_id):
        """Handle edit ticket button interaction"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if user is ticket owner or has permission to edit
        if ticket_data['user_id'] != interaction.user.id and ticket_data.get('claimed_by') != interaction.user.id:
            # Check if user has special access role
            special_role = interaction.guild.get_role(TICKET_ACCESS_ROLE_ID)
            if not special_role or special_role not in interaction.user.roles:
                embed = discord.Embed(
                    title="❌ Permission Denied",
                    description="You can only edit your own tickets or tickets you have claimed.",
                    color=EMBED_COLORS['error']
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
        
        # Show edit modal
        modal = EditTicketModal(ticket_data, ticket_data['category'])
        await interaction.response.send_modal(modal)
    
    async def update_ticket_data(self, interaction, ticket_id, form_data):
        """Update ticket data after editing"""
        # Update form data in database
        self.db.update_ticket_form_data(ticket_id, json.dumps(form_data))
        
        embed = discord.Embed(
            title="✅ Ticket Updated",
            description="Your ticket information has been successfully updated.",
            color=EMBED_COLORS['success']
        )
        
        # Add updated form data to embed
        if form_data:
            form_text = []
            for key, value in form_data.items():
                formatted_key = key.replace('_', ' ').title()
                form_text.append(f"**{formatted_key}:** {value}")
            embed.add_field(name="Updated Details", value="\n".join(form_text), inline=False)
        
        await interaction.response.send_message(embed=embed, ephemeral=True)
        
        # Update the pinned ticket message with new information
        try:
            async for message in interaction.channel.history(limit=50):
                if message.pinned and message.author == self.bot.user and message.embeds:
                    original_embed = message.embeds[0]
                    
                    # Update the ticket details field
                    for i, field in enumerate(original_embed.fields):
                        if field.name == "Ticket Details":
                            form_text = []
                            for key, value in form_data.items():
                                formatted_key = key.replace('_', ' ').title()
                                form_text.append(f"**{formatted_key}:** {value}")
                            original_embed.set_field_at(i, name="Ticket Details", value="\n".join(form_text), inline=False)
                            break
                    
                    await message.edit(embed=original_embed)
                    break
        except Exception as e:
            print(f"Error updating pinned message: {e}")
    
    async def delete_ticket_interaction(self, interaction, ticket_id):
        """Handle delete ticket button interaction with role restriction"""
        ticket_data = self.db.get_ticket(ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if user has delete permission role or above
        delete_role = interaction.guild.get_role(DELETE_TICKETS_ROLE_ID)
        if not delete_role:
            embed = discord.Embed(
                title="❌ Error",
                description="Delete role not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Check if user has the delete role or a higher role
        user_roles = sorted([role.position for role in interaction.user.roles], reverse=True)
        delete_role_position = delete_role.position
        
        if not any(role_position >= delete_role_position for role_position in user_roles):
            embed = discord.Embed(
                title="❌ Permission Denied",
                description="You don't have permission to delete tickets.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        try:
            # Generate transcript before deletion
            transcript_path = await self.transcript_manager.generate_transcript(interaction.channel, ticket_data)
            
            # Send transcript to transcript channel
            from config import TRANSCRIPT_CHANNEL
            transcript_channel = interaction.guild.get_channel(TRANSCRIPT_CHANNEL)
            if transcript_channel and transcript_path:
                transcript_embed = discord.Embed(
                    title="📋 Ticket Deleted - Transcript",
                    description=f"**Ticket ID:** {ticket_data['ticket_id']}\n**Category:** {ticket_data['category'].upper()}\n**Deleted by:** {interaction.user.mention}",
                    color=EMBED_COLORS['warning']
                )
                transcript_embed.set_footer(text="Ticket deletion completed")
                
                with open(transcript_path, 'rb') as f:
                    file = discord.File(f, filename=f"{ticket_data['ticket_id']}_transcript.txt")
                    await transcript_channel.send(embed=transcript_embed, file=file)
                print(f"Transcript sent to transcript channel")
        
            # Delete the ticket from database
            self.db.execute_query("DELETE FROM tickets WHERE ticket_id = ?", (ticket_id,))
            print(f"Deleted ticket {ticket_id} from database")
            
            embed = discord.Embed(
                title="🗑️ Ticket Deleted",
                description=f"Ticket `{ticket_id}` has been permanently deleted.\n\nTranscript saved to transcript channel.",
                color=EMBED_COLORS['success'],
                timestamp=datetime.now()
            )
            
            await interaction.response.send_message(embed=embed)
            
            # Master log — ticket deleted
            try:
                from main import send_master_log
                await send_master_log(interaction.guild, 'TICKET_DELETED',
                                      user_id=interaction.user.id,
                                      channel_id=interaction.channel.id,
                                      ticket_id=ticket_id,
                                      extra=f"Deleted by {interaction.user}")
            except Exception as _mle:
                print(f"Master log error (delete): {_mle}")
            
            # Delete channel after short delay
            await asyncio.sleep(5)
            await interaction.channel.delete(reason=f"Ticket {ticket_id} deleted by {interaction.user}")
            print(f"Channel deleted successfully for ticket {ticket_id}")
            
        except Exception as e:
            embed = discord.Embed(
                title="❌ Error During Deletion",
                description=f"An error occurred while deleting the ticket: {str(e)}",
                color=EMBED_COLORS['error']
            )
            if not interaction.response.is_done():
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.followup.send(embed=embed, ephemeral=True)
            print(f"Ticket deletion error: {e}")


class DoneConfirmationView(discord.ui.View):
    def __init__(self, owner_id, ticket_id):
        super().__init__(timeout=300)  # 5 minute timeout
        self.owner_id = owner_id
        self.ticket_id = ticket_id
    
    @discord.ui.button(label="✅ Confirm Deal Complete", style=discord.ButtonStyle.green, emoji="✅")
    async def confirm_done(self, interaction, button):
        # Check if the user is the ticket owner
        if interaction.user.id != self.owner_id:
            embed = discord.Embed(
                title="❌ Permission Denied",
                description="Only the ticket owner can confirm deal completion.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Get ticket data
        from main import db, ticket_manager
        ticket_data = db.get_ticket(self.ticket_id)
        if not ticket_data:
            embed = discord.Embed(
                title="❌ Error",
                description="Ticket not found.",
                color=EMBED_COLORS['error']
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Close the ticket
        db.close_ticket(self.ticket_id)
        db.update_user_limits(ticket_data['user_id'], -1, 0)  # Decrease open tickets count
        
        # Generate transcript
        transcript_path = await ticket_manager.transcript_manager.generate_transcript(interaction.channel, ticket_data)
        
        # Auto-distribute transcript to owner, claimer (if any), and logs
        if transcript_path:
            await ticket_manager.transcript_manager.distribute_transcript(interaction.guild, ticket_data, transcript_path)
        
        # Rename channel to mark as deal done
        try:
            new_name = f"deal-done-{ticket_data['ticket_id']}"
            await interaction.channel.edit(name=new_name)
        except Exception as e:
            print(f"Error renaming channel: {e}")
        
        embed = discord.Embed(
            title="✅ Deal Completed",
            description=f"The deal has been marked as complete by the ticket owner.\n\n**Ticket:** {self.ticket_id}\n**Owner:** <@{self.owner_id}>",
            color=EMBED_COLORS['success'],
            timestamp=datetime.now()
        )
        
        await interaction.response.send_message(embed=embed)
        
        # Disable the button
        self.clear_items()
        await interaction.edit_original_response(view=self)
    
    async def on_timeout(self):
        # Disable all buttons when timeout occurs
        for item in self.children:
            item.disabled = True
