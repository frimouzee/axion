import discord
from discord.ext import commands
from discord import ui
import aiosqlite
import asyncio
from utils.Tools import *

# ── Constants ─────────────────────────────────────────────────────────────────

DEFAULT_LIMITS = {
    'ban': 3,
    'kick': 3,
    'channel_create': 2,
    'channel_delete': 1,
    'channel_update': 5,
    'role_create': 3,
    'role_delete': 2,
    'role_update': 5,
    'member_update': 5,
    'guild_update': 2,
    'webhook_create': 2,
    'webhook_delete': 2,
    'webhook_update': 3,
    'integration': 2,
    'prune': 1,
}

TIME_WINDOW = 60

# All selectable modules (key → display label)
ALL_MODULES: dict[str, str] = {
    'ban':            'Anti Ban',
    'kick':           'Anti Kick',
    'bot':            'Anti Bot',
    'channel_create': 'Anti Channel Create',
    'channel_delete': 'Anti Channel Delete',
    'channel_update': 'Anti Channel Update',
    'everyone':       'Anti Everyone/Here',
    'role_create':    'Anti Role Create',
    'role_delete':    'Anti Role Delete',
    'role_update':    'Anti Role Update',
    'member_update':  'Anti Member Update',
    'guild_update':   'Anti Guild Update',
    'integration':    'Anti Integration',
    'webhook_create': 'Anti Webhook Create',
    'webhook_delete': 'Anti Webhook Delete',
    'webhook_update': 'Anti Webhook Update',
    'prune':          'Anti Prune',
    'auto_recovery':  'Auto Recovery',
}

# Emoji pairs  (enabled_left + enabled_right)  /  (disabled_left + disabled_right)
EMO_EN_L  = "<:stolen_image_axion:1446455336570585278>"
EMO_EN_R  = "<:stolen_image_axion:1446455135214501911>"
EMO_DIS_L = "<:stolen_image_axion:1446454530005925980>"
EMO_DIS_R = "<:stolen_image_axion:1446454663682588824>"


def _module_line(key: str, enabled: bool) -> str:
    label = ALL_MODULES[key]
    if enabled:
        return f"{EMO_EN_L}{EMO_EN_R} **{label}**"
    return f"{EMO_DIS_L}{EMO_DIS_R} **{label}**"


def _modules_text(enabled_set: set[str]) -> str:
    return "\n".join(_module_line(k, k in enabled_set) for k in ALL_MODULES)


# ── HelpView ──────────────────────────────────────────────────────────────────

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


# ── Shared embed helper ───────────────────────────────────────────────────────

def _help_embed(
    title: str,
    description: str,
    commands_info: list[tuple[str, str]],
    ctx: commands.Context,
    page: str = "Page 1/1",
) -> discord.Embed:
    """
    Builds a ZEON-style help embed.

    Parameters
    ----------
    title         : e.g. "Antinuke [3]"
    description   : syntax hint line shown under the title
    commands_info : list of (command_usage, short_description) tuples
    ctx           : used only for the footer requester name
    page          : page indicator string
    """
    embed = discord.Embed(title=title, color=discord.Color.from_str("#2b2d31"))
    embed.description = description
    for usage, desc in commands_info:
        embed.add_field(
            name=f"`{usage}`",
            value=f"> {desc}",
            inline=False,
        )
    embed.set_footer(text=f"{page} | Requested by {ctx.author.display_name}")
    return embed


# ── Module-select View ────────────────────────────────────────────────────────

