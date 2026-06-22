##################################
import discord
import aiohttp
import random
import os
import io
from discord.ext import commands
from discord.ui import LayoutView, Container, Section, TextDisplay, Separator, Thumbnail
from utils.Tools import *
from core import Cog, axion, Context
from utils.config import *
from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageOps

# ── Constants ──────────────────────────────────────────────────────────────────

RAPIDAPI_HOST = "truth-dare.p.rapidapi.com"
RAPIDAPI_KEY  = "1cd7c71534msh2544b357ec07ad8p18fa0bjsn1358eef1f8e9"

ACCENT    = 0x5865F2
DARK      = 0x1A1818
TRUTH_COL = 0x5865F2
DARE_COL  = 0xE74C3C

# ── Helpers ────────────────────────────────────────────────────────────────────

def RandomColor():
    return discord.Color.random()

def _lv(text: str, accent: int = DARK) -> LayoutView:
    v = LayoutView(timeout=None)
    v.add_item(Container(TextDisplay(text), accent_color=accent))
    return v

# ── Truth/Dare fetch ───────────────────────────────────────────────────────────

async def _fetch_truth() -> str:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get("https://api.truthordarebot.xyz/api/truth") as r:
                data = await r.json()
                return data.get("question", "Could not fetch a truth question.")
    except Exception:
        return "Could not fetch a truth question right now."

async def _fetch_dare() -> str:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get("https://api.truthordarebot.xyz/api/dare") as r:
                data = await r.json()
                return data.get("question", "Could not fetch a dare.")
    except Exception:
        return "Could not fetch a dare right now."

# ── Truth/Dare Result View (usable by everyone) ────────────────────────────────

def _build_td_view(kind: str, question: str, color: int) -> LayoutView:
    """Build a truth/dare result LayoutView — buttons usable by anyone."""

    truth_btn = discord.ui.Button(
        label="Truth",
        style=discord.ButtonStyle.primary,
        custom_id=f"td_truth_{random.randint(0, 9999999)}",
    )
    dare_btn = discord.ui.Button(
        label="Dare",
        style=discord.ButtonStyle.danger,
        custom_id=f"td_dare_{random.randint(0, 9999999)}",
    )

    lv = LayoutView(timeout=None)

    async def _truth_cb(interaction: discord.Interaction):
        await interaction.response.defer()
        q = await _fetch_truth()
        await interaction.followup.send(view=_build_td_view("TRUTH", q, TRUTH_COL))

    async def _dare_cb(interaction: discord.Interaction):
        await interaction.response.defer()
        q = await _fetch_dare()
        await interaction.followup.send(view=_build_td_view("DARE", q, DARE_COL))

    truth_btn.callback = _truth_cb
    dare_btn.callback  = _dare_cb

    lv.add_item(Container(
        TextDisplay(f"### {kind}\n\n> {question}"),
        Separator(),
        discord.ui.ActionRow(truth_btn, dare_btn),
        accent_color=color,
    ))
    return lv


# ── TOD Interactive View (for /tod command) ────────────────────────────────────

def _build_tod_picker() -> LayoutView:
    """Initial Truth or Dare picker — usable by anyone."""

    truth_btn = discord.ui.Button(
        label="Truth",
        style=discord.ButtonStyle.primary,
        custom_id=f"tod_truth_{random.randint(0, 9999999)}",
    )
    dare_btn = discord.ui.Button(
        label="Dare",
        style=discord.ButtonStyle.danger,
        custom_id=f"tod_dare_{random.randint(0, 9999999)}",
    )

    lv = LayoutView(timeout=None)

    async def _truth_cb(interaction: discord.Interaction):
        await interaction.response.defer()
        q = await _fetch_truth()
        await interaction.followup.send(view=_build_td_view("TRUTH", q, TRUTH_COL))

    async def _dare_cb(interaction: discord.Interaction):
        await interaction.response.defer()
        q = await _fetch_dare()
        await interaction.followup.send(view=_build_td_view("DARE", q, DARE_COL))

    truth_btn.callback = _truth_cb
    dare_btn.callback  = _dare_cb

    lv.add_item(Container(
        TextDisplay("### Truth or Dare\n\n> Pick your challenge — Truth or Dare?"),
        Separator(),
        discord.ui.ActionRow(truth_btn, dare_btn),
        accent_color=DARK,
    ))
    return lv


