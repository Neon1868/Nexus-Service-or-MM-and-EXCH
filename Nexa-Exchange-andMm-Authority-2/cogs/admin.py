import discord
from discord.ext import commands
from utils.database import Database

class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setlogchannel(self, ctx, channel: discord.TextChannel):
        self.bot.db.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('log_channel', ?)", (str(channel.id),))
        await ctx.send(f"Log channel set to {channel.mention}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setstaffrole(self, ctx, role: discord.Role):
        self.bot.db.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('staff_role', ?)", (str(role.id),))
        await ctx.send(f"Staff role set to {role.name}")

    @commands.command()
    @commands.has_permissions(administrator=True)
    async def setexchangerrole(self, ctx, role: discord.Role):
        self.bot.db.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('exchanger_role', ?)", (str(role.id),))
        await ctx.send(f"Exchanger role set to {role.name}")

async def setup(bot):
    await bot.add_cog(Admin(bot))
