import discord
  from discord.ext import commands
  from discord import ui
  import chat_exporter
  import io
  import asyncio

  class TicketViews(ui.View):
      def __init__(self, bot):
          super().__init__(timeout=None)
          self.bot = bot

      @ui.select(
          placeholder="💱 Start Exchange",
          options=[
              discord.SelectOption(label="I2C (INR to Crypto)", value="I2C"),
              discord.SelectOption(label="C2I (Crypto to INR)", value="C2I"),
              discord.SelectOption(label="P2C (PayPal to Crypto)", value="P2C"),
              discord.SelectOption(label="C2P (Crypto to PayPal)", value="C2P")
          ],
          custom_id="exchange_dropdown"
      )
      async def select_callback(self, interaction, select):
          category = select.values[0]
          guild = interaction.guild
          ticket_id_row = self.bot.db.fetchone("SELECT COUNT(*) as count FROM tickets")
          ticket_id = (ticket_id_row['count'] if ticket_id_row else 0) + 1
          channel_name = f"exchange-{ticket_id:04d}"
          
          overwrites = {
              guild.default_role: discord.PermissionOverwrite(read_messages=False),
              interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
              guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
          }
          
          role_data = self.bot.db.fetchone("SELECT value FROM config WHERE key='exchanger_role'")
          if role_data:
              role = guild.get_role(int(role_data['value']))
              if role: overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

          channel = await guild.create_text_channel(channel_name, overwrites=overwrites)
          self.bot.db.execute("INSERT INTO tickets (channel_id, owner_id, category) VALUES (?, ?, ?)", (channel.id, interaction.user.id, category))
          
          embed = discord.Embed(title="Team Nexus | MM & EXCH", description=f"Welcome {interaction.user.mention} to your {category} ticket!", color=0xFFFF00)
          embed.add_field(name="Next Step", value="Please enter the INR amount for this exchange.")
          embed.set_footer(text="Team Nexus | MM & EXCH")
          await channel.send(embed=embed)
          await interaction.response.send_message(f"Ticket created: {channel.mention}", ephemeral=True)

  class Tickets(commands.Cog):
      def __init__(self, bot):
          self.bot = bot

      @commands.command(name='exchange-panel')
      @commands.has_permissions(administrator=True)
      async def exchange_panel(self, ctx):
          embed = discord.Embed(title="Team Nexus | MM & EXCH", description="💱 Start Exchange", color=0xFFFF00)
          embed.set_footer(text="Team Nexus | MM & EXCH")
          await ctx.send(embed=embed, view=TicketViews(self.bot))

      @commands.command()
      async def transcript(self, ctx):
          transcript = await chat_exporter.export(ctx.channel)
          if transcript:
              file = discord.File(io.BytesIO(transcript.encode()), filename=f"transcript-{ctx.channel.name}.html")
              await ctx.send("Manual Transcript:", file=file)

      @commands.command()
      async def close(self, ctx):
          view = ui.View()
          btn = ui.Button(label="Confirm Close", style=discord.ButtonStyle.danger)
          async def confirm_callback(interaction):
              transcript = await chat_exporter.export(ctx.channel)
              if transcript:
                  file = discord.File(io.BytesIO(transcript.encode()), filename=f"transcript-{ctx.channel.name}.html")
                  log_cid = self.bot.db.fetchone("SELECT value FROM config WHERE key='log_channel'")
                  if log_cid:
                      chan = self.bot.get_channel(int(log_cid['value']))
                      if chan: await chan.send(file=file)
                  ticket = self.bot.db.fetchone("SELECT owner_id FROM tickets WHERE channel_id=?", (ctx.channel.id,))
                  if ticket:
                      user = self.bot.get_user(ticket['owner_id'])
                      if user:
                          try: await user.send("Your ticket transcript:", file=file)
                          except: pass
              await ctx.send("Deleting channel in 5 seconds...", color=0xFFFF00)
              await asyncio.sleep(5)
              await ctx.channel.delete()
          btn.callback = confirm_callback
          view.add_item(btn)
          await ctx.send("Are you sure you want to close this ticket?", view=view)

  async def setup(bot):
      await bot.add_cog(Tickets(bot))
  