# ══════════════════════════════════════════════════════════════════════════════
# ── Fun Cog ───────────────────────────────────────────────────────────────────
# ══════════════════════════════════════════════════════════════════════════════

class Fun(commands.Cog):

    def __init__(self, bot):
        self.bot              = bot
        self.giphy_token      = 'y3KcqQTdiS0RYcpNJrWn8hFGglKqX4is'
        self.google_api_key   = 'AIzaSyA022fwm_TOQcYTg1N_ohqqIj_RUFUM9BY'
        self.search_engine_id = '2166875ec165a6c21'

    # ── image helpers ─────────────────────────────────────────────────

    async def download_avatar(self, url):
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.read()
                return Image.open(io.BytesIO(data)).convert("RGBA")

    def circle_avatar(self, avatar):
        mask = Image.new("L", avatar.size, 0)
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0) + avatar.size, fill=255)
        avatar = ImageOps.fit(avatar, mask.size, centering=(0.5, 0.5))
        avatar.putalpha(mask)
        return avatar

    async def add_role(self, *, role: int, member: discord.Member):
        if member.guild.me.guild_permissions.manage_roles:
            role_obj = discord.Object(id=int(role))
            await member.add_roles(role_obj, reason=f"{NAME} | Role Added")

    async def remove_role(self, *, role: int, member: discord.Member):
        if member.guild.me.guild_permissions.manage_roles:
            role_obj = discord.Object(id=int(role))
            await member.remove_roles(role_obj, reason=f"{NAME} | Role Removed")

    async def fetch_data(self, endpoint):
        async with aiohttp.ClientSession() as session:
            headers = {
                "X-RapidAPI-Host": RAPIDAPI_HOST,
                "X-RapidAPI-Key":  RAPIDAPI_KEY,
            }
            async with session.get(
                f"https://{RAPIDAPI_HOST}{endpoint}", headers=headers
            ) as response:
                if response.status == 200:
                    return await response.json()
                return None

    async def fetch_image(self, ctx, endpoint):
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://nekos.life/api/v2/img/{endpoint}"
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    return data["url"]
                else:
                    await ctx.send("Failed to fetch image.")
                    return None

    async def fetch_action_image(self, action):
        url = f"https://api.waifu.pics/sfw/{action}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get("url")
                return None

    # ── mydog ─────────────────────────────────────────────────────────

    @commands.command()
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def mydog(self, ctx, user: discord.User):
        processing = await ctx.reply(
            view=_lv("<a:80081loadinggif:1462075785006289050> Processing Image…")
        )
        try:
            base_image = Image.open("data/pictures/mydog.jpg").convert("RGBA")
            author_av  = await self.download_avatar(ctx.author.display_avatar.url)
            user_av    = await self.download_avatar(user.display_avatar.url)

            if author_av and user_av:
                author_av = self.circle_avatar(author_av.resize((230, 230)))
                user_av   = self.circle_avatar(user_av.resize((310, 310)))

                base_image.paste(author_av, (370, 0),  author_av)
                base_image.paste(user_av,   (0, 220),  user_av)

                buf = io.BytesIO()
                base_image.save(buf, "PNG")
                buf.seek(0)
                await ctx.reply(file=discord.File(fp=buf, filename="mydog.png"))
        except Exception as e:
            await ctx.send(view=_lv(f"### Error\n\n> `{e}`", 0xFF4444))
        finally:
            await processing.delete()

    # ── image search ──────────────────────────────────────────────────

    @commands.command(name="image", aliases=["img"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def image(self, ctx, *, search_query: str):
        if not ctx.channel.is_nsfw():
            return await ctx.reply(
                view=_lv(
                    "### <:Cross:1495980795276300399> NSFW Only\n\n"
                    "> This command can only be used in Age Restricted Channels.",
                    0xFF4444,
                )
            )
        async with aiohttp.ClientSession() as session:
            url = (
                f"https://www.googleapis.com/customsearch/v1"
                f"?key={self.google_api_key}&cx={self.search_engine_id}"
                f"&q={search_query}&searchType=image"
            )
            async with session.get(url) as response:
                data = await response.json()
                if "items" in data:
                    img_url = random.choice(data["items"])["link"]
                    lv = LayoutView(timeout=None)
                    lv.add_item(Container(
                        TextDisplay(f"### Result for `{search_query}`"),
                        discord.ui.MediaGallery(
                            discord.MediaGalleryItem(media=img_url)
                        ),
                        accent_color=ACCENT,
                    ))
                    await ctx.reply(view=lv)
                else:
                    await ctx.reply(view=_lv("### No images found.", 0xFF4444))

    # ── meter commands ────────────────────────────────────────────────

    def _meter_view(self, title: str, description: str, emoji: str) -> LayoutView:
        lv = LayoutView(timeout=None)
        lv.add_item(Container(
            TextDisplay(f"### {emoji} {title}\n\n> {description}"),
            accent_color=ACCENT,
        ))
        return lv

    @commands.command(name="howgay", aliases=["gay"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def howgay(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Gayness Detector",
            f"**{person}** is **{pct}%** Gay :rainbow:\n-# Requested by {ctx.author.name}",
            "🌈",
        ))

    @commands.command(name="lesbian", aliases=["lesbo"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def lesbian(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Lesbian Meter",
            f"**{person}** is **{pct}%** Lesbian\n-# Requested by {ctx.author.name}",
            "💜",
        ))

    @commands.command(name="chutiya", aliases=["chu"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def chutiya(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Chumtiyapa Meter",
            f"**LMAO {person} to {pct}% Chootiya Hai !** 😂\n-# Requested by {ctx.author.name}",
            "😂",
        ))

    @commands.command(name="tharki")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def tharki(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Tharkipan Meter",
            f"**Sala {person} to {pct}% Tharki Nikla** 😂\n-# Requested by {ctx.author.name}",
            "😏",
        ))

    @commands.command(name="cute")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def cute(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 150)
        await ctx.reply(view=self._meter_view(
            "Cuteness Meter",
            f"**{person} is {pct}% Cute** 🥰\n-# Requested by {ctx.author.name}",
            "🥰",
        ))

    @commands.command(name="intelligence", aliases=["iq"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def intelligence(self, ctx, *, person: str = None):
        person = person or ctx.author.display_name
        pct = random.randint(1, 200)
        await ctx.reply(view=self._meter_view(
            "IQ Test",
            f"**{person} has an IQ of {pct}** 🧠\n-# Requested by {ctx.author.name}",
            "🧠",
        ))

    # ── gif ───────────────────────────────────────────────────────────

    @commands.command(name="gif")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def gif(self, ctx, *, search_query: str):
        async with aiohttp.ClientSession() as session:
            url = (
                f"https://api.giphy.com/v1/gifs/search"
                f"?api_key={self.giphy_token}&q={search_query}&limit=10"
            )
            async with session.get(url) as response:
                data = await response.json()
                if "data" in data and len(data["data"]) > 0:
                    gif_url = random.choice(data["data"])["images"]["original"]["url"]
                    lv = LayoutView(timeout=None)
                    lv.add_item(Container(
                        TextDisplay(f"### GIF for `{search_query}`"),
                        discord.ui.MediaGallery(
                            discord.MediaGalleryItem(media=gif_url)
                        ),
                        accent_color=ACCENT,
                    ))
                    await ctx.reply(view=lv)
                else:
                    await ctx.reply(view=_lv("### No GIFs found.", 0xFF4444))

    # ── iplookup ──────────────────────────────────────────────────────

    @commands.command(name="iplookup", aliases=["ip"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def iplookup(self, ctx, *, ip):
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(f"http://ip-api.com/json/{ip}") as response:
                    data = await response.json()
                    if data.get("status") == "fail":
                        return await ctx.send(
                            view=_lv("### Failed\n\n> Could not retrieve IP data.", 0xFF4444)
                        )
                    lv = LayoutView(timeout=None)
                    lv.add_item(Container(
                        TextDisplay(
                            f"### IP Lookup — `{data.get('query')}`\n\n"
                            f"> **Location:** {data.get('city')}, {data.get('country')}\n"
                            f"> **ISP:** {data.get('isp')}\n"
                            f"> **Org:** {data.get('org')}\n"
                            f"> **Lat/Lon:** {data.get('lat')}, {data.get('lon')}\n"
                            f"> **Proxy/Hosting:** "
                            f"{data.get('proxy')}/{data.get('hosting')}\n\n"
                            f"-# Made by AxioN Development"
                        ),
                        accent_color=DARK,
                    ))
                    await ctx.reply(view=lv)
            except Exception as e:
                await ctx.send(view=_lv(f"### Error\n\n> `{e}`", 0xFF4444))

    # ── weather ───────────────────────────────────────────────────────

    @commands.command(name="weather")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def weather(self, ctx, *, city: str):
        api_key = "b81e2218c328686836ab6d9d31ce97d0"
        url     = f"http://api.openweathermap.org/data/2.5/weather?q={city}&APPID={api_key}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                data = await response.json()
                if data.get("cod") != "404":
                    temp_c = data["main"]["temp"] - 273.15
                    lv = LayoutView(timeout=None)
                    lv.add_item(Container(
                        TextDisplay(
                            f"### Weather in {city}\n\n"
                            f"> **Temperature:** {temp_c:.2f} °C\n"
                            f"> **Humidity:** {data['main']['humidity']}%\n\n"
                            f"-# Requested by {ctx.author}"
                        ),
                        accent_color=ACCENT,
                    ))
                    await ctx.reply(view=lv)
                else:
                    await ctx.reply(view=_lv("### City not found.", 0xFF4444))

    # ── fakeban ───────────────────────────────────────────────────────

    @commands.command(name="fakeban", aliases=["fban"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def fake_ban(self, ctx, user: discord.Member):
        lv = LayoutView(timeout=None)
        lv.add_item(Container(
            TextDisplay(
                f"### <:j_icons_Correct:1471896016881189008> Successfully Banned!\n\n"
                f"> {user.mention} has been successfully banned.\n\n"
                f"-# Banned by {ctx.author}"
            ),
            accent_color=DARK,
        ))
        await ctx.reply(view=lv)

    # ── 8ball ─────────────────────────────────────────────────────────

    @commands.command(name="8ball")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def eight_ball(self, ctx, *, question: str = None):
        if not question:
            return await ctx.reply(view=_lv("### Ask a question!", 0xFF4444))
        async with aiohttp.ClientSession() as session:
            async with session.get("https://nekos.life/api/v2/8ball") as r:
                data = await r.json()
                lv = LayoutView(timeout=None)
                items = [TextDisplay(f"### 8Ball\n\n> **Q:** {question}\n> **A:** {data['response']}")]
                if "url" in data:
                    items.append(discord.ui.MediaGallery(
                        discord.MediaGalleryItem(media=data["url"])
                    ))
                lv.add_item(Container(*items, accent_color=DARK))
                await ctx.reply(view=lv)

    # ── tod ───────────────────────────────────────────────────────────

    @commands.command(name="tod", aliases=["truthordare"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def tod(self, ctx):
        await ctx.reply(view=_build_tod_picker())

    # ── truth ─────────────────────────────────────────────────────────

    @commands.command(name="truth", aliases=["t"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def truth(self, ctx):
        question = await _fetch_truth()
        await ctx.reply(view=_build_td_view("TRUTH", question, TRUTH_COL))

    # ── dare ──────────────────────────────────────────────────────────

    @commands.command(name="dare", aliases=["d"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 3, commands.BucketType.user)
    async def dare(self, ctx):
        question = await _fetch_dare()
        await ctx.reply(view=_build_td_view("DARE", question, DARE_COL))

    # ── translate ─────────────────────────────────────────────────────

    @commands.command(name="translate", aliases=["tl"])
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    async def translate_command(self, ctx, *, message: str = None):
        if not message and ctx.message.reference:
            try:
                replied = await ctx.channel.fetch_message(
                    ctx.message.reference.message_id
                )
                message = replied.content
            except Exception:
                pass

        if not message:
            return await ctx.reply(
                view=_lv(
                    "### <:Cross:1495980795276300399> Nothing to translate\n\n"
                    "> Provide text after the command **or** reply to a message.",
                    0xFF4444,
                )
            )

        params = {"client": "gtx", "sl": "auto", "tl": "en", "dt": "t", "q": message}
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get(
                    "https://translate.googleapis.com/translate_a/single", params=params
                ) as r:
                    data = await r.json()
                    translated = data[0][0][0]
        except Exception as e:
            return await ctx.reply(
                view=_lv(f"### Translation failed\n\n> `{e}`", 0xFF4444)
            )

        lv = LayoutView(timeout=None)
        lv.add_item(Container(
            TextDisplay(
                f"### Translation\n\n"
                f"> **Original:**\n> {message[:400]}\n\n"
                f"> **English:**\n> {translated[:400]}"
            ),
            accent_color=ACCENT,
        ))
        await ctx.reply(view=lv)


async def setup(bot):
    await bot.add_cog(Fun(bot))