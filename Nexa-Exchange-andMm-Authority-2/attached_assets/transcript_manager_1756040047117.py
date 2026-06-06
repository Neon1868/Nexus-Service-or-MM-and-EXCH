import discord
from datetime import datetime
import os
import asyncio
from database import DatabaseManager
from config import TICKET_LOGS_CHANNEL

class TranscriptManager:
    def __init__(self, bot):
        self.bot = bot
        self.db = DatabaseManager()
    
    async def generate_transcript(self, channel, ticket_data):
        """Generate a transcript of the ticket channel"""
        try:
            # Create transcripts directory if it doesn't exist
            os.makedirs('transcripts', exist_ok=True)
            
            # Generate filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"transcript_{ticket_data['ticket_id']}_{timestamp}.txt"
            filepath = os.path.join('transcripts', filename)
            
            # Fetch messages from the channel
            messages = []
            async for message in channel.history(limit=None, oldest_first=True):
                timestamp_str = message.created_at.strftime("%Y-%m-%d %H:%M:%S")
                author = f"{message.author.display_name} ({message.author.id})"
                content = message.content if message.content else "[No text content]"
                
                # Handle attachments
                if message.attachments:
                    attachment_info = "\n".join([f"    Attachment: {att.filename} ({att.url})" for att in message.attachments])
                    content += f"\n{attachment_info}"
                
                # Handle embeds
                if message.embeds:
                    embed_info = "\n".join([f"    Embed: {embed.title or 'Untitled'}" for embed in message.embeds])
                    content += f"\n{embed_info}"
                
                messages.append(f"[{timestamp_str}] {author}: {content}")
            
            # Write transcript to file
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(f"Ticket Transcript: {ticket_data['ticket_id']}\n")
                f.write(f"Category: {ticket_data['category']}\n")
                f.write(f"Created by: {ticket_data['user_id']}\n")
                f.write(f"Created at: {ticket_data['created_at']}\n")
                if ticket_data['claimed_by']:
                    f.write(f"Claimed by: {ticket_data['claimed_by']}\n")
                f.write("="*50 + "\n\n")
                
                for message in messages:
                    f.write(message + "\n")
            
            # Save transcript record in database
            self.db.save_transcript(ticket_data['ticket_id'], filepath)
            
            return filepath
            
        except Exception as e:
            print(f"Error generating transcript: {e}")
            return None
    
    async def distribute_transcript(self, guild, ticket_data, transcript_path):
        """Distribute transcript to relevant parties"""
        if not transcript_path or not os.path.exists(transcript_path):
            return
        
        try:
            # Create Discord file object
            transcript_file = discord.File(transcript_path)
            
            # Create embed for transcript
            embed = discord.Embed(
                title="Ticket Transcript",
                description=f"Transcript for ticket `{ticket_data['ticket_id']}`",
                color=0x0099ff,
                timestamp=datetime.now()
            )
            embed.add_field(name="Category", value=ticket_data['category'], inline=True)
            embed.add_field(name="Ticket Owner", value=f"<@{ticket_data['user_id']}>", inline=True)
            if ticket_data['claimed_by']:
                embed.add_field(name="Claimed By", value=f"<@{ticket_data['claimed_by']}>", inline=True)
            
            # Send to ticket owner via DM
            try:
                user = await self.bot.fetch_user(ticket_data['user_id'])
                if user:
                    await user.send(embed=embed, file=discord.File(transcript_path))
            except discord.Forbidden:
                print(f"Could not DM transcript to user {ticket_data['user_id']}")
            except Exception as e:
                print(f"Error sending transcript to user: {e}")
            
            # Send to claimer via DM (if different from owner)
            if ticket_data['claimed_by'] and ticket_data['claimed_by'] != ticket_data['user_id']:
                try:
                    claimer = await self.bot.fetch_user(ticket_data['claimed_by'])
                    if claimer:
                        await claimer.send(embed=embed, file=discord.File(transcript_path))
                except discord.Forbidden:
                    print(f"Could not DM transcript to claimer {ticket_data['claimed_by']}")
                except Exception as e:
                    print(f"Error sending transcript to claimer: {e}")
            
            # Send to ticket-logs channel
            logs_channel = discord.utils.get(guild.channels, name=TICKET_LOGS_CHANNEL)
            if logs_channel:
                try:
                    await logs_channel.send(embed=embed, file=discord.File(transcript_path))
                except Exception as e:
                    print(f"Error sending transcript to logs channel: {e}")
            
        except Exception as e:
            print(f"Error distributing transcript: {e}")
    
    async def cleanup_transcript_file(self, filepath, delay=300):
        """Clean up transcript file after delay (default 5 minutes)"""
        await asyncio.sleep(delay)
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
        except Exception as e:
            print(f"Error cleaning up transcript file: {e}")