class ModuleSelectView(ui.LayoutView):
    """
    Shown after `antinuke enable`.
    Contains a multi-select dropdown; selecting/deselecting updates the embed live.
    A Confirm button finalises and saves to DB.
    """

    def __init__(self, cog: "Antinuke", ctx: commands.Context, all_enabled: bool = True):
        super().__init__(timeout=300)
        self.cog = cog
        self.ctx = ctx
        # Start with all modules enabled by default
        self.enabled_modules: set[str] = set(ALL_MODULES.keys()) if all_enabled else set()
        self._rebuild()

    def _rebuild(self) -> None:
        self.clear_items()

        # ── Preview container ──────────────────────────────────────────────
        preview = ui.Container(accent_color=0x0ba7ff)
        preview.add_item(ui.TextDisplay(f"# Security Settings For {self.ctx.guild.name}"))
        preview.add_item(ui.Separator())

        modules_text = f"<:iconSetting:1462107048044138679> **Modules**\n\n{_modules_text(self.enabled_modules)}"

        if self.cog.bot.user.avatar:
            sec = ui.Section(accessory=ui.Thumbnail(self.cog.bot.user.avatar.url))
            sec.add_item(ui.TextDisplay(modules_text))
            preview.add_item(sec)
        else:
            preview.add_item(ui.TextDisplay(modules_text))

        self.add_item(preview)

        # ── Control container ──────────────────────────────────────────────
        ctrl = ui.Container(accent_color=None)
        ctrl.add_item(ui.TextDisplay("**Select Modules to Enable**"))
        ctrl.add_item(ui.Separator())
        ctrl.add_item(ui.TextDisplay(
            f"-# Enabled: **{len(self.enabled_modules)} / {len(ALL_MODULES)}**  —  "
            "Toggle modules below, then press **Confirm**."
        ))
        ctrl.add_item(ui.Separator(visible=False))

        # Multi-select: all options, pre-selected = currently enabled
        options = [
            discord.SelectOption(
                label=ALL_MODULES[k],
                value=k,
                default=(k in self.enabled_modules),
            )
            for k in ALL_MODULES
        ]

        # Discord max 25 options per select
        sel1_opts = options[:25]
        sel1 = ui.Select(
            placeholder="Toggle modules (1 – 18)…",
            custom_id="module_sel_1",
            min_values=0,
            max_values=len(sel1_opts),
            options=sel1_opts,
        )
        sel1.callback = self._sel_callback
        ctrl.add_item(ui.ActionRow(sel1))

        # Buttons row
        confirm_btn = ui.Button(label="Confirm & Enable", style=discord.ButtonStyle.success,   custom_id="module_confirm")
        all_btn     = ui.Button(label="Select All",       style=discord.ButtonStyle.secondary, custom_id="module_all")
        none_btn    = ui.Button(label="Deselect All",     style=discord.ButtonStyle.secondary, custom_id="module_none")
        cancel_btn  = ui.Button(label="Cancel",           style=discord.ButtonStyle.danger,    custom_id="module_cancel")
        confirm_btn.callback = self._confirm_cb
        all_btn.callback     = self._all_cb
        none_btn.callback    = self._none_cb
        cancel_btn.callback  = self._cancel_cb
        ctrl.add_item(ui.ActionRow(confirm_btn, all_btn, none_btn, cancel_btn))
        self.add_item(ctrl)

    async def _guard(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message(
                "Only the command invoker can use these controls.",
                ephemeral=True,
            )
            return False
        return True

    async def _sel_callback(self, interaction: discord.Interaction):
        if not await self._guard(interaction):
            return
        selected = set(interaction.data.get("values", []))
        pool = set(ALL_MODULES.keys())
        self.enabled_modules = (self.enabled_modules - pool) | selected
        self._rebuild()
        await interaction.response.edit_message(view=self)

    async def _all_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction):
            return
        self.enabled_modules = set(ALL_MODULES.keys())
        self._rebuild()
        await interaction.response.edit_message(view=self)

    async def _none_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction):
            return
        self.enabled_modules = set()
        self._rebuild()
        await interaction.response.edit_message(view=self)

    async def _cancel_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction):
            return
        try:
            await interaction.message.delete()
        except Exception:
            pass
        await interaction.response.defer()

    async def _confirm_cb(self, interaction: discord.Interaction):
        if not await self._guard(interaction):
            return

        guild_id = self.ctx.guild.id
        await interaction.response.defer()

        # ── Create/position security role ──────────────────────────────────
        try:
            bot_top_role = self.ctx.guild.me.top_role
            target_pos   = max(bot_top_role.position - 1, 1)

            role = discord.utils.get(self.ctx.guild.roles, name="AxioN Prime Security")
            if role is None:
                role = await self.ctx.guild.create_role(
                    name="AxioN Prime Security",
                    color=0x0BA7FF,
                    permissions=discord.Permissions(administrator=True),
                    hoist=False,
                    mentionable=False,
                    reason="Antinuke setup — security role",
                )
            positions = {role: target_pos}
            await self.ctx.guild.edit_role_positions(positions=positions)
            await self.ctx.guild.me.add_roles(role)
        except discord.Forbidden:
            pass
        except Exception as e:
            print(f"[Antinuke] Role setup warning: {e}")

        # ── Save to DB ─────────────────────────────────────────────────────
        await self.cog.db.execute(
            "INSERT OR REPLACE INTO antinuke (guild_id, status) VALUES (?, ?)",
            (guild_id, True),
        )
        await self.cog.db.commit()
        await self.cog.enable_limit_settings(guild_id)

        await self.cog.db.execute(
            "DELETE FROM antinuke_modules WHERE guild_id = ?", (guild_id,)
        )
        for mod in self.enabled_modules:
            await self.cog.db.execute(
                "INSERT INTO antinuke_modules (guild_id, module) VALUES (?, ?)",
                (guild_id, mod),
            )
        await self.cog.db.commit()

        try:
            from cogs.antinuke.database_migration import migrate_whitelist_table
            await migrate_whitelist_table()
        except Exception:
            pass

        # ── Final confirmation view ────────────────────────────────────────
        done_view = ui.LayoutView(timeout=None)
        done_cont = ui.Container(accent_color=0x0BA7FF)
        done_cont.add_item(ui.TextDisplay(f"# Security Settings For {self.ctx.guild.name}"))
        done_cont.add_item(ui.Separator())
        done_cont.add_item(ui.TextDisplay(
            "**Tip:** For optimal functionality, ensure my role has **Administrator** "
            "permissions and is near the **top** of the roles list."
        ))
        done_cont.add_item(ui.Separator())

        modules_text = (
            f"<:iconSetting:1462107048044138679> **Modules Enabled**\n\n"
            f"{_modules_text(self.enabled_modules)}"
        )
        if self.cog.bot.user.avatar:
            sec = ui.Section(accessory=ui.Thumbnail(self.cog.bot.user.avatar.url))
            sec.add_item(ui.TextDisplay(modules_text))
            done_cont.add_item(sec)
        else:
            done_cont.add_item(ui.TextDisplay(modules_text))

        done_cont.add_item(ui.Separator())
        done_cont.add_item(ui.TextDisplay(
            "Successfully Enabled Antinuke for this server | Powered by AxioN Development"
        ))

        pun_btn = ui.Button(
            label="Show Punishment Types",
            style=discord.ButtonStyle.primary,
            custom_id="show_punishment",
        )
        done_cont.add_item(ui.ActionRow(pun_btn))
        done_view.add_item(done_cont)

        await interaction.edit_original_response(view=done_view)


