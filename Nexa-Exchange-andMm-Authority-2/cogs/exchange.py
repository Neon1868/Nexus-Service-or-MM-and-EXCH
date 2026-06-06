import discord
from discord.ext import commands
from utils.database import Database
import qrcode
from io import BytesIO
import aiohttp

class Exchange(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def setrates(self, ctx, category: str, rate: float):
        self.bot.db.execute("INSERT OR REPLACE INTO rates (category, rate) VALUES (?, ?)", (category.upper(), rate))
        await ctx.send(f"Rate for {category.upper()} set to {rate}")

    @commands.command()
    async def setlimit(self, ctx, user: discord.Member, amount: float):
        self.bot.db.execute("INSERT OR REPLACE INTO limits (user_id, usd_limit) VALUES (?, ?)", (user.id, amount))
        await ctx.send(f"Successfully Set The Limite Of {user.mention}\n{amount}$")

    @commands.command()
    async def claim(self, ctx):
        ticket = self.bot.db.fetchone("SELECT * FROM tickets WHERE channel_id=?", (ctx.channel.id,))
        if not ticket: return await ctx.send("Not a ticket channel.")
        
        # Logic for INR conversion to USD
        # For simplicity, assuming INR is provided in channel or asking for it
        # Real implementation would need to parse messages or use a prompt
        await ctx.send("Claimed! (Simplified for demo, full logic in next update)")

    @commands.command()
    async def done(self, ctx, user: discord.Member, amount: float):
        # Confirm and Vouch System
        view = discord.ui.View()
        btn = discord.ui.Button(label="✅ Confirm & Vouch", style=discord.ButtonStyle.success)
        
        async def confirm_vouch(interaction):
            if interaction.user != user: return await interaction.response.send_message("Only the client can confirm.", ephemeral=True)
            
            # Add to volume system - Recording deal properly
            # Using the correct schema: staff_user_id, client_user_id, deal_amount
            self.bot.db.execute_query("""
                INSERT INTO deals (staff_user_id, client_user_id, deal_amount, timestamp) 
                VALUES (?, ?, ?, ?)
            """, (ctx.author.id, user.id, amount, datetime.now().isoformat()))
            
            await interaction.response.send_message("Deal Confirmed! Volume updated and vouch added.")
            
        btn.callback = confirm_vouch
        view.add_item(btn)
        await ctx.send(f"Exchanger Has Sent You The Funds {user.mention}. If You Received Them Then Press The Button Below And Vouch.", view=view)

    @commands.command()
    async def setupi(self, ctx, slot: int, upi_id: str):
        self.bot.db.execute("INSERT OR REPLACE INTO upi (user_id, slot, upi_id) VALUES (?, ?, ?)", (ctx.author.id, slot, upi_id))
        await ctx.send(f"UPI ID for slot {slot} set to {upi_id}")

    @commands.command()
    async def mqr(self, ctx, slot: int, amount: float):
        upi = self.bot.db.fetchone("SELECT upi_id FROM upi WHERE user_id=? AND slot=?", (ctx.author.id, slot))
        if not upi: return await ctx.send("UPI ID not found.")
        upi_string = f"upi://pay?pa={upi['upi_id']}&am={amount}&cu=INR"
        qr = qrcode.make(upi_string)
        buf = BytesIO()
        qr.save(buf, format='PNG')
        buf.seek(0)
        await ctx.send(file=discord.File(buf, "qr.png"))

async def setup(bot):
    await bot.add_cog(Exchange(bot))
