import discord
from datetime import datetime
import os
import asyncio
import json
import io
import base64
from database import DatabaseManager
from config import TICKET_LOGS_CHANNEL, TRANSCRIPT_CHANNEL

class TranscriptManager:
    def __init__(self, bot):
        self.bot = bot
        self.db = DatabaseManager()
    
    async def generate_transcript(self, channel, ticket_data):
        """Generate a transcript of the ticket channel - BULLETPROOF VERSION"""
        try:
            # GUARANTEED transcript generation with multiple fallbacks
            print(f"🔄 Starting transcript generation for {channel.name}")
            
            # Handle None ticket_data gracefully
            if ticket_data is None:
                ticket_data = {
                    'ticket_id': f'manual_{datetime.now().strftime("%Y%m%d_%H%M%S")}',
                    'user_id': None,
                    'category': 'MANUAL',
                    'channel_id': channel.id,
                    'claimed_by': None
                }
            
            # Create transcripts directory with full permissions
            transcript_dir = os.path.join(os.getcwd(), 'transcripts')
            os.makedirs(transcript_dir, exist_ok=True)
            
            # Generate ultra-safe filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            ticket_id = str(ticket_data.get('ticket_id', f'unknown_{timestamp}'))
            safe_ticket_id = ''.join(c for c in ticket_id if c.isalnum() or c in '-_')[:15]
            filename = f"transcript_{safe_ticket_id}_{timestamp}.html"
            filepath = os.path.join(transcript_dir, filename)
            
            # Fetch ALL messages with comprehensive error handling
            messages = []
            message_count = 0
            try:
                async for message in channel.history(limit=None, oldest_first=True):
                    try:
                        timestamp_str = message.created_at.strftime("%Y-%m-%d %H:%M:%S")
                        author = f"{message.author.display_name} ({message.author.id})"
                        content = message.content if message.content else "[No text content]"
                        
                        # Handle attachments safely
                        if message.attachments:
                            attachment_info = []
                            for att in message.attachments:
                                try:
                                    attachment_info.append(f"    📎 Attachment: {att.filename} ({att.url})")
                                except:
                                    attachment_info.append(f"    📎 Attachment: [Error reading attachment]")
                            content += "\n" + "\n".join(attachment_info)
                        
                        # Handle embeds safely  
                        if message.embeds:
                            embed_info = []
                            for embed in message.embeds:
                                try:
                                    title = embed.title or embed.description[:50] or 'Untitled Embed'
                                    embed_info.append(f"    📋 Embed: {title}")
                                except:
                                    embed_info.append(f"    📋 Embed: [Error reading embed]")
                            content += "\n" + "\n".join(embed_info)
                        
                        # Clean and encode safely
                        safe_content = content.encode('utf-8', errors='replace').decode('utf-8')
                        messages.append(f"[{timestamp_str}] {author}: {safe_content}")
                        message_count += 1
                        
                    except Exception as msg_error:
                        # Don't let one bad message break everything
                        messages.append(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [ERROR]: Failed to process message - {str(msg_error)}")
                        
            except Exception as history_error:
                messages.append(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [CRITICAL ERROR]: Failed to fetch message history - {str(history_error)}")
            
            print(f"📥 Fetched {message_count} messages for transcript")
            
            # Write transcript with multiple encoding fallbacks - USE HTML FORMAT
            transcript_content = self._build_html_transcript_content(ticket_data, messages, channel.name)
            
            # Try multiple encoding methods
            write_success = False
            for encoding_method in ['utf-8', 'utf-8-sig', 'latin-1', 'ascii']:
                try:
                    with open(filepath, 'w', encoding=encoding_method, errors='replace') as f:
                        f.write(transcript_content)
                    write_success = True
                    print(f"✅ Transcript written successfully with {encoding_method} encoding")
                    break
                except Exception as encoding_error:
                    print(f"⚠️ Failed with {encoding_method} encoding: {encoding_error}")
                    continue
            
            if not write_success:
                # Emergency binary write
                with open(filepath, 'wb') as f:
                    f.write(transcript_content.encode('utf-8', errors='replace'))
                print(f"🆘 Used emergency binary write for transcript")
            
            # Verify file exists and has content
            if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
                # Save transcript record in database (optional - don't fail if this fails)
                try:
                    self.db.save_transcript(ticket_data['ticket_id'], filepath)
                except:
                    pass  # Database save is optional
                
                print(f"✅ Transcript generated successfully: {filepath} ({os.path.getsize(filepath)} bytes)")
                return filepath
            else:
                raise Exception("Transcript file was not created or is empty")
            
        except Exception as e:
            # EMERGENCY FALLBACK - always create some transcript
            print(f"🚨 Primary transcript generation failed: {e}")
            try:
                emergency_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                emergency_filename = f"emergency_transcript_{emergency_timestamp}.txt"
                transcript_dir = os.path.join(os.getcwd(), 'transcripts')
                os.makedirs(transcript_dir, exist_ok=True)
                emergency_filepath = os.path.join(transcript_dir, emergency_filename)
                
                emergency_content = f"""
EMERGENCY TRANSCRIPT GENERATED
Generated: {datetime.now()}
Channel: {channel.name} (ID: {channel.id})
Reason: Primary transcript generation failed

Ticket Information:
{ticket_data if ticket_data else 'No ticket data available'}

Error: {str(e)}

Note: This is an emergency backup transcript. 
The original transcript generation failed, but this ensures 
you have some record of the ticket.
                """
                
                with open(emergency_filepath, 'w', encoding='utf-8', errors='replace') as f:
                    f.write(emergency_content)
                
                print(f"🆘 Emergency transcript created: {emergency_filepath}")
                return emergency_filepath
                
            except Exception as emergency_error:
                print(f"💀 Complete transcript failure: {emergency_error}")
                return None
    
    async def generate_transcript_file(self, channel, ticket_id, user_id):
        """Generate transcript file and return path for distribution"""
        ticket_data = {
            'ticket_id': ticket_id,
            'user_id': user_id,
            'channel_id': channel.id
        }
        return await self.generate_transcript(channel, ticket_data)
    
    def _build_transcript_content(self, ticket_data, messages):
        """Build Discord-style transcript content - Clean and Beautiful"""
        try:
            ticket_id = ticket_data.get('ticket_id', 'Unknown')
            category = ticket_data.get('category', 'Unknown').upper()
            
            # Build Discord-style transcript
            discord_messages = ""
            
            # Extract form data for ticket info
            form_data = {}
            if ticket_data.get('form_data'):
                try:
                    form_data = json.loads(ticket_data['form_data'])
                except:
                    form_data = {}
            
            # Process each message for Discord-style format
            for message_line in messages:
                try:
                    # Parse message format: [timestamp] author: content
                    if '] ' in message_line and ': ' in message_line:
                        timestamp_end = message_line.find('] ')
                        timestamp = message_line[1:timestamp_end]  # Remove brackets
                        
                        author_start = timestamp_end + 2
                        author_end = message_line.find(': ', author_start)
                        author = message_line[author_start:author_end]
                        
                        content = message_line[author_end + 2:]
                        
                        # Determine if it's a bot message
                        is_bot = 'Team Nexus' in author or '1411754091071279124' in author
                        
                        # Clean author name
                        clean_author = author.split(' (')[0] if ' (' in author else author
                        
                        # Format timestamp nicely
                        try:
                            from datetime import datetime
                            dt = datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S")
                            nice_timestamp = dt.strftime("Today at %I:%M %p")
                        except:
                            nice_timestamp = timestamp
                        
                        # Handle different message types
                        if '[No text content]' in content:
                            # Skip empty messages or handle embeds specially
                            if '📋 Embed:' in content:
                                embed_title = content.split('📋 Embed: ')[1] if '📋 Embed: ' in content else 'Embed'
                                discord_messages += f'''
                    <div class="message {'bot-message' if is_bot else 'user-message'}">
                        <div class="message-info">
                            <span class="author-name {'bot-tag' if is_bot else ''}">{clean_author}</span>
                            {'<span class="bot-label">BOT</span>' if is_bot else ''}
                            <span class="timestamp">{nice_timestamp}</span>
                        </div>
                        <div class="embed-message">
                            <div class="embed-content">{embed_title}</div>
                        </div>
                    </div>'''
                        else:
                            # Regular message
                            clean_content = content.replace('<', '&lt;').replace('>', '&gt;').replace('&', '&amp;')
                            discord_messages += f'''
                    <div class="message {'bot-message' if is_bot else 'user-message'}">
                        <div class="message-info">
                            <span class="author-name {'bot-tag' if is_bot else ''}">{clean_author}</span>
                            {'<span class="bot-label">BOT</span>' if is_bot else ''}
                            <span class="timestamp">{nice_timestamp}</span>
                        </div>
                        <div class="message-text">{clean_content}</div>
                    </div>'''
                except:
                    # Skip malformed messages
                    continue
            
            # Build ticket info section
            ticket_info = ""
            if form_data:
                if form_data.get('inr_amount'):
                    ticket_info += f"<div class='info-item'><span class='label'>AMOUNT:</span> ₹{form_data['inr_amount']}</div>"
                if form_data.get('payment_method'):
                    ticket_info += f"<div class='info-item'><span class='label'>PAYMENT METHOD:</span> {form_data['payment_method']}</div>"
                if form_data.get('receiving_crypto'):
                    ticket_info += f"<div class='info-item'><span class='label'>RECEIVING CRYPTO:</span> {form_data['receiving_crypto']}</div>"
            
            # Complete Discord-style HTML structure
            html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>#{ticket_id}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
            background: #36393f;
            color: #dcddde;
            line-height: 1.6;
        }}
        .transcript-container {{
            max-width: 800px;
            margin: 0 auto;
            background: #36393f;
            min-height: 100vh;
        }}
        .header {{
            background: #2f3136;
            padding: 20px;
            border-bottom: 1px solid #40444b;
        }}
        .channel-info {{
            display: flex;
            align-items: center;
            gap: 10px;
        }}
        .channel-name {{
            font-size: 24px;
            font-weight: 600;
            color: #ffffff;
        }}
        .channel-topic {{
            color: #b9bbbe;
            font-size: 14px;
            margin-top: 5px;
        }}
        .ticket-details {{
            background: #2f3136;
            padding: 20px;
            border-bottom: 1px solid #40444b;
        }}
        .deal-info {{
            background: #5865f2;
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 15px;
        }}
        .deal-title {{
            color: #ffffff;
            font-weight: 600;
            font-size: 16px;
            margin-bottom: 10px;
        }}
        .info-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 10px;
        }}
        .info-item {{
            display: flex;
            flex-direction: column;
        }}
        .label {{
            color: #b9bbbe;
            font-size: 12px;
            font-weight: 600;
            margin-bottom: 4px;
        }}
        .value {{
            color: #ffffff;
            font-size: 14px;
            background: #40444b;
            padding: 8px;
            border-radius: 4px;
        }}
        .messages-container {{
            padding: 20px;
        }}
        .message {{
            margin-bottom: 20px;
            display: flex;
            flex-direction: column;
        }}
        .message-info {{
            display: flex;
            align-items: center;
            gap: 8px;
            margin-bottom: 5px;
        }}
        .author-name {{
            font-weight: 500;
            font-size: 16px;
        }}
        .bot-tag {{
            color: #5865f2;
        }}
        .bot-label {{
            background: #5865f2;
            color: #ffffff;
            font-size: 10px;
            padding: 2px 4px;
            border-radius: 3px;
            font-weight: 600;
        }}
        .timestamp {{
            color: #72767d;
            font-size: 12px;
        }}
        .message-text {{
            color: #dcddde;
            font-size: 16px;
            line-height: 1.375;
        }}
        .embed-message {{
            background: #2f3136;
            border-left: 4px solid #5865f2;
            padding: 16px;
            border-radius: 4px;
            margin-top: 8px;
        }}
        .embed-content {{
            color: #ffffff;
            font-size: 14px;
        }}
        .user-message .author-name {{ color: #ffffff; }}
        .bot-message .author-name {{ color: #5865f2; }}
        .footer {{
            background: #2f3136;
            padding: 20px;
            text-align: center;
            border-top: 1px solid #40444b;
            color: #72767d;
            font-size: 12px;
        }}
    </style>
</head>
<body>
    <div class="transcript-container">
        <div class="header">
            <div class="channel-info">
                <span class="channel-name"># {ticket_id.replace('_', '_')}</span>
            </div>
            <div class="channel-topic">This is the latest messages of the #{ticket_id.replace('_', '_')} channel.</div>
        </div>
        
        <div class="ticket-details">
            <div class="deal-info">
                <div class="deal-title">🎫 {category} EXCHANGE</div>
                <div class="info-grid">
                    {ticket_info}
                </div>
            </div>
        </div>
        
        <div class="messages-container">
            {discord_messages}
        </div>
        
        <div class="footer">
            This transcript was generated on {datetime.now().strftime('%d %B %Y at %H:%M')} • Team Nexus | MM & EXCH
        </div>
    </div>
</body>
</html>"""
            
            return html_content
            
        except Exception as e:
            return f"""<!DOCTYPE html>
<html>
<head><title>Transcript Error</title></head>
<body>
<h1>Error generating transcript</h1>
<p>Error: {str(e)}</p>
</body>
</html>"""
    
    def _build_transcript_txt_content(self, ticket_data, messages):
        """Build the TXT transcript content"""
        try:
            ticket_id = ticket_data.get('ticket_id', 'Unknown')
            category = ticket_data.get('category', 'Unknown').upper()
            
            # Start of TXT content
            txt_content = f"""==========================================
Ticket Transcript - {category} #{ticket_id}
==========================================
Generated on: {datetime.now().strftime("%B %d, %Y at %I:%M %p")}
Regards Team Nexus | MM & EXCH
==========================================

"""
            
            # Process each message for TXT format
            for message_line in messages:
                try:
                    # Parse message format: [timestamp] author: content
                    if '] ' in message_line and ': ' in message_line:
                        timestamp_end = message_line.find('] ')
                        timestamp = message_line[1:timestamp_end]  # Remove brackets
                        
                        author_start = timestamp_end + 2
                        author_end = message_line.find(': ', author_start)
                        author = message_line[author_start:author_end]
                        
                        content = message_line[author_end + 2:]
                        
                        # Clean author name
                        clean_author = author.split(' (')[0] if ' (' in author else author
                        
                        # Format for TXT
                        txt_content += f"[{timestamp}] {clean_author}: {content}\n"
                        
                    else:
                        # Fallback for malformed messages
                        txt_content += f"{message_line}\n"
                        
                except Exception as msg_error:
                    # Fallback for any message processing errors
                    txt_content += f"[Error processing message]: {message_line}\n"
            
            txt_content += f"\n==========================================\nEnd of Transcript\nGenerated by Team Nexus Bot\n=========================================="
            
            return txt_content
            
        except Exception as e:
            return f"""==========================================
Transcript Generation Error
==========================================
Error: {str(e)}
=========================================="""
    
    def _build_html_transcript_content(self, ticket_data, messages, channel_name):
        """Build HTML transcript content for modern viewing"""
        try:
            # Extract form data if available
            form_data = {}
            if ticket_data.get('form_data'):
                try:
                    form_data = json.loads(ticket_data['form_data'])
                except:
                    form_data = {}
            
            html_content = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Ticket Transcript - {ticket_data.get('ticket_id', 'Unknown')}</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            margin: 0;
            padding: 20px;
            min-height: 100vh;
        }}
        .container {{
            max-width: 800px;
            margin: 0 auto;
            background: rgba(255, 255, 255, 0.95);
            backdrop-filter: blur(10px);
            border-radius: 20px;
            box-shadow: 0 15px 35px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        .header {{
            background: linear-gradient(135deg, #9b59b6, #8e44ad);
            color: white;
            padding: 30px;
            text-align: center;
        }}
        .ticket-info {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            padding: 20px;
            background: rgba(155, 89, 182, 0.1);
        }}
        .info-card {{
            background: white;
            padding: 15px;
            border-radius: 10px;
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
        }}
        .info-label {{
            font-weight: bold;
            color: #8e44ad;
            font-size: 0.9em;
            margin-bottom: 5px;
        }}
        .info-value {{
            color: #333;
            font-size: 1.1em;
        }}
        .messages {{
            padding: 20px;
        }}
        .message {{
            margin-bottom: 20px;
            padding: 15px;
            border-radius: 15px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            animation: fadeIn 0.3s ease-in;
        }}
        .message.bot {{
            background: linear-gradient(135deg, #e8f4f8, #d4e6f1);
            border-left: 4px solid #3498db;
        }}
        .message.user {{
            background: linear-gradient(135deg, #f8f9fa, #e9ecef);
            border-left: 4px solid #9b59b6;
        }}
        .message.system {{
            background: linear-gradient(135deg, #fff3cd, #ffeaa7);
            border-left: 4px solid #f39c12;
        }}
        .message-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
            padding-bottom: 8px;
            border-bottom: 1px solid rgba(0,0,0,0.1);
        }}
        .author {{
            font-weight: bold;
            color: #8e44ad;
        }}
        .timestamp {{
            color: #666;
            font-size: 0.85em;
        }}
        .message-content {{
            line-height: 1.6;
            color: #333;
        }}
        .attachment {{
            background: rgba(52, 152, 219, 0.1);
            padding: 10px;
            border-radius: 8px;
            margin-top: 10px;
            border-left: 3px solid #3498db;
        }}
        .embed {{
            background: rgba(155, 89, 182, 0.1);
            padding: 10px;
            border-radius: 8px;
            margin-top: 10px;
            border-left: 3px solid #9b59b6;
        }}
        .footer {{
            text-align: center;
            padding: 20px;
            background: #8e44ad;
            color: white;
            font-size: 0.9em;
        }}
        @keyframes fadeIn {{
            from {{ opacity: 0; transform: translateY(20px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}
        @media (max-width: 768px) {{
            .container {{ margin: 10px; }}
            .header {{ padding: 20px; }}
            .ticket-info {{ grid-template-columns: 1fr; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🎫 Ticket Transcript</h1>
            <h2>{channel_name}</h2>
        </div>
        
        <div class="ticket-info">
            <div class="info-card">
                <div class="info-label">Ticket ID</div>
                <div class="info-value">{ticket_data.get('ticket_id', 'Unknown')}</div>
            </div>
            <div class="info-card">
                <div class="info-label">Category</div>
                <div class="info-value">{ticket_data.get('category', 'Unknown').upper()}</div>
            </div>
            <div class="info-card">
                <div class="info-label">Status</div>
                <div class="info-value">{ticket_data.get('status', 'Unknown').upper()}</div>
            </div>
            <div class="info-card">
                <div class="info-label">Created</div>
                <div class="info-value">{ticket_data.get('created_at', 'Unknown')}</div>
            </div>"""
            
            # Add form data if available
            if form_data:
                for key, value in form_data.items():
                    if value:
                        display_key = key.replace('_', ' ').title()
                        html_content += f"""
            <div class="info-card">
                <div class="info-label">{display_key}</div>
                <div class="info-value">{value}</div>
            </div>"""
            
            html_content += """
        </div>
        
        <div class="messages">"""
            
            # Add messages
            for message_text in messages:
                try:
                    # Parse message format: [timestamp] Author (ID): content
                    if '] ' in message_text and ': ' in message_text:
                        timestamp_end = message_text.find('] ') + 2
                        timestamp = message_text[1:timestamp_end-2]
                        
                        author_end = message_text.find(': ', timestamp_end)
                        author_full = message_text[timestamp_end:author_end]
                        
                        content = message_text[author_end + 2:]
                        
                        # Extract author name (before the ID in parentheses)
                        if '(' in author_full:
                            author = author_full[:author_full.find('(')].strip()
                        else:
                            author = author_full
                        
                        # Determine message type
                        message_class = "user"
                        if "Team Nexus" in author or "APP" in author or "Focus" in author:
                            message_class = "bot"
                        elif "[No text content]" in content or "Embed:" in content or "Attachment:" in content:
                            message_class = "system"
                        
                        # Process content for attachments and embeds
                        content_html = content.replace('\\n', '<br>')
                        if '📎 Attachment:' in content:
                            content_html = content_html.replace('📎 Attachment:', '<div class="attachment">📎 Attachment:') + '</div>'
                        if '📋 Embed:' in content:
                            content_html = content_html.replace('📋 Embed:', '<div class="embed">📋 Embed:') + '</div>'
                        
                        html_content += f"""
            <div class="message {message_class}">
                <div class="message-header">
                    <span class="author">{author}</span>
                    <span class="timestamp">{timestamp}</span>
                </div>
                <div class="message-content">{content_html}</div>
            </div>"""
                    else:
                        # Fallback for messages that don't match expected format
                        html_content += f"""
            <div class="message user">
                <div class="message-content">{message_text}</div>
            </div>"""
                except Exception as e:
                    # Skip malformed messages
                    continue
            
            html_content += f"""
        </div>
        
        <div class="footer">
            <p>This transcript was generated on {datetime.now().strftime('%B %d, %Y at %I:%M %p')}</p>
            <p>Regards Team Nexus | MM & EXCH</p>
        </div>
    </div>
</body>
</html>"""
            
            return html_content
            
        except Exception as e:
            return f"Error building HTML transcript content: {str(e)}"
    
    def _escape_html(self, text):
        """Escape HTML special characters"""
        return str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#39;')

    def _avatar_url(self, user):
        """Get avatar URL for a Discord user"""
        try:
            if user.avatar:
                return f"https://cdn.discordapp.com/avatars/{user.id}/{user.avatar.key}.png?size=64"
        except:
            pass
        return f"https://cdn.discordapp.com/embed/avatars/{int(user.id) % 5}.png"

    def _user_color(self, member):
        """Get display color for a member"""
        try:
            if hasattr(member, 'color') and member.color.value != 0:
                return f"#{member.color.value:06x}"
        except:
            pass
        return "#dcddde"

    def _format_timestamp(self, dt):
        """Format timestamp like Discord"""
        try:
            return dt.strftime("%b %d, %Y %I:%M %p")
        except:
            return str(dt)

    def _build_embed_html(self, emb):
        """Render a Discord embed as HTML"""
        try:
            color = f"#{emb.color.value:06x}" if emb.color and emb.color.value else "#4f545c"
            parts = [f'<div class="embed" style="border-left:4px solid {color}">']
            if emb.author and emb.author.name:
                icon = f'<img src="{self._escape_html(emb.author.icon_url)}" class="embed-author-icon">' if emb.author.icon_url else ''
                parts.append(f'<div class="embed-author">{icon}<span>{self._escape_html(emb.author.name)}</span></div>')
            if emb.title:
                url_open = f'<a href="{self._escape_html(emb.url)}" target="_blank">' if emb.url else '<span>'
                url_close = '</a>' if emb.url else '</span>'
                parts.append(f'<div class="embed-title">{url_open}{self._escape_html(emb.title)}{url_close}</div>')
            if emb.description:
                parts.append(f'<div class="embed-desc">{self._escape_html(emb.description).replace(chr(10), "<br>")}</div>')
            if emb.fields:
                parts.append('<div class="embed-fields">')
                for f in emb.fields:
                    inline_cls = "embed-field inline" if f.inline else "embed-field"
                    parts.append(f'<div class="{inline_cls}"><div class="field-name">{self._escape_html(f.name)}</div><div class="field-value">{self._escape_html(f.value).replace(chr(10), "<br>")}</div></div>')
                parts.append('</div>')
            if emb.image and emb.image.url:
                parts.append(f'<img src="{self._escape_html(emb.image.url)}" class="embed-image">')
            if emb.thumbnail and emb.thumbnail.url:
                parts.append(f'<img src="{self._escape_html(emb.thumbnail.url)}" class="embed-thumbnail">')
            if emb.footer and emb.footer.text:
                icon = f'<img src="{self._escape_html(emb.footer.icon_url)}" class="footer-icon">' if emb.footer.icon_url else ''
                parts.append(f'<div class="embed-footer">{icon}<span>{self._escape_html(emb.footer.text)}</span></div>')
            parts.append('</div>')
            return ''.join(parts)
        except Exception as e:
            return f'<div class="embed" style="border-left:4px solid #4f545c"><div class="embed-desc">[Embed render error: {self._escape_html(str(e))}]</div></div>'

    async def generate_html_transcript(self, channel, ticket_data):
        """Generate self-contained Discord dark-theme HTML transcript"""
        try:
            if channel is None:
                print("🚨 generate_html_transcript called with None channel")
                return None

            print(f"🔄 Starting HTML transcript generation for {channel.name}")

            if ticket_data is None:
                ticket_data = {
                    'ticket_id': f'manual_{datetime.now().strftime("%Y%m%d_%H%M%S")}',
                    'user_id': None,
                    'category': 'MANUAL',
                    'channel_id': channel.id,
                    'claimed_by': None
                }

            transcript_dir = os.path.join(os.getcwd(), 'transcripts')
            os.makedirs(transcript_dir, exist_ok=True)

            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            ticket_id = str(ticket_data.get('ticket_id', f'unknown_{ts}'))
            safe_id = ''.join(c for c in ticket_id if c.isalnum() or c in '-_')[:15]
            filename = f"transcript_{safe_id}_{ts}.html"
            filepath = os.path.join(transcript_dir, filename)

            guild = channel.guild

            # Fetch all messages
            raw_messages = []
            try:
                async for msg in channel.history(limit=None, oldest_first=True):
                    raw_messages.append(msg)
            except Exception as e:
                print(f"⚠️ Error fetching messages: {e}")

            print(f"📥 Fetched {len(raw_messages)} messages for HTML transcript")

            # Server icon
            server_icon = ""
            try:
                if guild.icon:
                    server_icon = f"https://cdn.discordapp.com/icons/{guild.id}/{guild.icon.key}.png?size=64"
            except:
                pass

            # Build user stats
            user_counts = {}
            for msg in raw_messages:
                uid = str(msg.author.id)
                user_counts[uid] = user_counts.get(uid, 0) + 1

            user_rows = ""
            seen_users = {}
            for msg in raw_messages:
                uid = str(msg.author.id)
                if uid not in seen_users:
                    seen_users[uid] = msg.author
            for uid, author in seen_users.items():
                avatar = self._avatar_url(author)
                color = self._user_color(author)
                tag = getattr(author, 'discriminator', '0')
                tag_str = f"#{tag}" if tag and tag != '0' else ""
                user_rows += f'<div class="participant"><img src="{avatar}" class="participant-avatar"><div><span style="color:{color}">{self._escape_html(author.display_name)}</span><span class="participant-tag">{self._escape_html(author.name)}{tag_str}</span></div><span class="msg-count-badge">{user_counts.get(uid,0)} msgs</span></div>'

            # Build messages HTML
            messages_html = ""
            prev_author_id = None
            prev_msg_ts = None
            for msg in raw_messages:
                try:
                    uid = str(msg.author.id)
                    color = self._user_color(msg.author)
                    avatar_url = self._avatar_url(msg.author)
                    tag = getattr(msg.author, 'discriminator', '0')
                    tag_str = f"#{tag}" if tag and tag != '0' else ""
                    ts_str = self._format_timestamp(msg.created_at)
                    is_bot = msg.author.bot

                    # Group consecutive messages from same author (within 7 min)
                    same_author = (uid == prev_author_id)
                    close_time = False
                    if prev_msg_ts and msg.created_at:
                        diff = (msg.created_at - prev_msg_ts).total_seconds()
                        close_time = diff < 420
                    grouped = same_author and close_time

                    # Content
                    content_html = ""
                    if msg.content:
                        text = self._escape_html(msg.content).replace('\n', '<br>')
                        content_html += f'<div class="msg-text">{text}</div>'

                    # Attachments
                    for att in msg.attachments:
                        ct = att.content_type or ''
                        if ct.startswith('image/'):
                            content_html += f'<div class="attachment"><img src="{self._escape_html(att.url)}" class="att-image" loading="lazy"></div>'
                        else:
                            size_kb = round(att.size / 1024, 1)
                            content_html += f'<div class="attachment file-att">📎 <a href="{self._escape_html(att.url)}" target="_blank">{self._escape_html(att.filename)}</a> ({size_kb} KB)</div>'

                    # Embeds
                    for emb in msg.embeds:
                        content_html += self._build_embed_html(emb)

                    # Reactions
                    if msg.reactions:
                        rxn_html = '<div class="reactions">'
                        for rxn in msg.reactions:
                            rxn_html += f'<span class="reaction">{self._escape_html(str(rxn.emoji))} {rxn.count}</span>'
                        rxn_html += '</div>'
                        content_html += rxn_html

                    if not content_html:
                        content_html = '<div class="msg-text msg-empty">[No content]</div>'

                    bot_badge = '<span class="bot-badge">BOT</span>' if is_bot else ''

                    if grouped:
                        messages_html += f'''<div class="msg-group-extra">
<span class="hover-ts">{ts_str}</span>
<div class="msg-body">{content_html}</div>
</div>'''
                    else:
                        messages_html += f'''<div class="msg-group">
<img src="{avatar_url}" class="msg-avatar" loading="lazy">
<div class="msg-body">
<div class="msg-header">
<span class="msg-author" style="color:{color}">{self._escape_html(msg.author.display_name)}</span>{bot_badge}
<span class="msg-ts">{ts_str}</span>
</div>
{content_html}
</div>
</div>'''

                    prev_author_id = uid
                    prev_msg_ts = msg.created_at

                except Exception as me:
                    messages_html += f'<div class="msg-group"><div class="msg-body"><div class="msg-text msg-error">[Error rendering message: {self._escape_html(str(me))}]</div></div></div>'

            server_icon_html = f'<img src="{server_icon}" class="server-icon">' if server_icon else '<div class="server-icon-placeholder"></div>'

            html_content = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Transcript - {self._escape_html(channel.name)}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#36393f;color:#dcddde;font-family:"Helvetica Neue",Helvetica,Arial,sans-serif;font-size:15px;line-height:1.4}}
a{{color:#00aff4;text-decoration:none}}
a:hover{{text-decoration:underline}}
.header{{background:#2f3136;padding:16px 20px;display:flex;align-items:center;gap:14px;border-bottom:2px solid #202225;position:sticky;top:0;z-index:10}}
.server-icon{{width:52px;height:52px;border-radius:50%;object-fit:cover}}
.server-icon-placeholder{{width:52px;height:52px;border-radius:50%;background:#5865f2;display:flex;align-items:center;justify-content:center;font-size:20px;color:#fff}}
.header-info .server-name{{font-size:17px;font-weight:700;color:#fff}}
.header-info .channel-name{{font-size:13px;color:#8e9297;margin-top:2px}}
.header-info .msg-total{{font-size:12px;color:#72767d;margin-top:2px}}
.participants{{background:#2f3136;padding:12px 20px;border-bottom:1px solid #202225;display:flex;flex-wrap:wrap;gap:8px}}
.participant{{display:flex;align-items:center;gap:8px;background:#36393f;border-radius:8px;padding:6px 10px}}
.participant-avatar{{width:28px;height:28px;border-radius:50%}}
.participant-tag{{color:#72767d;font-size:12px;margin-left:4px}}
.msg-count-badge{{background:#5865f2;color:#fff;font-size:11px;padding:2px 6px;border-radius:10px;margin-left:6px}}
.messages{{padding:16px 20px;max-width:900px;margin:0 auto}}
.msg-group{{display:flex;gap:14px;padding:4px 0 4px 0;margin-top:12px}}
.msg-group-extra{{display:flex;gap:14px;padding:1px 0;margin-left:54px}}
.msg-avatar{{width:40px;height:40px;border-radius:50%;flex-shrink:0;margin-top:2px}}
.msg-body{{flex:1;min-width:0}}
.msg-header{{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;margin-bottom:4px}}
.msg-author{{font-weight:600;font-size:15px}}
.msg-ts{{color:#72767d;font-size:12px}}
.bot-badge{{background:#5865f2;color:#fff;font-size:10px;padding:1px 5px;border-radius:4px;font-weight:600;margin-left:4px;vertical-align:middle}}
.msg-text{{color:#dcddde;word-break:break-word;white-space:pre-wrap}}
.msg-empty{{color:#72767d;font-style:italic}}
.msg-error{{color:#ed4245;font-style:italic;font-size:12px}}
.hover-ts{{color:#72767d;font-size:11px;min-width:40px;padding-top:3px;flex-shrink:0;text-align:right;opacity:0;transition:opacity 0.15s}}
.msg-group-extra:hover .hover-ts{{opacity:1}}
.attachment{{margin-top:6px}}
.att-image{{max-width:400px;max-height:300px;border-radius:4px;display:block}}
.file-att{{background:#2f3136;padding:8px 12px;border-radius:4px;font-size:13px}}
.embed{{background:#2f3136;border-radius:0 4px 4px 0;padding:10px 14px;margin-top:6px;max-width:480px}}
.embed-author{{display:flex;align-items:center;gap:6px;margin-bottom:6px;font-size:13px;font-weight:600;color:#dcddde}}
.embed-author-icon{{width:20px;height:20px;border-radius:50%}}
.embed-title{{font-weight:700;color:#fff;margin-bottom:6px;font-size:15px}}
.embed-title a{{color:#00aff4}}
.embed-desc{{color:#dcddde;font-size:14px;margin-bottom:8px}}
.embed-fields{{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}}
.embed-field{{min-width:140px;flex:1}}
.embed-field.inline{{flex:0 1 auto;min-width:120px}}
.field-name{{font-weight:700;font-size:12px;color:#dcddde;margin-bottom:2px}}
.field-value{{font-size:13px;color:#dcddde}}
.embed-image{{max-width:400px;max-height:300px;border-radius:4px;margin-top:8px;display:block}}
.embed-thumbnail{{width:80px;height:80px;border-radius:4px;float:right;margin-left:10px;object-fit:cover}}
.embed-footer{{display:flex;align-items:center;gap:6px;margin-top:8px;font-size:12px;color:#72767d;border-top:1px solid #40444b;padding-top:6px}}
.footer-icon{{width:16px;height:16px;border-radius:50%}}
.reactions{{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}}
.reaction{{background:#2f3136;border:1px solid #40444b;border-radius:8px;padding:3px 8px;font-size:13px;cursor:default}}
.footer-bar{{background:#2f3136;text-align:center;padding:14px;color:#72767d;font-size:12px;border-top:1px solid #202225;margin-top:20px}}
@media(max-width:600px){{.att-image,.embed-image{{max-width:100%}}.embed{{max-width:100%}}}}
</style>
</head>
<body>
<div class="header">
{server_icon_html}
<div class="header-info">
<div class="server-name">{self._escape_html(guild.name)}</div>
<div class="channel-name">#{self._escape_html(channel.name)}</div>
<div class="msg-total">{len(raw_messages)} messages</div>
</div>
</div>
<div class="participants">{user_rows}</div>
<div class="messages">{messages_html}</div>
<div class="footer-bar">Transcript generated {datetime.now().strftime("%B %d, %Y at %I:%M %p")} &bull; Team Nexus | MM &amp; EXCH</div>
</body>
</html>'''

            with open(filepath, 'w', encoding='utf-8', errors='replace') as f:
                f.write(html_content)

            print(f"✅ HTML transcript generated: {filepath}")
            return filepath

        except Exception as e:
            print(f"🚨 HTML transcript generation failed: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    async def distribute_transcript(self, guild, ticket_data, transcript_path):
        """Distribute transcript to relevant parties"""
        if not transcript_path or not os.path.exists(transcript_path):
            print(f"Transcript file not found: {transcript_path}")
            return
        
        # Ensure ticket_data is a dict with .get() support
        if ticket_data is not None and not isinstance(ticket_data, dict):
            try:
                ticket_data = dict(ticket_data)
            except Exception:
                ticket_data = {}
        if ticket_data is None:
            ticket_data = {}
        
        try:
            # Create minimal embed to avoid size limits completely
            embed = discord.Embed(
                title="🎫 Transcript",
                description=f"Ticket: {ticket_data.get('ticket_id', 'Unknown')}",
                color=0x0099ff
            )
            # Add minimal info only
            if ticket_data.get('user_id'):
                embed.add_field(name="Owner", value=f"<@{ticket_data['user_id']}>", inline=True)
            if ticket_data.get('claimed_by'):
                embed.add_field(name="Staff", value=f"<@{ticket_data['claimed_by']}>", inline=True)
            
            sent_to = []
            
            # Send to ticket owner via DM
            try:
                user = await self.bot.fetch_user(ticket_data.get('user_id')) if ticket_data.get('user_id') else None
                if user:
                    # Generate HTML transcript first
                    html_path = await self.generate_html_transcript(guild.get_channel(ticket_data.get('channel_id')), ticket_data)
                    if html_path and os.path.exists(html_path):
                        with open(html_path, 'rb') as f:
                            file_data = f.read()
                        file_obj = discord.File(fp=io.BytesIO(file_data), filename=f"transcript_{ticket_data['ticket_id']}.html")
                        # Send with the exact format from screenshot
                        await user.send(
                            content=f"📋 **Transcript for ticket {ticket_data['ticket_id']}**\nDeal completed successfully!",
                            file=file_obj
                        )
                    else:
                        # Fallback to TXT if HTML fails
                        with open(transcript_path, 'rb') as f:
                            file_data = f.read()
                        file_obj = discord.File(fp=io.BytesIO(file_data), filename=f"transcript_{ticket_data['ticket_id']}.txt")
                        await user.send(
                            content=f"📋 **Transcript for ticket {ticket_data['ticket_id']}**\nDeal completed successfully!",
                            file=file_obj
                        )
                    sent_to.append(f"Owner: {user.display_name}")
                    print(f"Transcript sent to ticket owner: {user.display_name}")
            except discord.Forbidden:
                print(f"Could not DM transcript to user {ticket_data['user_id']} - DMs disabled")
            except Exception as e:
                print(f"Error sending transcript to user {ticket_data['user_id']}: {e}")
            
            # Send to claimer via DM (if exists and different from owner)
            if ticket_data['claimed_by'] and ticket_data['claimed_by'] != ticket_data['user_id']:
                try:
                    claimer = await self.bot.fetch_user(ticket_data['claimed_by'])
                    if claimer:
                        # Generate HTML transcript for claimer
                        html_path = await self.generate_html_transcript(guild.get_channel(ticket_data.get('channel_id')), ticket_data)
                        if html_path and os.path.exists(html_path):
                            with open(html_path, 'rb') as f:
                                file_data = f.read()
                            file_obj = discord.File(fp=io.BytesIO(file_data), filename=f"transcript_{ticket_data['ticket_id']}.html")
                            # Send with the exact format from screenshot
                            await claimer.send(
                                content=f"📋 **Transcript for ticket {ticket_data['ticket_id']}**\nDeal completed successfully!",
                                file=file_obj
                            )
                        else:
                            # Fallback to TXT if HTML fails
                            with open(transcript_path, 'rb') as f:
                                file_data = f.read()
                            file_obj = discord.File(fp=io.BytesIO(file_data), filename=f"transcript_{ticket_data['ticket_id']}.txt")
                            await claimer.send(
                                content=f"📋 **Transcript for ticket {ticket_data['ticket_id']}**\nDeal completed successfully!",
                                file=file_obj
                            )
                        sent_to.append(f"Claimer: {claimer.display_name}")
                        print(f"Transcript sent to ticket claimer: {claimer.display_name}")
                except discord.Forbidden:
                    print(f"Could not DM transcript to claimer {ticket_data['claimed_by']} - DMs disabled")
                except Exception as e:
                    print(f"Error sending transcript to claimer {ticket_data['claimed_by']}: {e}")
            
            # Generate and send HTML transcript if possible
            html_path = None
            try:
                html_path = await self.generate_html_transcript(guild.get_channel(ticket_data.get('channel_id')), ticket_data)
            except Exception as e:
                print(f"Failed to generate HTML transcript: {e}")
            
            # Send to transcript channel
            transcript_channel = guild.get_channel(TRANSCRIPT_CHANNEL)
            if transcript_channel:
                try:
                    # Send ONLY HTML transcript - no TXT files
                    files = []
                    embed_copy = embed.copy()
                    
                    if html_path and os.path.exists(html_path):
                        # Send HTML transcript
                        with open(html_path, 'rb') as f:
                            html_data = f.read()
                        files.append(discord.File(fp=io.BytesIO(html_data), filename=f"transcript_{ticket_data['ticket_id']}.html"))
                        embed_copy.add_field(name="📄 Format", value="HTML (Modern View)", inline=False)
                    else:
                        # Fallback to TXT only if HTML generation completely failed
                        with open(transcript_path, 'rb') as f:
                            file_data = f.read()
                        files.append(discord.File(fp=io.BytesIO(file_data), filename=f"transcript_{ticket_data['ticket_id']}.txt"))
                        embed_copy.add_field(name="📄 Format", value="Text (HTML Failed)", inline=False)
                    
                    # Add minimal summary to avoid size issues
                    recipient_count = len(sent_to) if sent_to else 0
                    embed_copy.add_field(name="Recipients", value=f"{recipient_count} people", inline=False)
                    
                    await transcript_channel.send(embed=embed_copy, files=files)
                    print(f"Transcript sent to transcript channel: {transcript_channel.name}")
                except Exception as e:
                    print(f"Error sending transcript to transcript channel: {e}")
            else:
                print(f"Transcript channel '{TRANSCRIPT_CHANNEL}' not found")
            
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