# ── Main Cog ──────────────────────────────────────────────────────────────────

class Antinuke(commands.Cog):
    def __init__(self, bot):
        self.bot   = bot
        self.theme = 0x1A1818
        self.bot.loop.create_task(self.initialize_db())

    # ── DB setup ──────────────────────────────────────────────────────────

    async def initialize_db(self):
        self.db = await aiosqlite.connect("db/anti.db")
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS antinuke (
                guild_id INTEGER PRIMARY KEY,
                status   BOOLEAN
            )
        """)
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS limit_settings (
                guild_id     INTEGER,
                action_type  TEXT,
                action_limit INTEGER,
                time_window  INTEGER,
                PRIMARY KEY (guild_id, action_type)
            )
        """)
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS antinuke_modules (
                guild_id INTEGER,
                module   TEXT,
                PRIMARY KEY (guild_id, module)
            )
        """)
        await self.db.execute("""
            CREATE TABLE IF NOT EXISTS antinuke_log (
                guild_id   INTEGER PRIMARY KEY,
                channel_id INTEGER
            )
        """)
        await self.db.commit()

    async def enable_limit_settings(self, guild_id):
        try:
            for action, limit in DEFAULT_LIMITS.items():
                await self.db.execute(
                    "INSERT OR REPLACE INTO limit_settings "
                    "(guild_id, action_type, action_limit, time_window) VALUES (?, ?, ?, ?)",
                    (guild_id, action, limit, TIME_WINDOW),
                )
            await self.db.commit()
        except Exception as e:
            print(f"[Antinuke] Error enabling limit settings: {e}")

    async def disable_limit_settings(self, guild_id):
        try:
            await self.db.execute("DELETE FROM limit_settings WHERE guild_id = ?", (guild_id,))
            await self.db.commit()
        except Exception as e:
            print(f"[Antinuke] Error disabling limit settings: {e}")

    async def get_log_channel(self, guild_id: int) -> int | None:
        async with self.db.execute(
            "SELECT channel_id FROM antinuke_log WHERE guild_id = ?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        return row[0] if row else None

    async def send_log(
        self,
        guild: discord.Guild,
        action_type: str,
        attacker: discord.Member | discord.User | None,
        extra_fields: dict[str, str],
        reverted: bool,
        punishment: str,
    ):
        """Send a formatted antinuke log to the guild's log channel."""
        channel_id = await self.get_log_channel(guild.id)
        if not channel_id:
            return
        channel = guild.get_channel(channel_id)
        if channel is None:
            return

        lv   = ui.LayoutView(timeout=None)
        cont = ui.Container(accent_color=0x0BA7FF)
        cont.add_item(ui.TextDisplay(f"## {action_type}"))
        cont.add_item(ui.Separator())

        lines = []
        if attacker:
            lines.append(f"**Attacker:** {attacker.mention} ( {attacker.id} )")
        for field_name, field_val in extra_fields.items():
            lines.append(f"**{field_name}:** {field_val}")
        lines.append(f"**Reverted:** {'Yes' if reverted else 'No'}")
        lines.append(f"**Action:** {punishment}")

        cont.add_item(ui.TextDisplay("\n".join(lines)))
        lv.add_item(cont)

        try:
            await channel.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)
        except Exception as e:
            print(f"[Antinuke] Failed to send log: {e}")

    # ── Permission guard ──────────────────────────────────────────────────

    async def _is_authorized(self, ctx_or_interaction) -> bool:
        if isinstance(ctx_or_interaction, commands.Context):
            uid   = ctx_or_interaction.author.id
            guild = ctx_or_interaction.guild
        else:
            uid   = ctx_or_interaction.user.id
            guild = ctx_or_interaction.guild

        if uid == guild.owner_id:
            return True
        async with self.db.execute(
            "SELECT owner_id FROM extraowners WHERE guild_id = ? AND owner_id = ?",
            (guild.id, uid),
        ) as cur:
            return (await cur.fetchone()) is not None

    def _access_denied_view(self) -> ui.LayoutView:
        lv = ui.LayoutView()
        c  = ui.Container(accent_color=None)
        c.add_item(ui.TextDisplay("# <:CrossIcon:1462106958407663717> | Access Denied"))
        c.add_item(ui.Separator())
        c.add_item(ui.TextDisplay("Only Server Owner or Extra Owner can run this command!"))
        lv.add_item(c)
        return lv

    # ── antinuke (root) ───────────────────────────────────────────────────

    @commands.hybrid_group(
        name="antinuke",
        aliases=["antiwizz", "anti"],
        invoke_without_command=True,
        help="Enables/Disables Anti-Nuke Module in the server",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def antinuke(self, ctx: commands.Context):
        if not await self._is_authorized(ctx):
            return await ctx.send(
                view=self._access_denied_view(),
                flags=discord.MessageFlags.IS_COMPONENTS_V2,
            )

        p = ctx.clean_prefix
        embed = _help_embed(
            title="Antinuke [4]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (
                    f"{p}antinuke enable",
                    "Enable Antinuke and choose which modules to activate\n"
                    "> for this server.",
                ),
                (
                    f"{p}antinuke disable",
                    "Disable Antinuke and remove all server protection.",
                ),
                (
                    f"{p}antinuke logging [#channel]",
                    "Set or view the channel where antinuke events are logged.\n"
                    "> Omit the channel to see the current setting.",
                ),
                (
                    f"{p}antinuke logging disable",
                    "Stop logging antinuke events entirely.",
                ),
            ],
            ctx=ctx,
        )
        view         = HelpView(ctx)
        view.message = await ctx.send(embed=embed, view=view)

    # ── antinuke enable ───────────────────────────────────────────────────

    @antinuke.command(name="enable", help="Enable Antinuke for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.guild_only()
    async def antinuke_enable(self, ctx: commands.Context):
        if not await self._is_authorized(ctx):
            return await ctx.send(
                view=self._access_denied_view(),
                flags=discord.MessageFlags.IS_COMPONENTS_V2,
            )

        guild_id = ctx.guild.id
        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        is_activated = row[0] if row else False

        if is_activated:
            async with self.db.execute(
                "SELECT module FROM antinuke_modules WHERE guild_id = ?", (guild_id,)
            ) as cur:
                rows = await cur.fetchall()
            saved_modules = {r[0] for r in rows}
            all_enabled   = saved_modules >= set(ALL_MODULES.keys())

            if all_enabled:
                lv   = ui.LayoutView()
                cont = ui.Container(accent_color=None)
                cont.add_item(ui.TextDisplay(f"# Security Settings For {ctx.guild.name}"))
                cont.add_item(ui.Separator())
                info = (
                    f"Your server **already has Antinuke enabled.**\n\n"
                    f"Current Status: <:enabled1:1479699423603986563> Enabled\n"
                    f"To Disable use `antinuke disable`"
                )
                if self.bot.user.avatar:
                    sec = ui.Section(accessory=ui.Thumbnail(self.bot.user.avatar.url))
                    sec.add_item(ui.TextDisplay(info))
                    cont.add_item(sec)
                else:
                    cont.add_item(ui.TextDisplay(info))
                lv.add_item(cont)
                await ctx.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)
            else:
                sel_view = ModuleSelectView(self, ctx, all_enabled=False)
                sel_view.enabled_modules = saved_modules if saved_modules else set(ALL_MODULES.keys())
                sel_view._rebuild()
                await ctx.send(view=sel_view, flags=discord.MessageFlags.IS_COMPONENTS_V2)
            return

        if not ctx.guild.me.guild_permissions.administrator:
            lv   = ui.LayoutView()
            cont = ui.Container(accent_color=None)
            cont.add_item(ui.TextDisplay("# Antinuke Setup"))
            cont.add_item(ui.Separator())
            cont.add_item(ui.TextDisplay(
                "<:icon_danger:1373170993236803688> | Setup failed: "
                "Missing **Administrator** permission for the bot."
            ))
            lv.add_item(cont)
            return await ctx.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        sel_view = ModuleSelectView(self, ctx, all_enabled=True)
        await ctx.send(view=sel_view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── antinuke disable ──────────────────────────────────────────────────

    @antinuke.command(name="disable", help="Disable Antinuke for this server.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.guild_only()
    async def antinuke_disable(self, ctx: commands.Context):
        if not await self._is_authorized(ctx):
            return await ctx.send(
                view=self._access_denied_view(),
                flags=discord.MessageFlags.IS_COMPONENTS_V2,
            )

        guild_id = ctx.guild.id
        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        is_activated = row[0] if row else False

        if not is_activated:
            lv   = ui.LayoutView()
            cont = ui.Container(accent_color=None)
            cont.add_item(ui.TextDisplay(f"# Security Settings For {ctx.guild.name}"))
            cont.add_item(ui.Separator())
            info = (
                "Looks like your server hasn't enabled Antinuke.\n\n"
                "Current Status: <:not_disabled:1496836538980499618> Disabled\n\n"
                "To Enable use `antinuke enable`"
            )
            if self.bot.user.avatar:
                sec = ui.Section(accessory=ui.Thumbnail(self.bot.user.avatar.url))
                sec.add_item(ui.TextDisplay(info))
                cont.add_item(sec)
            else:
                cont.add_item(ui.TextDisplay(info))
            lv.add_item(cont)
            return await ctx.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        # Confirmation dialog
        lv   = ui.LayoutView()
        cont = ui.Container(accent_color=None)
        cont.add_item(ui.TextDisplay("# Disable Antinuke"))
        cont.add_item(ui.Separator())
        cont.add_item(ui.TextDisplay(
            "<:Warning:1479699750751174830> **Are you sure you want to disable Antinuke?**\n\n"
            "This will remove all protection from your server. "
            "Your server will be vulnerable to attacks."
        ))
        cont.add_item(ui.Separator())

        confirm_btn = ui.Button(label="Confirm Disable", style=discord.ButtonStyle.danger,    custom_id="confirm_disable")
        cancel_btn  = ui.Button(label="Cancel",          style=discord.ButtonStyle.secondary, custom_id="cancel_disable")
        cont.add_item(ui.ActionRow(confirm_btn, cancel_btn))
        lv.add_item(cont)
        await ctx.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── antinuke logging ──────────────────────────────────────────────────

    @antinuke.command(
        name="logging",
        aliases=["log", "logs"],
        help="Set a channel for antinuke action logs.",
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 4, commands.BucketType.user)
    @commands.guild_only()
    async def antinuke_logging(
        self,
        ctx: commands.Context,
        channel: discord.TextChannel = None,
    ):
        if not await self._is_authorized(ctx):
            return await ctx.send(
                view=self._access_denied_view(),
                flags=discord.MessageFlags.IS_COMPONENTS_V2,
            )

        guild_id = ctx.guild.id

        # ── No argument → ZEON-style help embed showing current channel ───
        if channel is None:
            ch_id = await self.get_log_channel(guild_id)
            p     = ctx.clean_prefix

            if ch_id:
                commands_info = [
                    (f"{p}antinuke logging #channel", "Change the log channel to a different one."),
                    (f"{p}antinuke logging disable",  "Stop logging antinuke events entirely."),
                ]
                description = f"Currently logging to <#{ch_id}>"
            else:
                commands_info = [
                    (f"{p}antinuke logging #channel", "Set a text channel to receive antinuke logs."),
                ]
                description = "No log channel is currently set."

            embed        = _help_embed(
                title="Antinuke Logging [2]",
                description=description,
                commands_info=commands_info,
                ctx=ctx,
            )
            view         = HelpView(ctx)
            view.message = await ctx.send(embed=embed, view=view)
            return

        # ── Disable logging via string keyword ────────────────────────────
        if isinstance(channel, str) and channel.lower() in ("disable", "off", "none", "remove"):
            await self.db.execute(
                "DELETE FROM antinuke_log WHERE guild_id = ?", (guild_id,)
            )
            await self.db.commit()
            lv   = ui.LayoutView()
            cont = ui.Container(accent_color=None)
            cont.add_item(ui.TextDisplay("# Antinuke Logging"))
            cont.add_item(ui.Separator())
            cont.add_item(ui.TextDisplay("✅ Antinuke logging has been **disabled**."))
            lv.add_item(cont)
            return await ctx.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        # ── Invalid channel type ──────────────────────────────────────────
        if not isinstance(channel, discord.TextChannel):
            lv   = ui.LayoutView()
            cont = ui.Container(accent_color=None)
            cont.add_item(ui.TextDisplay("# Antinuke Logging"))
            cont.add_item(ui.Separator())
            cont.add_item(ui.TextDisplay(
                "<:icon_danger:1373170993236803688> Invalid channel. "
                "Please mention a text channel or provide its ID."
            ))
            lv.add_item(cont)
            return await ctx.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        # ── Missing permissions in target channel ─────────────────────────
        perms = channel.permissions_for(ctx.guild.me)
        if not perms.send_messages or not perms.view_channel:
            lv   = ui.LayoutView()
            cont = ui.Container(accent_color=None)
            cont.add_item(ui.TextDisplay("# Antinuke Logging"))
            cont.add_item(ui.Separator())
            cont.add_item(ui.TextDisplay(
                f"<:icon_danger:1373170993236803688> I don't have permission to send "
                f"messages in {channel.mention}. Please fix my permissions first."
            ))
            lv.add_item(cont)
            return await ctx.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        # ── Save and confirm ──────────────────────────────────────────────
        await self.db.execute(
            "INSERT OR REPLACE INTO antinuke_log (guild_id, channel_id) VALUES (?, ?)",
            (guild_id, channel.id),
        )
        await self.db.commit()

        lv   = ui.LayoutView()
        cont = ui.Container(accent_color=0x0BA7FF)
        cont.add_item(ui.TextDisplay("# Antinuke Logging"))
        cont.add_item(ui.Separator())
        cont.add_item(ui.TextDisplay(
            f"✅ Antinuke log channel set to {channel.mention}\n\n"
            "-# All future antinuke actions will be logged there."
        ))
        lv.add_item(cont)
        await ctx.send(view=lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)

        # Test message in the target channel
        test_lv   = ui.LayoutView(timeout=None)
        test_cont = ui.Container(accent_color=0x0BA7FF)
        test_cont.add_item(ui.TextDisplay("## Antinuke Logging Enabled"))
        test_cont.add_item(ui.Separator())
        test_cont.add_item(ui.TextDisplay(
            f"This channel has been set as the antinuke log channel for **{ctx.guild.name}**.\n"
            f"Set by: {ctx.author.mention} ( {ctx.author.id} )"
        ))
        test_lv.add_item(test_cont)
        try:
            await channel.send(view=test_lv, flags=discord.MessageFlags.IS_COMPONENTS_V2)
        except Exception:
            pass

    # ── Interaction handler ───────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        cid = interaction.data.get("custom_id") if interaction.data else None
        if cid is None:
            return

        # ── Show punishment types ─────────────────────────────────────────
        if cid == "show_punishment":
            lv   = ui.LayoutView()
            cont = ui.Container(accent_color=None)
            cont.add_item(ui.TextDisplay(
                "# Punishment Types for Unwhitelisted Admins/Mods"
            ))
            cont.add_item(ui.Separator())
            cont.add_item(ui.TextDisplay(
                "**Anti Ban:** Ban\n"
                "**Anti Kick:** Ban\n"
                "**Anti Bot:** Ban the bot inviter\n"
                "**Anti Channel Create/Delete/Update:** Ban\n"
                "**Anti Everyone/Here:** Remove message & 1-hour timeout\n"
                "**Anti Role Create/Delete/Update:** Ban\n"
                "**Anti Member Update:** Ban\n"
                "**Anti Guild Update:** Ban\n"
                "**Anti Integration:** Ban\n"
                "**Anti Webhook Create/Delete/Update:** Ban\n"
                "**Anti Prune:** Ban\n"
                "**Auto Recovery:** Automatically recover damaged channels, roles & settings\n\n"
                "-# In the case of member updates, action is taken only if the role contains "
                "dangerous permissions such as Ban Members, Administrator, Manage Guild, "
                "Manage Channels, Manage Roles, Manage Webhooks, or Mention Everyone."
            ))
            cont.add_item(ui.Separator())
            cont.add_item(ui.TextDisplay(
                "-# These punishment types are fixed and assigned as required "
                "to ensure guild security/protection."
            ))
            lv.add_item(cont)
            await interaction.response.send_message(
                view=lv,
                ephemeral=True,
                flags=discord.MessageFlags.IS_COMPONENTS_V2,
            )

        # ── Confirm disable ───────────────────────────────────────────────
        elif cid == "confirm_disable":
            await interaction.response.defer()
            if not await self._is_authorized(interaction):
                return

            guild_id = interaction.guild.id
            try:
                await self.db.execute("DELETE FROM antinuke WHERE guild_id = ?", (guild_id,))
                await self.db.execute("DELETE FROM antinuke_modules WHERE guild_id = ?", (guild_id,))
                await self.db.commit()
                await self.disable_limit_settings(guild_id)

                try:
                    sec_role = discord.utils.get(
                        interaction.guild.roles, name="AxioN Prime Security"
                    )
                    if sec_role:
                        await sec_role.delete(reason="Antinuke disabled")
                except Exception as e:
                    print(f"[Antinuke] Error deleting security role: {e}")

                lv   = ui.LayoutView()
                cont = ui.Container(accent_color=None)
                cont.add_item(ui.TextDisplay(f"# Security Settings For {interaction.guild.name}"))
                cont.add_item(ui.Separator())
                info = (
                    "Successfully disabled Antinuke for this server.\n\n"
                    "Current Status: <:not_disabled:1496836538980499618> Disabled\n\n"
                    "To Enable use `antinuke enable`"
                )
                if self.bot.user.avatar:
                    sec = ui.Section(accessory=ui.Thumbnail(self.bot.user.avatar.url))
                    sec.add_item(ui.TextDisplay(info))
                    cont.add_item(sec)
                else:
                    cont.add_item(ui.TextDisplay(info))
                lv.add_item(cont)
                await interaction.edit_original_response(view=lv)

            except Exception as e:
                await interaction.followup.send(
                    f"Error disabling Antinuke: `{e}`", ephemeral=True
                )

        # ── Cancel disable ────────────────────────────────────────────────
        elif cid == "cancel_disable":
            await interaction.response.defer()
            if not await self._is_authorized(interaction):
                return

            lv   = ui.LayoutView()
            cont = ui.Container(accent_color=None)
            cont.add_item(ui.TextDisplay("# Antinuke Disable Cancelled"))
            cont.add_item(ui.Separator())
            cont.add_item(ui.TextDisplay(
                "Antinuke disable has been cancelled. Your server remains protected."
            ))
            lv.add_item(cont)
            await interaction.edit_original_response(view=lv)


async def setup(bot):
    await bot.add_cog(Antinuke(bot))