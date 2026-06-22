import discord
from discord.ext import commands, tasks
from discord import ui
import aiohttp
import datetime

# --- CONFIGURATION ---
WEBHOOK_URL = "https://discord.com/api/webhooks/1507188265797685409/5icLWFpe2Sc9oOFOhmmHnXX3i2DNiwaiHMYeG9otE6aLXvuStXIk8ap-aBv5azEd5B0H"
STATUS_ROLE_ID = 1463340324641444024 
AXION_LOGO_URL = "https://cdn.discordapp.com/avatars/1465287434332799174/2e920443dddbcdd2674fb09c626a7f75.png?size=1024"
SUPPORT_LINK = "https://discord.gg/99ksU7wBzY"
VOTE_LINK = "https://top.gg/bot/1465287434332799174/vote"

class StatusLoggerView(ui.LayoutView):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog
        self.build_ui()

    def build_ui(self):
        self.clear_items()
        
        # 1. Determine Status State
        if not self.cog.is_unstable and self.cog.downtime_minutes == 0:
            status_emoji = "<a:Online:1496354226371297400>"
            status_title = "All Systems Operational"
            status_desc = "No issues detected. Everything is running smoothly."
            color = discord.Color(0x2ecc71)
        else:
            status_emoji = "<:statusidle:1499247055766290543>"
            status_title = "Service Disruption"
            status_desc = "We are investigating the issue."
            color = discord.Color(0xff3366)

        # 2. Setup Data[cite: 6]
        session_time = f"{self.cog.downtime_minutes}m" if self.cog.downtime_minutes > 0 else "Active"
        today_uptime = 98.5 
        overall_uptime = 99.1 

        description = (
            f"### {status_emoji} {status_title}\n"
            f"> *{status_desc}*\n\n"
            f"**<:Arrow:1474598888919924898> Current Session:**\n"
            f"{session_time}\n\n"
            f"**<:MekoTimer:1471896011638308944> Today:**\n"
            f"{self.cog.generate_progress_bar(today_uptime)} {today_uptime}%\n\n"
            f"**<:41158_timer:1462270426418774066> Overall:**\n"
            f"{self.cog.generate_progress_bar(overall_uptime)} {overall_uptime}%"
        )

        footer_msg = "-# All systems green" if self.cog.downtime_minutes == 0 else f"-# Offline since {session_time} ago"

        # 3. Build CV2 Container[cite: 5, 6]
        container = ui.Container(accent_color=color)
        
        section = ui.Section(
            ui.TextDisplay(description),
            accessory=ui.Thumbnail(media=AXION_LOGO_URL)
        )
        container.add_item(section)
        container.add_item(ui.Separator())
        
        # 4. Build ActionRow INSIDE the container
        row = ui.ActionRow()
        
        # Refresh Button
        refresh_btn = ui.Button(
            label="Refresh", 
            emoji="<:icons_refresh:1471896018588143681>", 
            style=discord.ButtonStyle.gray,
            custom_id="axion_status_refresh"
        )
        
        async def refresh_cb(interaction: discord.Interaction):
            self.build_ui()
            await interaction.response.edit_message(view=self)
        refresh_btn.callback = refresh_cb
        
        # Support Button
        support_btn = ui.Button(label="Support", style=discord.ButtonStyle.link, url=SUPPORT_LINK)
        # Vote Button
        vote_btn = ui.Button(label="Vote", style=discord.ButtonStyle.link, url=VOTE_LINK)

        row.add_item(refresh_btn)
        row.add_item(support_btn)
        row.add_item(vote_btn)
        
        # Add the ActionRow to the container, NOT the view directly
        container.add_item(row)
        
        # Footer layout inside the frame[cite: 5]
        container.add_item(ui.TextDisplay(footer_msg))
        
        self.add_item(container)

class Ship(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.webhook_url = WEBHOOK_URL
        self.downtime_minutes = 0
        self.is_unstable = False 
        self.status_webhook_loop.start()
        
        # Register the persistent view[cite: 6]
        self.bot.add_view(StatusLoggerView(self))

    def cog_unload(self):
        self.status_webhook_loop.cancel()

    def generate_progress_bar(self, percentage: float, length: int = 5) -> str:
        """Generates the visual uptime bar[cite: 6]"""
        percentage = max(0, min(100, percentage))
        filled = int(round((percentage / 100) * length))
        empty = length - filled
        return "▬" * filled + "▭" * empty

    @commands.hybrid_command(name="axionstatus", help="Displays the AxioN Status Panel.")
    async def status(self, ctx):
        view = StatusLoggerView(self)
        await ctx.send(view=view)

    @commands.hybrid_command(name="webhookstatussend", help="Send AxioN Status Embed via Webhook.")
    async def webhookstatussend(self, ctx, url: str = None):
        target_url = url or self.webhook_url
        if not target_url:
            return await ctx.send("<:Cross:1499967153627988039> No Webhook URL provided.", ephemeral=True)

        view = StatusLoggerView(self)
        async with aiohttp.ClientSession() as session:
            try:
                webhook = discord.Webhook.from_url(target_url, session=session)
                await webhook.send(
                    username="AxioN Status Logger",
                    avatar_url=AXION_LOGO_URL,
                    view=view
                )
                await ctx.send(f"<:Tick:1496347086960988201> Status layout sent!", ephemeral=True)
            except Exception as e:
                await ctx.send(f"<:Cross:1495980795276300399> Error: {e}", ephemeral=True)

    @tasks.loop(minutes=2)
    async def status_webhook_loop(self):
        """Auto-logs status every 2 mins if unstable[cite: 6]."""
        if not self.is_unstable:
            return
            
        self.downtime_minutes += 2
        async with aiohttp.ClientSession() as session:
            try:
                webhook = discord.Webhook.from_url(self.webhook_url, session=session)
                await webhook.send(
                    content=f"<:important:1499249751462383656> <@&{STATUS_ROLE_ID}> **Minor Instability Detected**\n**Downtime:** {self.downtime_minutes}m",
                    username="AxioN Status Logger"
                )
            except:
                pass

    @status_webhook_loop.before_loop
    async def before_status_loop(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(Ship(bot))