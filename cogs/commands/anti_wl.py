import discord
from discord.ext import commands
from discord import ui
import aiosqlite
from utils.Tools import *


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


# ── WhitelistLayoutView ───────────────────────────────────────────────────────

class WhitelistLayoutView(ui.LayoutView):
    def __init__(self, cog, ctx, member):
        super().__init__(timeout=300.0)
        self.cog = cog
        self.ctx = ctx
        self.member = member
        self.selected_permissions = set()

        self.container = ui.Container(accent_color=None)

        self.options = [
            discord.SelectOption(label="Ban",            description="Whitelist a member with ban permission",            value="ban"),
            discord.SelectOption(label="Kick",           description="Whitelist a member with kick permission",           value="kick"),
            discord.SelectOption(label="Prune",          description="Whitelist a member with prune permission",          value="prune"),
            discord.SelectOption(label="Bot Add",        description="Whitelist a member with bot add permission",        value="botadd"),
            discord.SelectOption(label="Server Update",  description="Whitelist a member with server update permission",  value="serverup"),
            discord.SelectOption(label="Member Update",  description="Whitelist a member with member update permission",  value="memup"),
            discord.SelectOption(label="Channel Create", description="Whitelist a member with channel create permission", value="chcr"),
            discord.SelectOption(label="Channel Delete", description="Whitelist a member with channel delete permission", value="chdl"),
            discord.SelectOption(label="Channel Update", description="Whitelist a member with channel update permission", value="chup"),
            discord.SelectOption(label="Role Create",    description="Whitelist a member with role create permission",    value="rlcr"),
            discord.SelectOption(label="Role Update",    description="Whitelist a member with role update permission",    value="rlup"),
            discord.SelectOption(label="Role Delete",    description="Whitelist a member with role delete permission",    value="rldl"),
            discord.SelectOption(label="Mention Everyone", description="Whitelist a member with mention everyone permission", value="meneve"),
            discord.SelectOption(label="Manage Webhook", description="Whitelist a member with manage webhook permission", value="mngweb"),
        ]

        self.all_permissions = [
            'ban', 'kick', 'prune', 'botadd', 'serverup', 'memup',
            'chcr', 'chdl', 'chup', 'rlcr', 'rlup', 'rldl', 'meneve', 'mngweb',
        ]

        self.fields = {
            'ban':     'Ban',     'kick':    'Kick',          'prune':   'Prune',
            'botadd':  'Bot Add', 'serverup':'Server Update', 'memup':   'Member Update',
            'chcr':    'Channel Create', 'chdl': 'Channel Delete', 'chup': 'Channel Update',
            'rlcr':    'Role Create',    'rldl': 'Role Delete',    'rlup': 'Role Update',
            'meneve':  'Mention Everyone', 'mngweb': 'Manage Webhooks',
        }

        self._build_ui()

    def _get_permissions_text(self):
        lines = []
        for key, name in self.fields.items():
            emoji = "<:Tick:1496347086960988201>" if key in self.selected_permissions else "<:Cross:1499967153627988039>"
            lines.append(f"{emoji} : **{name}**")
        return "\n".join(lines)

    def _build_ui(self):
        self.container.clear_items()

        self.container.add_item(ui.TextDisplay(f"# {self.ctx.guild.name}"))
        self.container.add_item(ui.Separator())

        permissions_text = self._get_permissions_text()
        if self.cog.bot.user.avatar:
            self.container.add_item(ui.Section(
                ui.TextDisplay(permissions_text),
                accessory=ui.Thumbnail(self.cog.bot.user.avatar.url)
            ))
        else:
            self.container.add_item(ui.TextDisplay(permissions_text))

        self.container.add_item(ui.Separator())
        self.container.add_item(ui.TextDisplay(
            f"**Executor:** {self.ctx.author.mention}\n**Target:** {self.member.mention}"
        ))
        self.container.add_item(ui.Separator())
        self.container.add_item(ui.TextDisplay("Developed by AxioN Development"))
        self.container.add_item(ui.Separator())

        select_row = ui.ActionRow(
            ui.Select(
                placeholder="Choose Your Options",
                min_values=1,
                max_values=len(self.options),
                options=self.options,
                custom_id="wl"
            )
        )
        select_row.children[0].callback = self.select_callback
        self.container.add_item(select_row)

        button_row = ui.ActionRow(
            ui.Button(label="Whitelist From All", style=discord.ButtonStyle.primary,  custom_id="whitelist_all", emoji="<:Tick:1496347086960988201>"),
            ui.Button(label="Remove From All",    style=discord.ButtonStyle.danger,   custom_id="remove_all",    emoji="<:Cross:1499967153627988039>"),
            ui.Button(label="Confirm",            style=discord.ButtonStyle.success,  custom_id="confirm_wl",    emoji="<:Tick:1477105543180193935>"),
        )
        button_row.children[0].callback = self.whitelist_all_callback
        button_row.children[1].callback = self.remove_all_callback
        button_row.children[2].callback = self.confirm_callback
        self.container.add_item(button_row)

        if not self._items_added:
            self.add_item(self.container)

    @property
    def _items_added(self):
        return self.container in self.children

    def _rebuild_ui(self):
        if self.container in self.children:
            self.remove_item(self.container)
        self._build_ui()
        if self.container not in self.children:
            self.add_item(self.container)

    async def select_callback(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("You cannot interact with this.", ephemeral=True)
        for value in interaction.data.get('values', []):
            if value in self.selected_permissions:
                self.selected_permissions.discard(value)
            else:
                self.selected_permissions.add(value)
        self._rebuild_ui()
        if not interaction.response.is_done():
            await interaction.response.edit_message(view=self)
        else:
            await interaction.edit_original_response(view=self)

    async def whitelist_all_callback(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("You cannot interact with this.", ephemeral=True)
        self.selected_permissions = set(self.all_permissions)
        self._rebuild_ui()
        if not interaction.response.is_done():
            await interaction.response.edit_message(view=self)
        else:
            await interaction.edit_original_response(view=self)

    async def remove_all_callback(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("You cannot interact with this.", ephemeral=True)
        self.selected_permissions = set()
        self._rebuild_ui()
        if not interaction.response.is_done():
            await interaction.response.edit_message(view=self)
        else:
            await interaction.edit_original_response(view=self)

    async def confirm_callback(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("You cannot interact with this.", ephemeral=True)
        if not self.selected_permissions:
            return await interaction.response.send_message(
                "Please select at least one permission before confirming.", ephemeral=True
            )

        reset_sets = ", ".join([f"{perm} = 0" for perm in self.all_permissions])
        await self.cog.db.execute(
            f"UPDATE whitelisted_users SET {reset_sets} WHERE guild_id = ? AND user_id = ?",
            (self.ctx.guild.id, self.member.id)
        )
        for perm in self.selected_permissions:
            await self.cog.db.execute(
                f"UPDATE whitelisted_users SET {perm} = ? WHERE guild_id = ? AND user_id = ?",
                (True, self.ctx.guild.id, self.member.id)
            )
        await self.cog.db.commit()

        self.container.clear_items()
        granted = ", ".join(f"**{self.fields[p]}**" for p in self.selected_permissions if p in self.fields)

        self.container.add_item(ui.TextDisplay(f"# {self.ctx.guild.name}"))
        self.container.add_item(ui.Separator())
        success_text = (
            f"<:Tick:1496347086960988201> Successfully whitelisted {self.member.mention}!\n\n"
            f"**Granted Permissions:**\n{granted if granted else 'None'}"
        )
        if self.cog.bot.user.avatar:
            self.container.add_item(ui.Section(
                ui.TextDisplay(success_text),
                accessory=ui.Thumbnail(self.cog.bot.user.avatar.url)
            ))
        else:
            self.container.add_item(ui.TextDisplay(success_text))

        self.container.add_item(ui.Separator())
        self.container.add_item(ui.TextDisplay(
            f"**Executor:** {self.ctx.author.mention}\n**Target:** {self.member.mention}"
        ))
        self.container.add_item(ui.Separator())
        self.container.add_item(ui.TextDisplay("Developed by AxioN Development"))
        self.stop()

        if not interaction.response.is_done():
            await interaction.response.edit_message(view=self)
        else:
            await interaction.edit_original_response(view=self)


# ── Cog ───────────────────────────────────────────────────────────────────────

class Whitelist(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self.initialize_db())

    async def initialize_db(self):
        self.db = await aiosqlite.connect('db/anti.db')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS whitelisted_users (
                guild_id INTEGER,
                user_id INTEGER,
                ban BOOLEAN DEFAULT FALSE,
                kick BOOLEAN DEFAULT FALSE,
                prune BOOLEAN DEFAULT FALSE,
                botadd BOOLEAN DEFAULT FALSE,
                serverup BOOLEAN DEFAULT FALSE,
                memup BOOLEAN DEFAULT FALSE,
                chcr BOOLEAN DEFAULT FALSE,
                chdl BOOLEAN DEFAULT FALSE,
                chup BOOLEAN DEFAULT FALSE,
                rlcr BOOLEAN DEFAULT FALSE,
                rlup BOOLEAN DEFAULT FALSE,
                rldl BOOLEAN DEFAULT FALSE,
                meneve BOOLEAN DEFAULT FALSE,
                mngweb BOOLEAN DEFAULT FALSE,
                mngstemo BOOLEAN DEFAULT FALSE,
                PRIMARY KEY (guild_id, user_id)
            )
        ''')
        await self.db.execute('''
            CREATE TABLE IF NOT EXISTS whitelisted_roles (
                guild_id INTEGER,
                role_id INTEGER,
                PRIMARY KEY (guild_id, role_id)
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

    # ── Guard helpers ─────────────────────────────────────────────────────────

    async def _send_cv2_error(self, ctx, title: str, body: str):
        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay(f"# {title}"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(body))
        view.add_item(container)
        await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    async def _check_member_count(self, ctx) -> bool:
        if ctx.guild.member_count < 2:
            await self._send_cv2_error(
                ctx, "Error",
                "<:CrossIcon:1462106958407663717> | Your Server Doesn't Meet My 30 Member Criteria"
            )
            return True
        return False

    async def _check_antinuke_enabled(self, ctx) -> bool:
        async with self.db.execute(
            "SELECT status FROM antinuke WHERE guild_id = ?", (ctx.guild.id,)
        ) as cursor:
            antinuke = await cursor.fetchone()
        if not antinuke or not antinuke[0]:
            await self._send_cv2_error(
                ctx,
                f"{ctx.guild.name} Security Settings <:icon_stagemoderator:1337295812102721577>",
                (
                    f"Ohh NO! looks like your server doesn't enabled security\n\n"
                    f"Current Status : <:not_disabled:1496836538980499618><:enabled1:1479699423603986563>\n\n"
                    f"To enable use `{ctx.prefix}antinuke enable`"
                )
            )
            return True
        return False

    async def _check_owner_or_extra(self, ctx) -> bool:
        async with self.db.execute(
            "SELECT owner_id FROM extraowners WHERE guild_id = ? AND owner_id = ?",
            (ctx.guild.id, ctx.author.id)
        ) as cursor:
            check = await cursor.fetchone()
        if ctx.author.id != ctx.guild.owner_id and not check:
            await self._send_cv2_error(
                ctx,
                "<:CrossIcon:1462106958407663717> | Access Denied",
                "Only Server Owner or Extra Owner can Run this Command!"
            )
            return True
        return False

    async def _check_owner_extra_or_trusted(self, ctx) -> bool:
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
        if ctx.author.id != ctx.guild.owner_id and not check and not trusted:
            await self._send_cv2_error(
                ctx,
                "<:CrossIcon:1462106958407663717> Access Denied",
                "Only Server Owner, Extra Owner, or Trusted Users can Run this Command!"
            )
            return True
        return False

    # ── whitelist ─────────────────────────────────────────────────────────────

    @commands.hybrid_command(
        name='whitelist', aliases=['wl'],
        help="Whitelists a user from antinuke for a specific action."
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    async def whitelist(self, ctx, member: discord.Member = None):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_extra_or_trusted(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        if not member:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Whitelist [2]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (
                        f"{p}whitelist <@user / id>",
                        "Add a user to the antinuke whitelist and choose\n"
                        "> which actions they are permitted to perform.",
                    ),
                    (
                        f"{p}wl <@user / id>",
                        "Alias for the command above.",
                    ),
                ],
            )

        async with self.db.execute(
            "SELECT * FROM whitelisted_users WHERE guild_id = ? AND user_id = ?",
            (ctx.guild.id, member.id)
        ) as cursor:
            data = await cursor.fetchone()

        if data:
            return await self._send_cv2_error(
                ctx, "Already Whitelisted",
                f"{member.mention} is already a whitelisted member, **Unwhitelist** the user and try again."
            )

        await self.db.execute(
            "INSERT INTO whitelisted_users (guild_id, user_id) VALUES (?, ?)",
            (ctx.guild.id, member.id)
        )
        await self.db.commit()

        view = WhitelistLayoutView(self, ctx, member)
        await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── whitelisted ───────────────────────────────────────────────────────────

    @commands.hybrid_command(
        name='whitelisted', aliases=['wlist'],
        help="Shows the list of whitelisted users."
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def whitelisted(self, ctx):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT user_id FROM whitelisted_users WHERE guild_id = ?",
            (ctx.guild.id,)
        ) as cursor:
            data = await cursor.fetchall()

        if not data:
            return await self._send_cv2_error(ctx, "No Whitelisted Users", "No whitelisted users found.")

        whitelisted_users_str = ", ".join(
            user.mention
            for row in data
            if (user := self.bot.get_user(row[0]))
        )

        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay(f"# Whitelisted Users for {ctx.guild.name}"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(whitelisted_users_str or "No resolvable users."))
        view.add_item(container)
        await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── wlrole ────────────────────────────────────────────────────────────────

    @commands.hybrid_group(
        name="wlrole", invoke_without_command=True,
        help="Manage role whitelist for antinuke."
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def wlrole(self, ctx):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        p = ctx.clean_prefix
        await send_help(
            ctx,
            title="Whitelist Role [3]",
            description="`<..>` `<required>` | `[..]` `[optional]`",
            commands_info=[
                (f"{p}wlrole add <@role / id>",    "Add a role to the antinuke role whitelist."),
                (f"{p}wlrole remove <@role / id>",  "Remove a role from the antinuke role whitelist."),
                (f"{p}wlrole list",                 "Show all roles currently whitelisted for antinuke."),
            ],
        )

    # ── wlrole add ────────────────────────────────────────────────────────────

    @wlrole.command(name="add", help="Adds a role to the antinuke role whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def wlrole_add(self, ctx, role: discord.Role = None):
        if await self._check_member_count(ctx):
            return

        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Whitelist Role — Add [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}wlrole add <@role / id>", "Add a role to the antinuke role whitelist."),
                ],
            )

        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT role_id FROM whitelisted_roles WHERE guild_id = ? AND role_id = ?",
            (ctx.guild.id, role.id)
        ) as cursor:
            existing = await cursor.fetchone()

        if existing:
            return await self._send_cv2_error(ctx, "Already Whitelisted", f"{role.mention} is already whitelisted for antinuke.")

        await self.db.execute(
            "INSERT INTO whitelisted_roles (guild_id, role_id) VALUES (?, ?)",
            (ctx.guild.id, role.id)
        )
        await self.db.commit()

        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay("# <:Tick:1496347086960988201> Success"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"Role {role.mention} has been added to the antinuke whitelist."))
        view.add_item(container)
        await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── wlrole remove ─────────────────────────────────────────────────────────

    @wlrole.command(name="remove", aliases=["rm"], help="Removes a role from the antinuke role whitelist.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def wlrole_remove(self, ctx, role: discord.Role = None):
        if await self._check_member_count(ctx):
            return

        if not role:
            p = ctx.clean_prefix
            return await send_help(
                ctx,
                title="Whitelist Role — Remove [1]",
                description="`<..>` `<required>` | `[..]` `[optional]`",
                commands_info=[
                    (f"{p}wlrole remove <@role / id>", "Remove a role from the antinuke role whitelist."),
                ],
            )

        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT role_id FROM whitelisted_roles WHERE guild_id = ? AND role_id = ?",
            (ctx.guild.id, role.id)
        ) as cursor:
            existing = await cursor.fetchone()

        if not existing:
            return await self._send_cv2_error(ctx, "Not Whitelisted", f"{role.mention} is not in the antinuke role whitelist.")

        await self.db.execute(
            "DELETE FROM whitelisted_roles WHERE guild_id = ? AND role_id = ?",
            (ctx.guild.id, role.id)
        )
        await self.db.commit()

        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay("# <:Tick:1496347086960988201> Success"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"Role {role.mention} has been removed from the antinuke whitelist."))
        view.add_item(container)
        await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── wlrole list ───────────────────────────────────────────────────────────

    @wlrole.command(name="list", help="Shows whitelisted roles for antinuke.")
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def wlrole_list(self, ctx):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT role_id FROM whitelisted_roles WHERE guild_id = ?",
            (ctx.guild.id,)
        ) as cursor:
            data = await cursor.fetchall()

        if not data:
            return await self._send_cv2_error(ctx, "No Whitelisted Roles", "No roles are currently whitelisted for antinuke.")

        role_mentions = [
            (ctx.guild.get_role(row[0]).mention if ctx.guild.get_role(row[0]) else f"<@&{row[0]}>")
            for row in data
        ]

        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay(f"# Whitelisted Roles for {ctx.guild.name}"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(", ".join(role_mentions)))
        view.add_item(container)
        await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)

    # ── whitelistreset ────────────────────────────────────────────────────────

    @commands.hybrid_command(
        name="whitelistreset", aliases=['wlreset'],
        help="Resets the whitelisted users."
    )
    @blacklist_check()
    @ignore_check()
    @commands.cooldown(1, 10, commands.BucketType.user)
    @commands.max_concurrency(1, per=commands.BucketType.default, wait=False)
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def whitelistreset(self, ctx):
        if await self._check_member_count(ctx):
            return
        if await self._check_owner_or_extra(ctx):
            return
        if await self._check_antinuke_enabled(ctx):
            return

        async with self.db.execute(
            "SELECT user_id FROM whitelisted_users WHERE guild_id = ?",
            (ctx.guild.id,)
        ) as cursor:
            data = await cursor.fetchall()

        if not data:
            return await self._send_cv2_error(ctx, "No Whitelisted Users", "No whitelisted users found.")

        await self.db.execute("DELETE FROM whitelisted_users WHERE guild_id = ?", (ctx.guild.id,))
        await self.db.commit()

        view = ui.LayoutView()
        container = ui.Container(accent_color=None)
        container.add_item(ui.TextDisplay("# <:Tick:1496347086960988201> | Success"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"Removed all whitelisted members from {ctx.guild.name}"))
        view.add_item(container)
        await ctx.send(view=view, flags=discord.MessageFlags.IS_COMPONENTS_V2)


async def setup(bot):
    await bot.add_cog(Whitelist(bot))