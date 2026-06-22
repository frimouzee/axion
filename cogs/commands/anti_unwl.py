import discord
from discord.ext import commands
import aiosqlite
from utils.Tools import *
from discord import ui


# ── Shared ZEON-style help embed + button view ────────────────────────────────

class HelpView(discord.ui.View):
    """
    ZEON-style pagination bar.
    Nav buttons are disabled (single-page). Trash deletes the message.
    Only the original invoker can interact.
    """

    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=120)
        self.ctx     = ctx
        self.message: discord.Message | None = None

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "Only the command invoker can use these buttons.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="<<", style=discord.ButtonStyle.secondary, disabled=True)
    async def first_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(label="<", style=discord.ButtonStyle.secondary, disabled=True)
    async def prev_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(emoji="🗑️", style=discord.ButtonStyle.secondary)
    async def delete_msg(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._guard(interaction):
            return
        await interaction.message.delete()

    @discord.ui.button(label=">", style=discord.ButtonStyle.secondary, disabled=True)
    async def next_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    @discord.ui.button(label=">>", style=discord.ButtonStyle.secondary, disabled=True)
    async def last_page(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(view=self)
        except Exception:
            pass


def _help_embed(
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    ctx: commands.Context,
    page: str = "Page 1/1",
) -> discord.Embed:
    embed = discord.Embed(title=title, color=discord.Color.from_str("#2b2d31"))
    embed.description = description
    for usage, desc in commands_info:
        embed.add_field(name=f"`{usage}`", value=f"> {desc}", inline=False)
    embed.set_footer(text=f"{page} | Requested by {ctx.author.display_name}")
    return embed


async def send_help(
    ctx: commands.Context,
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    page: str = "Page 1/1",
):
    embed        = _help_embed(title, description, commands_info, ctx, page)
    view         = HelpView(ctx)
    view.message = await ctx.send(embed=embed, view=view)


# ── Cog ───────────────────────────────────────────────────────────────────────

class Unwhitelist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self.initialize_db())

    async def initialize_db(self):
        self.db = await aiosqlite.connect('db/anti.db')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS antinuke (
                guild_id INTEGER PRIMARY KEY,
                status BOOLEAN
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS limit_settings (
                guild_id INTEGER,
                action_type TEXT,
                action_limit INTEGER,
                time_window INTEGER,
                PRIMARY KEY (guild_id, action_type)
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS extraowners (
                guild_id INTEGER,
                owner_id INTEGER,
                PRIMARY KEY (guild_id, owner_id)
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS whitelisted_users (
                guild_id INTEGER,
                user_id INTEGER,
                ban BOOLEAN DEFAULT 0,
                kick BOOLEAN DEFAULT 0,
                chdl BOOLEAN DEFAULT 0,
                chcr BOOLEAN DEFAULT 0,
                chup BOOLEAN DEFAULT 0,
                meneve BOOLEAN DEFAULT 0,
                rlcr BOOLEAN DEFAULT 0,
                rldl BOOLEAN DEFAULT 0,
                rlup BOOLEAN DEFAULT 0,
                mngweb BOOLEAN DEFAULT 0,
                prune BOOLEAN DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS trusted_users (
                guild_id INTEGER,
                user_id INTEGER,
                PRIMARY KEY (guild_id, user_id)
            )
        ''')
        await self.db.commit()

    async def setup_database(self):
        pass

    @commands.hybrid_command(
        name='unwhitelist',
        aliases=['unwl'],
        help="Unwhitelist a user from antinuke"
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def unwhitelist(self, ctx, member: discord.Member = None):

        # ── Guard: server too small ──────────────────────────────────────────
        if ctx.guild.member_count < 2:
            view = ui.LayoutView()
            container = ui.Container(accent_color=None)
            container.add_item(ui.TextDisplay("# Error"))
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(
                "<:CrossIcon:1462106958407663717> | Your Server Doesn't Meet My 30 Member Criteria"
            ))
            view.add_item(container)
            return await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        # ── Guard: permission checks ─────────────────────────────────────────
        async with self.db.execute(
            "SELECT owner_id FROM extraowners WHERE guild_id = ? AND owner_id = ?",
            (ctx.guild.id, ctx.author.id)
        ) as cursor:
            check = await cursor.fetchone()

        async with self.db.execute(
            "SELECT user_id FROM trusted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, ctx.author.id)
        ) as cursor:
            trusted = await cursor.fetchone()

        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?",
            (ctx.guild.id,)
        ) as cursor:
            antinuke = await cursor.fetchone()

        is_owner = ctx.author.id == ctx.guild.owner_id
        if not is_owner and not check and not trusted:
            view = ui.LayoutView()
            container = ui.Container(accent_color=None)
            container.add_item(ui.TextDisplay("# <:CrossIcon:1462106958407663717> | Access Denied"))
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(
                "Only Server Owner, Extra Owner, or Trusted Users can Run this Command!"
            ))
            view.add_item(container)
            return await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        if not antinuke or not antinuke[0]:
            view = ui.LayoutView()
            container = ui.Container(accent_color=None)
            container.add_item(ui.TextDisplay(
                f"# {ctx.guild.name} Security Settings <:icon_stagemoderator:1337295812102721577>"
            ))
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(
                "Ohh NO! looks like your server doesn't enabled security\n\n"
                "Current Status : <:not_disabled:1496836538980499618><:enabled1:1479699423603986563>\n\n"
                "To enable use `antinuke enable`"
            ))
            view.add_item(container)
            return await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        # ── No member supplied → ZEON-style help embed + buttons ─────────────
        if not member:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Unwhitelist [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (
                        f"{p}unwhitelist <@user / id>",
                        "Removes a user from the whitelist so that antinuke\n"
                        "> will take action on them if they trigger it.",
                    ),
                    (
                        f"{p}unwl <@user / id>",
                        "Alias for the command above.",
                    ),
                ],
            )

        # ── Check if actually whitelisted ────────────────────────────────────
        async with self.db.execute(
            "SELECT * FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id)
        ) as cursor:
            data = await cursor.fetchone()

        if not data:
            view = ui.LayoutView()
            container = ui.Container(accent_color=None)
            container.add_item(ui.TextDisplay("# Not Whitelisted"))
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(f"<@{member.id}> is not a whitelisted member."))
            view.add_item(container)
            return await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        # ── Remove from whitelist ────────────────────────────────────────────
        await self.db.execute(
            "DELETE FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id)
        )
        await self.db.commit()

        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay("# <:Tick:1496347086960988201> Success"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"User <@!{member.id}> has been removed from the whitelist."))
        view.add_item(container)
        await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)


async def setup(bot):
    await bot.add_cog(Unwhitelist(bot))