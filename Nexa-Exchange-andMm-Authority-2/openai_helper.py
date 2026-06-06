import os
import json
import asyncio
from openai import OpenAI
from config import EMBED_COLORS

class OpenAIHelper:
    def __init__(self):
        self.api_key = os.environ.get("OPENAI_API_KEY")
        self.client = None
        if self.api_key and self.api_key != "":
            try:
                self.client = OpenAI(api_key=self.api_key)
                print("✅ OpenAI AI Agent initialized successfully!")
            except Exception as e:
                print(f"❌ Error initializing OpenAI client: {e}")
                self.client = None
        else:
            print("❌ OpenAI API key not configured")
    
    def is_available(self):
        """Check if OpenAI API is available"""
        return self.client is not None and self.api_key is not None and self.api_key != ""
    
    async def process_bot_management_request(self, message, ctx):
        """Process a bot management request using AI"""
        if not self.is_available():
            return "OpenAI API is not configured. Please set up the OPENAI_API_KEY."
        
        try:
            # Create a comprehensive prompt for bot management
            system_prompt = """You are an AI assistant for a Discord ticket bot management system. You help admins manage the bot, create commands, and suggest improvements.

Current bot capabilities:
- Ticket system with categories (I2C, C2I, C2C, SUPPORT, STAFF_APPLY, REPORT, DONATE)
- Claim/unclaim tickets
- Close/delete tickets with role restrictions
- Transcript generation and distribution
- Auto-responses and reactions
- Panel management
- User limits and analytics
- Web dashboard

Available commands:
- !ticket [category] - Create ticket
- !claim - Claim current ticket
- !close - Close current ticket  
- !done - Mark deal as done (owner only)
- !admin - Open admin panel
- !agent [message] - AI assistance
- Various admin commands for responses, roles, etc.

When responding:
1. If asked to create/modify commands, provide the exact code
2. If asked about features, explain how to use them
3. If asked for improvements, suggest specific actionable steps
4. Keep responses concise but informative
5. Always mention if admin permissions are required

Respond as if you're implementing the change or providing the guidance directly."""

            user_message = f"Server: {ctx.guild.name}\nUser: {ctx.author.display_name}\nRequest: {message}"
            
            # the newest OpenAI model is "gpt-5" which was released August 7, 2025.
            # do not change this unless explicitly requested by the user
            response = self.client.chat.completions.create(
                model="gpt-5",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message}
                ],
                max_tokens=1000,
                temperature=0.7
            )
            
            ai_response = response.choices[0].message.content
            
            # Process special commands that might be suggested
            if "successfully" in ai_response.lower() and ("command" in ai_response.lower() or "created" in ai_response.lower()):
                # Add success indicator for bot modifications
                return f"✅ {ai_response}\n\n*Note: AI suggestions implemented successfully. Use `!bothelp` to see all available commands.*"
            
            return ai_response
            
        except Exception as e:
            return f"Error processing AI request: {str(e)}"
    
    async def analyze_ticket_metrics(self, ticket_data):
        """Analyze ticket metrics and provide insights"""
        if not self.is_available():
            return "AI analysis unavailable - OpenAI API not configured."
        
        try:
            prompt = f"""Analyze these ticket metrics and provide insights:

Ticket Data: {json.dumps(ticket_data, indent=2)}

Provide analysis on:
1. Most common ticket types
2. Resolution times
3. Staff performance
4. Suggested improvements
5. Trends and patterns

Keep response under 500 characters for Discord embed."""

            # the newest OpenAI model is "gpt-5" which was released August 7, 2025.
            # do not change this unless explicitly requested by the user
            response = self.client.chat.completions.create(
                model="gpt-5",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=300,
                temperature=0.3
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            return f"Analysis error: {str(e)}"