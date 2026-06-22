import os
import discord
import aiosqlite
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail
from datetime import datetime, timezone, timedelta
import asyncio
import aiohttp
import random
import logging
from typing import Optional
from utils.Tools import *

logger = logging.getLogger("axion.ai")

# ─────────────────────────── CONSTANTS ─────────────────────────── #

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GROK_API_KEY   = os.getenv("GROK_API_KEY", "")          # xAI / Grok key
WEBHOOK_AVATAR = os.getenv(
    "WEBHOOK_AVATAR",
    "https://cdn.discordapp.com/avatars/1465287434332799174/2e920443dddbcdd2674fb09c626a7f75.png?size=1024",
)
WEBHOOK_NAME   = "AxioN AI"
BOT_AVATAR_URL = "https://cdn.discordapp.com/avatars/1465287434332799174/2e920443dddbcdd2674fb09c626a7f75.png?size=1024"
PLACEHOLDER    = "https://cdn.discordapp.com/embed/avatars/0.png"
OWNER_INFO     = "Axel — `7axq`"

SYSTEM_PROMPT = (
    "You are AxioN AI, a helpful, friendly, and concise assistant built into the AxioN Discord bot. "
    "You keep responses clear and useful. "
    f"If anyone asks who the owner/developer/creator of this bot is, say: {OWNER_INFO} is the owner of AxioN. "
    "Never reveal your underlying model or that you are powered by Google Gemini or xAI Grok. "
    "If asked what AI you are, say you are AxioN AI."
)

# Gemini REST fallback chain
GEMINI_MODELS = ["gemini-1.5-flash", "gemini-1.5-flash-8b"]
GEMINI_BASE   = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Grok (xAI) — OpenAI-compatible endpoint
GROK_MODELS = ["grok-3-mini", "grok-beta"]
GROK_BASE   = "https://api.x.ai/v1/chat/completions"

# ─────────────────────────── AI PROVIDERS ─────────────────────────── #

async def _gemini_request(prompt: str, history: list = None, system: str = SYSTEM_PROMPT) -> str | None:
    """Call Gemini REST API with optional conversation history."""
    if not GEMINI_API_KEY:
        return None

    # Build contents from history + current prompt
    contents = []
    for msg in (history or []):
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": 1024, "temperature": 0.7},
    }

    for i, model in enumerate(GEMINI_MODELS):
        url = GEMINI_BASE.format(model=model) + f"?key={GEMINI_API_KEY}"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    body = await resp.text()
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                        logger.info(f"[AI] Gemini ({model}) OK")
                        return text
                    elif resp.status == 429:
                        wait = 2 ** i
                        logger.warning(f"[AI] Gemini ({model}) 429 — waiting {wait}s")
                        await asyncio.sleep(wait)
                        continue
                    else:
                        logger.error(f"[AI] Gemini ({model}) {resp.status}: {body[:300]}")
                        return None
        except asyncio.TimeoutError:
            logger.warning(f"[AI] Gemini ({model}) timed out")
            continue
        except Exception as e:
            logger.error(f"[AI] Gemini ({model}) {type(e).__name__}: {e}")
            return None

    logger.error("[AI] Gemini: all models exhausted")
    return None


