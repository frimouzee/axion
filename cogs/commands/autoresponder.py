import discord
from discord.ext import commands
import aiosqlite
import os
from discord import ui
from utils.Tools import *

DB_PATH = "db/autoresponder.db"


# ── Shared ZEON-style help embed + button view ────────────────────────────────

class HelpView(discord.ui.View):
    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=120)
        self.ctx = ctx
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


# ── AutoResponder Cog ─────────────────────────────────────────────────────────

class AutoResponder(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self.initialize_db())

    async def initialize_db(self):
        if not os.path.exists(os.path.dirname(DB_PATH)):
            os.makedirs(os.path.dirname(DB_PATH))
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('''
                CREATE TABLE IF NOT EXISTS autoresponses (
                    guild_id INTEGER,
                    name TEXT,
                    message TEXT,
                    PRIMARY KEY (guild_id, name)
                )
            ''')
            await db.commit()

    # ── autoresponder (group) ─────────────────────────────────────────────────

    @commands.group(
        name="autoresponder", aliases=['ar'],
        help="Manage autoresponders in the server.",
        invoke_without_command=True
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def _ar(self, ctx):
        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="AutoResponder [3]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (
                    f"{p}autoresponder create <name> <message>",
                    "Create a new autoresponder trigger and response.",
                ),
                (
                    f"{p}autoresponder delete <name>",
                    "Delete an existing autoresponder by name.",
                ),
                (
                    f"{p}autoresponder config",
                    "Show all autoresponders configured in this server.",
                ),
            ],
        )

    # ── ar create ─────────────────────────────────────────────────────────────

    @_ar.command(name="create", help="Create a new autoresponder.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _create(self, ctx, name: str = None, *, message: str = None):
        if not name or not message:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="AutoResponder — Create [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (
                        f"{p}autoresponder create <name> <message>",
                        "Create a new autoresponder trigger and response.",
                    ),
                ],
            )

        async with aiosqlite.connect(DB_PATH) as db:
            try:
                await db.execute(
                    "INSERT INTO autoresponses (guild_id, name, message) VALUES (?, ?, ?)",
                    (ctx.guild.id, name.lower(), message)
                )
                await db.commit()

                view = ui.LayoutView()
                container = ui.Container(accent_color=None)
                container.add_item(ui.TextDisplay(f"# <:j_icons_Correct:1471896016881189008> Success"))
                container.add_item(ui.Separator())
                container.add_item(ui.TextDisplay(f"Created autoresponder for: **{name}**"))
                container.add_item(ui.Separator())
                container.add_item(ui.TextDisplay(f"**Executor:** {ctx.author.mention}"))
                view.add_item(container)
                await ctx.reply(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

            except aiosqlite.IntegrityError:
                view = ui.LayoutView()
                container = ui.Container(accent_color=None)
                container.add_item(ui.TextDisplay(f"# <:icons_Wrong:1471896015165722747> Error"))
                container.add_item(ui.Separator())
                container.add_item(ui.TextDisplay(f"An autoresponder with the name **{name}** already exists."))
                view.add_item(container)
                await ctx.reply(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── ar delete ─────────────────────────────────────────────────────────────

    @_ar.command(name="delete", aliases=['remove'], help="Delete an autoresponder.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _delete(self, ctx, *, name: str = None):
        if not name:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="AutoResponder — Delete [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (
                        f"{p}autoresponder delete <name>",
                        "Delete an existing autoresponder by name.",
                    ),
                ],
            )

        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(
                "DELETE FROM autoresponses WHERE guild_id = ? AND LOWER(name) = ?",
                (ctx.guild.id, name.lower())
            )
            await db.commit()

            if cursor.rowcount == 0:
                view = ui.LayoutView()
                container = ui.Container(accent_color=None)
                container.add_item(ui.TextDisplay(f"# <:icons_Wrong:1471896015165722747> Error"))
                container.add_item(ui.Separator())
                container.add_item(ui.TextDisplay(f"No autoresponder found with name: **{name}**"))
                view.add_item(container)
                return await ctx.reply(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay(f"# <:j_icons_Correct:1471896016881189008> Deleted"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"Successfully removed autoresponder: **{name}**"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"**Executor:** {ctx.author.mention}"))
        view.add_item(container)
        await ctx.reply(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── ar config ─────────────────────────────────────────────────────────────

    @_ar.command(name="config", aliases=['list'], help="Show all autoresponders.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def _config(self, ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT name FROM autoresponses WHERE guild_id = ?", (ctx.guild.id,)
            ) as cursor:
                autoresponses = await cursor.fetchall()

        if not autoresponses:
            view = ui.LayoutView()
            container = ui.Container(accent_color=None)
            container.add_item(ui.TextDisplay(f"# AutoResponders"))
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(f"There are no autoresponders configured in **{ctx.guild.name}**."))
            view.add_item(container)
            return await ctx.reply(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        ar_list = "\n".join([f"**{i}.** {name[0]}" for i, name in enumerate(autoresponses, 1)])

        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay(f"# AutoResponders in {ctx.guild.name}"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(ar_list))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"**Requested by:** {ctx.author.mention}"))
        view.add_item(container)
        await ctx.reply(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── Listener ──────────────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT message FROM autoresponses WHERE guild_id = ? AND LOWER(name) = ?",
                (message.guild.id, message.content.lower())
            ) as cursor:
                row = await cursor.fetchone()

        if row:
            await message.channel.send(row[0])


async def setup(bot):
    await bot.add_cog(AutoResponder(bot))