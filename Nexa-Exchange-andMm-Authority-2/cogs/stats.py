import discord
  from discord.ext import commands
  from datetime import datetime, timedelta

  class Stats(commands.Cog):
      def __init__(self, bot):
          self.bot = bot

    @commands.command()
    async def volume(self, ctx):
        # Implementation of volume system with daily, weekly, monthly, all-time
        deals = self.bot.db.fetchall("SELECT usd_amount, timestamp FROM deals")
        daily, weekly, monthly, all_time = 0, 0, 0, 0
        now = datetime.now()
        for d in deals:
            ts = datetime.fromisoformat(d['timestamp'])
            amt = d['usd_amount']
            all_time += amt
            if ts > now - timedelta(days=1): daily += amt
            if ts > now - timedelta(weeks=1): weekly += amt
            if ts > now - timedelta(days=30): monthly += amt
        
        embed = discord.Embed(title="📊 Team Nexus | Volume Statistics", color=0xFFFF00)
        embed.add_field(name="📅 Daily Volume", value=f"${daily:.2f}", inline=True)
        embed.add_field(name="📅 Weekly Volume", value=f"${weekly:.2f}", inline=True)
        embed.add_field(name="📅 Monthly Volume", value=f"${monthly:.2f}", inline=True)
        embed.add_field(name="🌎 All-Time Volume", value=f"${all_time:.2f}", inline=False)
        embed.set_footer(text="Team Nexus | MM & EXCH")
        await ctx.send(embed=embed)

      @commands.command()
      async def sp(self, ctx, user: discord.Member = None):
          user = user or ctx.author
          limit = self.bot.db.fetchone("SELECT usd_limit FROM limits WHERE user_id=?", (user.id,))
          deals = self.bot.db.fetchall("SELECT usd_amount, timestamp FROM deals WHERE staff_id=?", (user.id,))
          
          daily, weekly, monthly, all_time = 0, 0, 0, 0
          now = datetime.now()
          for d in deals:
              ts = datetime.fromisoformat(d['timestamp'])
              amt = d['usd_amount']
              all_time += amt
              if ts > now - timedelta(days=1): daily += amt
              if ts > now - timedelta(weeks=1): weekly += amt
              if ts > now - timedelta(days=30): monthly += amt

          embed = discord.Embed(title=f"👤 Staff Profile: {user.display_name}", color=0xFFFF00)
          embed.add_field(name="Staff Limit", value=f"${limit['usd_limit'] if limit else 0.0}", inline=True)
          embed.add_field(name="Total Volume", value=f"${all_time:.2f}", inline=True)
          embed.add_field(name="Daily Volume", value=f"${daily:.2f}", inline=True)
          embed.add_field(name="Weekly Volume", value=f"${weekly:.2f}", inline=True)
          embed.add_field(name="Monthly Volume", value=f"${monthly:.2f}", inline=True)
          embed.set_footer(text="Team Nexus | MM & EXCH")
          await ctx.send(embed=embed)

  async def setup(bot):
      await bot.add_cog(Stats(bot))
  