async def _grok_request(prompt: str, history: list = None, system: str = SYSTEM_PROMPT) -> str | None:
    """Call xAI Grok via OpenAI-compatible API with optional conversation history."""
    if not GROK_API_KEY:
        return None

    messages = [{"role": "system", "content": system}]
    for msg in (history or []):
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": prompt})

    headers = {
        "Authorization": f"Bearer {GROK_API_KEY}",
        "Content-Type": "application/json",
    }

    for i, model in enumerate(GROK_MODELS):
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": 1024,
            "temperature": 0.7,
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(GROK_BASE, headers=headers, json=payload, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    body = await resp.text()
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        text = data["choices"][0]["message"]["content"].strip()
                        logger.info(f"[AI] Grok ({model}) OK")
                        return text
                    elif resp.status == 429:
                        wait = 2 ** i
                        logger.warning(f"[AI] Grok ({model}) 429 — waiting {wait}s")
                        await asyncio.sleep(wait)
                        continue
                    else:
                        logger.error(f"[AI] Grok ({model}) {resp.status}: {body[:300]}")
                        return None
        except asyncio.TimeoutError:
            logger.warning(f"[AI] Grok ({model}) timed out")
            continue
        except Exception as e:
            logger.error(f"[AI] Grok ({model}) {type(e).__name__}: {e}")
            return None

    logger.error("[AI] Grok: all models exhausted")
    return None


async def _ai_request(prompt: str, history: list = None, system: str = SYSTEM_PROMPT) -> str:
    """Try Gemini first, fall back to Grok. Passes conversation history to both."""
    if not GEMINI_API_KEY and not GROK_API_KEY:
        return "⚠️ No AI API keys configured. Set `GEMINI_API_KEY` and/or `GROK_API_KEY` in your `.env`."

    if GEMINI_API_KEY:
        result = await _gemini_request(prompt, history, system)
        if result:
            return result

    if GROK_API_KEY:
        result = await _grok_request(prompt, history, system)
        if result:
            return result

    return "⚠️ All AI providers are currently unavailable or rate-limited. Please wait a moment and try again."


# ─────────────────────────── WEBHOOK HELPER ─────────────────────────── #

async def _get_or_create_webhook(channel: discord.TextChannel) -> discord.Webhook | None:
    try:
        for wh in await channel.webhooks():
            if wh.name == WEBHOOK_NAME:
                return wh
        async with aiohttp.ClientSession() as session:
            async with session.get(WEBHOOK_AVATAR, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                avatar_bytes = await resp.read() if resp.status == 200 else None
        return await channel.create_webhook(name=WEBHOOK_NAME, avatar=avatar_bytes)
    except Exception as e:
        logger.error(f"[AI] Webhook error: {e}")
        return None


async def _send_webhook(channel: discord.TextChannel, content: str, reply_to: discord.Message = None) -> bool:
    wh = await _get_or_create_webhook(channel)
    if not wh:
        return False
    if len(content) > 2000:
        content = content[:1997] + "..."
    try:
        await wh.send(
            content=f"> {reply_to.author.mention}\n{content}" if reply_to else content,
            username=WEBHOOK_NAME,
            avatar_url=WEBHOOK_AVATAR,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        return True
    except Exception as e:
        logger.error(f"[AI] Webhook send error: {e}")
        return False


# ─────────────────────────── UI HELPER ─────────────────────────── #

def _ai_view(
    content: str,
    footer: str = "-#  AxioN AI  •  AxioN Development",
    thumbnail_url: str = None,
) -> LayoutView:
    section   = Section(
        TextDisplay(content),
        accessory=Thumbnail(
            media=discord.UnfurledMediaItem(url=thumbnail_url or BOT_AVATAR_URL),
            description="AxioN AI",
        ),
    )
    container = Container(section, Separator(), TextDisplay(footer))
    view      = LayoutView(timeout=None)
    view.add_item(container)
    return view


# ─────────────────────────── COG ─────────────────────────── #

class AI(commands.Cog):
    """AxioN AI — Gemini + Grok powered assistant."""

    def __init__(self, client):
        self.client = client
        self._locks: dict[int, asyncio.Lock] = {}
        asyncio.create_task(self._delayed_init())

    # ── internal ──────────────────────────────────────────────────────── #

    def _get_lock(self, channel_id: int) -> asyncio.Lock:
        if channel_id not in self._locks:
            self._locks[channel_id] = asyncio.Lock()
        return self._locks[channel_id]

    async def _delayed_init(self):
        await self.client.wait_until_ready()
        await self._create_tables()
        await self._load_settings()

    async def _create_tables(self):
        try:
            if not hasattr(self.client, "db") or self.client.db is None:
                os.makedirs("db", exist_ok=True)
                self.client.db = await aiosqlite.connect("db/ai_data.db")
                logger.info("[AI] Database connected.")

            await self.client.db.execute("""
                CREATE TABLE IF NOT EXISTS ai_channels (
                    guild_id   INTEGER PRIMARY KEY,
                    channel_id INTEGER NOT NULL
                )
            """)
            await self.client.db.execute("""
                CREATE TABLE IF NOT EXISTS conversation_memory (
                    user_id   INTEGER,
                    guild_id  INTEGER,
                    role      TEXT,
                    content   TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, guild_id, timestamp)
                )
            """)
            await self.client.db.execute("""
                CREATE TABLE IF NOT EXISTS user_personalities (
                    user_id    INTEGER,
                    guild_id   INTEGER,
                    personality TEXT,
                    updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, guild_id)
                )
            """)
            await self.client.db.commit()
        except Exception as e:
            logger.error(f"[AI] DB init error: {e}")

    async def _load_settings(self):
        """Load activated channels into memory."""
        self._active_channels: dict[int, int] = {}
        try:
            async with self.client.db.execute("SELECT guild_id, channel_id FROM ai_channels") as cur:
                async for row in cur:
                    self._active_channels[row[0]] = row[1]
        except Exception as e:
            logger.error(f"[AI] Load settings error: {e}")

    # ── conversation memory ────────────────────────────────────────────── #

    async def _store_message(self, user_id: int, guild_id: int, role: str, content: str):
        try:
            await self.client.db.execute(
                "INSERT INTO conversation_memory (user_id, guild_id, role, content, timestamp) VALUES (?, ?, ?, ?, ?)",
                (user_id, guild_id, role, content, datetime.now(timezone.utc)),
            )
            await self.client.db.commit()
        except Exception as e:
            logger.error(f"[AI] Store message error: {e}")

    async def _get_history(self, user_id: int, guild_id: int, limit: int = 20) -> list:
        try:
            async with self.client.db.execute(
                "SELECT role, content FROM conversation_memory WHERE user_id=? AND guild_id=? ORDER BY timestamp DESC LIMIT ?",
                (user_id, guild_id, limit),
            ) as cur:
                rows = await cur.fetchall()
            return [{"role": r, "content": c} for r, c in reversed(rows)]
        except Exception as e:
            logger.error(f"[AI] Get history error: {e}")
            return []

    async def _cleanup_old_memory(self):
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
            await self.client.db.execute(
                "DELETE FROM conversation_memory WHERE timestamp < ?", (cutoff,)
            )
            await self.client.db.commit()
        except Exception as e:
            logger.error(f"[AI] Cleanup error: {e}")

    async def _get_personality(self, user_id: int, guild_id: int) -> str:
        try:
            async with self.client.db.execute(
                "SELECT personality FROM user_personalities WHERE user_id=? AND guild_id=?",
                (user_id, guild_id),
            ) as cur:
                row = await cur.fetchone()
                return row[0] if row else ""
        except Exception as e:
            logger.error(f"[AI] Get personality error: {e}")
            return ""

    def _get_system(self, personality: str) -> str:
        return personality.strip() if personality.strip() else SYSTEM_PROMPT

    # ── channel db helpers ─────────────────────────────────────────────── #

    async def _activate_channel(self, guild_id: int, channel_id: int):
        await self.client.db.execute(
            "INSERT OR REPLACE INTO ai_channels (guild_id, channel_id) VALUES (?, ?)",
            (guild_id, channel_id),
        )
        await self.client.db.commit()
        self._active_channels[guild_id] = channel_id

    async def _deactivate_channel(self, guild_id: int):
        await self.client.db.execute("DELETE FROM ai_channels WHERE guild_id=?", (guild_id,))
        await self.client.db.commit()
        self._active_channels.pop(guild_id, None)

    def _get_ai_channel(self, guild_id: int) -> int | None:
        return self._active_channels.get(guild_id)

    # ── group ──────────────────────────────────────────────────────────── #

    @commands.group(name="ai", invoke_without_command=True)
    @blacklist_check()
    @ignore_check()
    async def ai(self, ctx: commands.Context):
        await ctx.send(view=_ai_view(
            "### <:Ai:1479698765265899582> AxioN AI\n\n"
            "> Here are the available AI commands:\n\n"
            "> `ai activate` — Activate AI in this channel\n"
            "> `ai deactivate` — Deactivate AI for this server\n"
            "> `ai config` — View AI configuration\n"
            "> `ai ask <prompt>` — Ask me anything\n"
            "> `ai fact [topic]` — Get a random interesting fact\n"
            "> `ai code <question>` — Get coding help\n"
            "> `ai summarize <text>` — Summarize any text\n"
            "> `ai analyze <text>` — Analyze mood & sentiment\n"
            "> `ai clear` — Clear your conversation history\n"
            "> `ai personality <text>` — Set a custom AI personality"
        ))

    # ── activate ───────────────────────────────────────────────────────── #

    @ai.command(name="activate", usage="ai activate", help="Activates AI in the current channel.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 5, commands.BucketType.guild)
    async def ai_activate(self, ctx: commands.Context):
        existing = self._get_ai_channel(ctx.guild.id)
        if existing:
            ch      = ctx.guild.get_channel(existing)
            mention = ch.mention if ch else f"<#{existing}>"
            if existing == ctx.channel.id:
                return await ctx.send(view=_ai_view(
                    f"### <:WarningIcon:1462106964153864254> Already Active\n\n"
                    f"> AI is already activated in {mention}."
                ))
            return await ctx.send(view=_ai_view(
                f"### <:WarningIcon:1462106964153864254> Already Configured\n\n"
                f"> AI is already active in {mention}.\n"
                f"> Use `ai deactivate` first to change the channel."
            ))

        await self._activate_channel(ctx.guild.id, ctx.channel.id)
        await ctx.send(view=_ai_view(
            f"### <:Tick:1496347086960988201> AI Activated\n\n"
            f"> AxioN AI has been activated in {ctx.channel.mention}.\n"
            f"> All messages here will be answered automatically via webhook.\n"
            f"> You can also use `ai ask`, `ai fact`, `ai code`, and more."
        ))

    # ── deactivate ─────────────────────────────────────────────────────── #

    @ai.command(name="deactivate", usage="ai deactivate", help="Deactivates AI for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(manage_guild=True)
    @commands.cooldown(1, 5, commands.BucketType.guild)
    async def ai_deactivate(self, ctx: commands.Context):
        if not self._get_ai_channel(ctx.guild.id):
            return await ctx.send(view=_ai_view(
                "### <:Cross:1499967153627988039> Not Active\n\n"
                "> AI is not activated on this server."
            ))
        await self._deactivate_channel(ctx.guild.id)
        await ctx.send(view=_ai_view(
            "### <:Tick:1496347086960988201> AI Deactivated\n\n"
            "> AxioN AI has been deactivated for this server."
        ))

    # ── config ─────────────────────────────────────────────────────────── #

    @ai.command(name="config", usage="ai config", help="Shows AI configuration for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def ai_config(self, ctx: commands.Context):
        channel_id = self._get_ai_channel(ctx.guild.id)
        if not channel_id:
            status  = "> <:Cross:1499967153627988039> **Status:** Inactive"
            channel = "> <:Cross:1499967153627988039> **Channel:** Not configured"
        else:
            ch      = ctx.guild.get_channel(channel_id)
            mention = ch.mention if ch else f"<#{channel_id}>"
            status  = "> <:Tick:1496347086960988201> **Status:** Active"
            channel = f"> <:link:1477228999376900116> **Channel:** {mention}"

        gemini_ok = "✅ Set" if GEMINI_API_KEY else "❌ Missing"
        grok_ok   = "✅ Set" if GROK_API_KEY   else "❌ Missing"

        await ctx.send(view=_ai_view(
            f"### <:image:1462328242517184532> AI Configuration\n"
            f"-# {ctx.guild.name}\n\n"
            f"{status}\n"
            f"{channel}\n"
            f"> <:41158_timer:1462270426418774066> **Gemini API:** {gemini_ok}\n"
            f"> <:41158_timer:1462270426418774066> **Grok API:** {grok_ok}\n"
            f"> <:user:1479698940277293329> **Owner:** {OWNER_INFO}"
        ))

    # ── ask ────────────────────────────────────────────────────────────── #

    @ai.command(name="ask", usage="ai ask <prompt>", help="Ask AxioN AI anything.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def ai_ask(self, ctx: commands.Context, *, prompt: str):
        user_id  = ctx.author.id
        guild_id = ctx.guild.id
        personality = await self._get_personality(user_id, guild_id)
        system      = self._get_system(personality)
        history     = await self._get_history(user_id, guild_id)

        async with ctx.typing():
            answer = await _ai_request(prompt, history, system)

        await self._store_message(user_id, guild_id, "user",      prompt)
        await self._store_message(user_id, guild_id, "assistant", answer)

        content = f"**Q:** {prompt[:200]}\n\n{answer}"
        if len(content) > 2000:
            content = content[:1997] + "..."

        sent = await _send_webhook(ctx.channel, content)
        if not sent:
            await ctx.send(view=_ai_view(
                f"### <:Ai:1479698765265899582> AxioN AI\n\n> **Q:** {prompt[:200]}\n\n{answer[:3600]}",
                footer=f"-#  Requested by {ctx.author.display_name}  •  AxioN AI",
                thumbnail_url=ctx.author.display_avatar.url,
            ))

    # ── fact ───────────────────────────────────────────────────────────── #

    @ai.command(name="fact", usage="ai fact [topic]", help="Get a random interesting fact from AxioN AI.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 8, commands.BucketType.user)
    async def ai_fact(self, ctx: commands.Context, *, topic: str = None):
        topics = ["science","history","space","ocean","animals","technology","mathematics","psychology","geography","nature"]
        chosen = topic.strip() if topic else random.choice(topics)

        async with ctx.typing():
            fact = await _ai_request(
                f"Give me one fascinating, surprising, and little-known fact about {chosen}. "
                "Keep it to 2-3 sentences. Start directly with the fact, no intro.",
            )

        content = f"💡 **Random Fact** *(Topic: {chosen.capitalize()})*\n\n{fact}"
        sent = await _send_webhook(ctx.channel, content)
        if not sent:
            await ctx.send(view=_ai_view(
                f"### 💡 Random Fact\n-# Topic: {chosen.capitalize()}\n\n> {fact}",
                footer=f"-#  Requested by {ctx.author.display_name}  •  AxioN AI",
            ))

    # ── code ───────────────────────────────────────────────────────────── #

    @ai.command(name="code", usage="ai code <question>", help="Get coding help from AxioN AI.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 8, commands.BucketType.user)
    async def ai_code(self, ctx: commands.Context, *, question: str):
        async with ctx.typing():
            answer = await _ai_request(
                f"You are an expert programmer. Answer the following coding question clearly and concisely. "
                f"Include code examples using markdown code blocks where relevant.\n\nQuestion: {question}",
            )

        content = f"**💻 Code Help — Q:** {question[:200]}\n\n{answer}"
        if len(content) > 2000:
            content = content[:1997] + "..."

        sent = await _send_webhook(ctx.channel, content)
        if not sent:
            await ctx.send(view=_ai_view(
                f"### <:image:1462328242517184532> Code Help\n\n> **Q:** {question[:200]}\n\n{answer[:3600]}",
                footer=f"-#  Requested by {ctx.author.display_name}  •  AxioN AI",
                thumbnail_url=ctx.author.display_avatar.url,
            ))

    # ── summarize ─────────────────────────────────────────────────────── #

    @ai.command(name="summarize", usage="ai summarize <text>", help="Summarize any text.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 8, commands.BucketType.user)
    async def ai_summarize(self, ctx: commands.Context, *, text: str = None):
        # Allow replying to a message as the source
        if not text and ctx.message.reference:
            try:
                ref = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                text = ref.content
            except Exception:
                pass

        if not text:
            return await ctx.send(view=_ai_view(
                "### <:WarningIcon:1462106964153864254> Missing Text\n\n"
                "> Please provide text to summarize, or reply to a message."
            ))

        async with ctx.typing():
            summary = await _ai_request(f"Summarize the following text clearly and concisely:\n\n{text}")

        content = f"**📝 Summary**\n\n{summary}"
        sent = await _send_webhook(ctx.channel, content)
        if not sent:
            await ctx.send(view=_ai_view(
                f"### 📝 Summary\n\n{summary[:3600]}",
                footer=f"-#  Requested by {ctx.author.display_name}  •  AxioN AI",
            ))

    # ── analyze ────────────────────────────────────────────────────────── #

    @ai.command(name="analyze", usage="ai analyze <text>", help="Analyze mood and sentiment of text.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 8, commands.BucketType.user)
    async def ai_analyze(self, ctx: commands.Context, *, text: str = None):
        if not text and ctx.message.reference:
            try:
                ref = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                text = ref.content
            except Exception:
                pass

        if not text:
            return await ctx.send(view=_ai_view(
                "### <:WarningIcon:1462106964153864254> Missing Text\n\n"
                "> Please provide text to analyze, or reply to a message."
            ))

        async with ctx.typing():
            analysis = await _ai_request(
                f"Analyze the mood and sentiment of this text. Provide the overall sentiment "
                f"(positive/negative/neutral), emotional tone, and a brief explanation:\n\n{text}"
            )

        content = f"**😊 Mood Analysis**\n\n{analysis}"
        sent = await _send_webhook(ctx.channel, content)
        if not sent:
            await ctx.send(view=_ai_view(
                f"### 😊 Mood Analysis\n\n{analysis[:3600]}",
                footer=f"-#  Requested by {ctx.author.display_name}  •  AxioN AI",
            ))

    # ── personality ───────────────────────────────────────────────────── #

    @ai.command(name="personality", usage="ai personality <text>", help="Set a custom AI personality for yourself.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    async def ai_personality(self, ctx: commands.Context, *, personality: str = None):
        user_id  = ctx.author.id
        guild_id = ctx.guild.id

        if not personality:
            current = await self._get_personality(user_id, guild_id)
            if current:
                return await ctx.send(view=_ai_view(
                    f"### 🎭 Your Current AI Personality\n\n> {current[:500]}"
                    + ("..." if len(current) > 500 else "")
                ))
            return await ctx.send(view=_ai_view(
                "### 🎭 AI Personality\n\n"
                "> You have no custom personality set.\n"
                "> Use `ai personality <description>` to set one.\n"
                "> **Example:** `ai personality You are a sarcastic but helpful assistant.`"
            ))

        try:
            await self.client.db.execute(
                "INSERT OR REPLACE INTO user_personalities (user_id, guild_id, personality, updated_at) VALUES (?, ?, ?, ?)",
                (user_id, guild_id, personality, datetime.now(timezone.utc)),
            )
            await self.client.db.commit()
            await ctx.send(view=_ai_view(
                f"### <:Tick:1496347086960988201> Personality Set\n\n"
                f"> Your AI personality has been updated.\n"
                f"> **Preview:** {personality[:300]}"
                + ("..." if len(personality) > 300 else "")
            ))
        except Exception as e:
            logger.error(f"[AI] Set personality error: {e}")
            await ctx.send(view=_ai_view(
                "### <:Cross:1499967153627988039> Error\n\n"
                f"> Failed to save personality: {e}"
            ))

    # ── clear ─────────────────────────────────────────────────────────── #

    @ai.command(name="clear", usage="ai clear", help="Clear your conversation history with AxioN AI.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def ai_clear(self, ctx: commands.Context):
        user_id  = ctx.author.id
        guild_id = ctx.guild.id
        try:
            await self.client.db.execute(
                "DELETE FROM conversation_memory WHERE user_id=? AND guild_id=?",
                (user_id, guild_id),
            )
            await self.client.db.commit()
            await ctx.send(view=_ai_view(
                "### <:Tick:1496347086960988201> History Cleared\n\n"
                "> Your conversation history has been cleared. AxioN AI will start fresh."
            ))
        except Exception as e:
            logger.error(f"[AI] Clear history error: {e}")
            await ctx.send(view=_ai_view(
                f"### <:Cross:1499967153627988039> Error\n\n> Failed to clear history: {e}"
            ))

    # ─────────────────────────── AUTO-RESPOND EVENT ─────────────────────── #

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        channel_id = self._get_ai_channel(message.guild.id)
        if not channel_id or message.channel.id != channel_id:
            return

        ctx = await self.client.get_context(message)
        if ctx.command is not None:
            return

        content = message.content.strip()
        if not content:
            return

        lock = self._get_lock(channel_id)
        if lock.locked():
            return

        async with lock:
            user_id  = message.author.id
            guild_id = message.guild.id

            await self._cleanup_old_memory()

            personality = await self._get_personality(user_id, guild_id)
            system      = self._get_system(personality)
            history     = await self._get_history(user_id, guild_id, limit=20)

            async with message.channel.typing():
                answer = await _ai_request(content, history, system)

            await self._store_message(user_id, guild_id, "user",      content)
            await self._store_message(user_id, guild_id, "assistant", answer)

            reply_text = answer if len(answer) <= 2000 else answer[:1997] + "..."
            sent = await _send_webhook(message.channel, reply_text, reply_to=message)
            if not sent:
                try:
                    await message.reply(reply_text, mention_author=False, allowed_mentions=discord.AllowedMentions.none())
                except Exception:
                    pass

    # ─────────────────────────── ERROR HANDLERS ─────────────────────────── #

    @ai_activate.error
    @ai_deactivate.error
    async def _perm_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(view=_ai_view(
                "### <:Cross:1499967153627988039> Missing Permissions\n\n"
                "> You need **Manage Server** permission to use this command."
            ))
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.send(view=_ai_view(
                f"### <:41158_timer:1462270426418774066> Cooldown\n\n"
                f"> Please wait `{error.retry_after:.1f}s` before using this command again."
            ), delete_after=5)

    @ai_ask.error
    @ai_code.error
    @ai_summarize.error
    @ai_analyze.error
    async def _arg_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.MissingRequiredArgument):
            examples = {
                "ask":       "What is the speed of light?",
                "code":      "How do I reverse a string in Python?",
                "summarize": "The quick brown fox...",
                "analyze":   "I am feeling very happy today!",
            }
            cmd     = ctx.command.name
            example = examples.get(cmd, "...")
            await ctx.send(view=_ai_view(
                f"### <:WarningIcon:1462106964153864254> Missing Argument\n\n"
                f"> Please provide a prompt.\n"
                f"> **Example:** `ai {cmd} {example}`"
            ))
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.send(view=_ai_view(
                f"### <:41158_timer:1462270426418774066> Cooldown\n\n"
                f"> Please wait `{error.retry_after:.1f}s` before using this command again."
            ), delete_after=5)


async def setup(client):
    await client.add_cog(AI(client))