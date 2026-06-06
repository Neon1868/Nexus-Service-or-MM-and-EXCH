import discord
  from discord.ext import commands
  import os
  from utils.database import Database

  TOKEN = os.environ.get('DISCORD_BOT_TOKEN')
  PREFIX = "."

  class HelpDropdown(discord.ui.Select):
      def __init__(self):
          options = [
              discord.SelectOption(label="Admin Commands", description="Settings and Configuration", emoji="👑"),
              discord.SelectOption(label="Exchange Commands", description="Core Exchange features", emoji="💼"),
              discord.SelectOption(label="Staff Systems", description="Volume and Leaderboards", emoji="📊"),
              discord.SelectOption(label="Utility Commands", description="User tools", emoji="🛠")
          ]
          super().__init__(placeholder="Choose a category...", options=options)

      async def callback(self, interaction: discord.Interaction):
          embed = discord.Embed(title=f"📖 {self.values[0]}", color=0xFFFF00)
          if self.values[0] == "Admin Commands":
              embed.add_field(name=".setlogchannel", value="Set the log channel", inline=False)
              embed.add_field(name=".setstaffrole", value="Set staff role", inline=False)
              embed.add_field(name=".setexchangerrole", value="Set exchanger role", inline=False)
          elif self.values[0] == "Exchange Commands":
              embed.add_field(name=".exchange-panel", value="Deploy exchange panel", inline=False)
              embed.add_field(name=".setrates", value="Set exchange rates", inline=False)
              embed.add_field(name=".claim", value="Claim a ticket", inline=False)
              embed.add_field(name=".done", value="Mark deal as done", inline=False)
              embed.add_field(name=".close", value="Close ticket", inline=False)
              embed.add_field(name=".transcript", value="Manual transcript", inline=False)
          elif self.values[0] == "Staff Systems":
              embed.add_field(name=".setlimit", value="Set staff USD limit", inline=False)
              embed.add_field(name=".volume", value="View volume stats", inline=False)
              embed.add_field(name=".leaderboard", value="View staff leaderboard", inline=False)
              embed.add_field(name=".sp", value="Staff profile", inline=False)
          elif self.values[0] == "Utility Commands":
              embed.add_field(name=".p", value="User profile", inline=False)
              embed.add_field(name=".ltcbal", value="Check LTC balance", inline=False)
              embed.add_field(name=".setupi", value="Set UPI ID", inline=False)
              embed.add_field(name=".mqr", value="Generate UPI QR", inline=False)
        embed.set_footer(text="Team Nexus | MM & EXCH")
          await interaction.response.edit_message(embed=embed)

  class HelpView(discord.ui.View):
      def __init__(self):
          super().__init__()
          self.add_item(HelpDropdown())

  class FocusBot(commands.Bot):
      def __init__(self):
          intents = discord.Intents.all()
          super().__init__(command_prefix=PREFIX, intents=intents, help_command=None)
          self.db = Database()

      async def setup_hook(self):
          for filename in os.listdir('Nexa-Exchange-andMm-Authority-2/cogs'):
              if filename.endswith('.py'):
                  await self.load_extension(f'cogs.{filename[:-3]}')

      async def on_ready(self):
          print("Team Nexus | MM & EXCH Enterprise Online")
          await self.tree.sync()

  bot = FocusBot()

    @bot.command()
    async def help(ctx):
        view = HelpView()
        embed = discord.Embed(title="📖 Team Nexus Bot Commands", description="Select a category from the dropdown below", color=0xFFFF00)
        embed.set_footer(text="Team Nexus | MM & EXCH")
        await ctx.send(embed=embed, view=view)

  if __name__ == "__main__":
      bot.run(TOKEN)
  