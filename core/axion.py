from __future__ import annotations
from discord.ext import commands, tasks
import discord
from discord import ui 
import aiohttp
import asyncio
import time
import typing
import aiosqlite
import storage
from typing import List
from colorama import Fore, Style, init
from utils.config import OWNER_IDS
from utils import getConfig, updateConfig
from .Context import Context

init(autoreset=True)

# Webhook for Shard Logs
LOG_WEBHOOK_URL = "https://discord.com/api/webhooks/1507187906245038180/80X68fqoC3d9IXE103eL1VB-2AUw6Uy107kNHTeVg3JsOVTU_VflWyOSLYJ8DASl4YDF"

extensions: List[str] = ["cogs"]

class axion(commands.AutoShardedBot):
    def __init__(self, *args, **kwargs):
        intents = discord.Intents.all()
        intents.presences = True
        intents.members = True
        
        super().__init__(
            command_prefix=self.get_prefix,
            case_insensitive=True,
            intents=intents,
            strip_after_prefix=True,
            owner_ids=OWNER_IDS,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, replied_user=False, roles=False
            ),
            shard_count=5  # Updated to 5 shards
        )
        self.db: aiosqlite.Connection = None
        self.session: aiohttp.ClientSession = None

    async def setup_hook(self):
        """Initialize core systems without triggering rate limits"""
        self.db = await aiosqlite.connect('db/np.db')
        self.session = aiohttp.ClientSession()
        self.add_check(self._command_access_check)
        
        # Load Cogs
        await self.load_extensions()
        
        self.status_task.start()

    async def _command_access_check(self, ctx: Context) -> bool:
        if not ctx.guild or not ctx.command:
            return True

        access = await storage.command_access.get(ctx.guild.id)
        if not access:
            return True

        disabled = set(access.get("disabled_commands", []) or [])
        if ctx.command.qualified_name in disabled:
            raise commands.CheckFailure("This command has been disabled in this server.")

        return True

    async def send_shard_log(self, shard_id: int, status: str, color: int):
        """Dispatches shard status logs via Webhook using Layout V2"""
        if not LOG_WEBHOOK_URL or not self.session:
            return

        webhook = discord.Webhook.from_url(LOG_WEBHOOK_URL, session=self.session)
        
        view = ui.LayoutView()
        container = ui.Container(accent_color=color)
        
        status_icon = "🟢" if status in ["Connected", "Ready"] else "🔴"
        if "Resumed" in status: 
            status_icon = "🟡"
            
        description = (
            f"### {status_icon} Shard {status}\n"
            f"**Shard ID:** `{shard_id}`\n"
            f"**Total Shards:** `{self.shard_count}`\n"
            f"**Timestamp:** <t:{int(time.time())}:R>" 
        )
        
        container.add_item(ui.TextDisplay(description))
        view.add_item(container)

        try:
            await webhook.send(
                username=f"{self.user.name} - Shard Logger",
                avatar_url=self.user.display_avatar.url if self.user else None,
                view=view
            )
        except Exception as e:
            print(f"Failed to send shard log: {e}")

    # --- Shard Event Listeners ---

    async def on_shard_connect(self, shard_id: int):
        print(Fore.CYAN + f"Shard {shard_id} has connected.")
        await self.send_shard_log(shard_id, "Connected", 0x3498db)

    async def on_shard_ready(self, shard_id: int):
        print(Fore.GREEN + f"Shard {shard_id} is ready.")
        await self.send_shard_log(shard_id, "Ready", 0x2ecc71)

    async def on_shard_resumed(self, shard_id: int):
        """Triggers when a shard resumes its session"""
        print(Fore.YELLOW + f"Shard {shard_id} has resumed.")
        await self.send_shard_log(shard_id, "Resumed", 0xf1c40f)

    async def on_shard_disconnect(self, shard_id: int):
        print(Fore.RED + f"Shard {shard_id} has disconnected.")
        await self.send_shard_log(shard_id, "Disconnected", 0xe74c3c)

    # --- Manual Sync Command ---

    @commands.command(name="sync")
    @commands.is_owner()
    async def sync_commands(self, ctx: Context):
        """Manually sync slash commands to avoid rate limits"""
        await ctx.typing()
        try:
            synced = await self.tree.sync()
            await ctx.send(f"<:Tick:1496347086960988201> Successfully synced `{len(synced)}` global commands.")
        except discord.HTTPException as e:
            if e.status == 429:
                await ctx.send(f"<:Cross:1499967153627988039> Rate limited! Try again in `{e.retry_after:.2f}` seconds.")
            else:
                await ctx.send(f"<:Cross:1499967153627988039> Failed to sync: `{e}`")

    # --- Existing Logic ---

    async def load_extensions(self):
        for extension in extensions:
            try:
                await self.load_extension(extension) 
                print(Fore.BLUE + Style.BRIGHT + f"Loaded extension: {extension}")
            except Exception as e:
                print(f"{Fore.RED}{Style.BRIGHT}Failed to load extension {extension}. {e}")
        print(Fore.GREEN + Style.BRIGHT + "*" * 20)

    @tasks.loop(minutes=1)
    async def status_task(self):
        statuses = [
            discord.Streaming(name=".help | AxioN", url="https://twitch.tv/axionbot"),
            discord.Streaming(name=".invite", url="https://twitch.tv/axionbot"),
            discord.Streaming(name=".antinuke | Security", url="https://twitch.tv/axionbot"),
            discord.Streaming(name="Over AxioN HQ", url="https://twitch.tv/axionbot"),
        ]
        current_status = statuses[self.status_task.current_loop % len(statuses)]
        await self.change_presence(activity=current_status)

    @status_task.before_loop
    async def before_status_task(self):
        await self.wait_until_ready()

    async def get_prefix(self, message: discord.Message):
        default_prefix = ">"
        if not message.guild:
            async with self.db.execute("SELECT enabled FROM np WHERE id = ?", (message.author.id,)) as cursor:
                row = await cursor.fetchone()
                has_enabled = bool(row and row[0] == 1)
                return commands.when_mentioned_or(default_prefix, '' if has_enabled else default_prefix)(self, message)

        guild_id = message.guild.id
        data = await getConfig(guild_id)
        prefix = data.get("prefix", default_prefix)

        async with self.db.execute("SELECT enabled FROM np WHERE id = ?", (message.author.id,)) as cursor:
            row = await cursor.fetchone()
            if row and row[0] == 1:
                return commands.when_mentioned_or(prefix, '')(self, message)
            return commands.when_mentioned_or(prefix)(self, message)

    async def on_message_edit(self, before, after):
        if before.content == after.content or after.author.bot or not after.guild:
            return
        ctx: Context = await self.get_context(after, cls=Context)
        if ctx.command:
            await self.invoke(ctx)

    async def close(self):
        if self.db:
            await self.db.close()
        if self.session:
            await self.session.close()
        await super().close()

def setup_bot():
    return axion()