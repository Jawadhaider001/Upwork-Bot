import discord
from discord.ext import commands, tasks
from discord import app_commands
import sqlite3
import os
import re

# --- Configuration ---
TOKEN = 'YOUR_DISCORD_BOT_TOKEN_HERE'
DB_PATH = "upwork_jobs.db" # Connect with the same DB used in scraper for real-time data access

class MyBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        print(f"[*] Syncing commands...")
        await self.tree.sync()
        print("[!] All commands synced!")
        

bot = MyBot()

# --- 1. AUTOMATIC THREADS (Database Based) ---
@bot.event
async def on_message(message):
    if message.author == bot.user:
        return 
    
    # thread
    if message.author.bot:
        try:
            # 1. Thread Create Karein
            thread = await message.create_thread(
                name=f"📄 Full Details",
                auto_archive_duration=60 
            )

            # 2. Database se Data Match Karein
            if os.path.exists(DB_PATH):
                conn = sqlite3.connect(DB_PATH, timeout=20) # 20 seconds timeout (database lock ke liye discord thread ke liye)
                cursor = conn.cursor()
                
                # Title nikalne ki koshish (Pehli line)
                first_line = message.content.split('\n')[0].replace('🚀', '').strip()
                search_query = first_line[:30] # Match karne ke liye pehle 30 characters
                
                cursor.execute("SELECT description, link FROM jobs WHERE title LIKE ?", (f'%{search_query}%',))
                row = cursor.fetchone()
                conn.close()

                if row:
                    desc, link = row
                    embed = discord.Embed(title="📝 Job Full Description", description=desc[:4000], color=discord.Color.blue())
                    embed.add_field(name="🔗 Apply Link", value=f"[Click Here to Open]({link})")
                    await thread.send(embed=embed)
                else:
                    await thread.send("⚠️ No details of this job found in database!.")
            else:
                await thread.send("❌ Error: `upwork_jobs.db` was not found.")

        except Exception as e:
            print(f"Thread Detail Error: {e}")

    await bot.process_commands(message)

# --- 2. SEARCH COMMAND (Database Based) ---
@bot.tree.command(name="search", description="Search jobs from Database")
@app_commands.choices(category=[
    app_commands.Choice(name="Python", value="Python jobs"),
    app_commands.Choice(name="Front-end", value="Front-end jobs"),
    app_commands.Choice(name="Java", value="java jobs"),
    app_commands.Choice(name="Full Stack", value="Full Stack Developer jobs"),
])
async def search(interaction: discord.Interaction, category: app_commands.Choice[str], min_price: int = 0, max_price: int = 5000):
    await interaction.response.defer()
    
    if not os.path.exists(DB_PATH):
        await interaction.followup.send("❌ Database file nahi mili!")
        return

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Category ke hisab se latest 5 jobs nikalna
        query = "SELECT title, budget, link FROM jobs WHERE category = ? ORDER BY date_found DESC LIMIT 5"
        cursor.execute(query, (category.value,))
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            await interaction.followup.send(f"⚠️ {category.name} mein koi jobs nahi milin.")
            return

        response = f"🔎 **Latest {category.name} Results:**\n"
        count = 0
        for title, budget, link in rows:
            # Budget se number nikalna filter ke liye
            price_match = re.search(r'\d+', str(budget).replace(',', ''))
            price_val = int(price_match.group()) if price_match else 0

            if min_price <= price_val <= max_price:
                count += 1
                response += f"\n🚀 **{title[:70]}**\n💰 `{budget}` | [Link]({link})\n"

        await interaction.followup.send(response if count > 0 else "⚠️ Is price range mein kuch nahi mila.")
    except Exception as e:
        await interaction.followup.send(f"❌ Error: {e}")

# --- 3. STATUS COMMAND ---
@bot.tree.command(name="status", description="Check Bot Status")
async def status(interaction: discord.Interaction):
    await interaction.response.send_message("🛡️ **Jobs Hunter Bot:** Database Mode Online!")

# --- Run ---
if __name__ == "__main__":
    bot.run(TOKEN)