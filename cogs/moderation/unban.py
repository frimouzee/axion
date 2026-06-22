import discord
from discord.ext import commands
from discord import ui
from utils.Tools import *

class UnbanView(ui.LayoutView):
    def __init__(self, ctx, user, color):
        super().__init__(timeout=None)
        self.ctx = ctx
        self.user = user
        self.color = color

    @ui.button(label="Re-Ban", style=discord.ButtonStyle.danger, emoji="<:icons_Wrong:1471896015165722747>")
    async def reban_button(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.ctx.author.id:
            return await interaction.response.send_message("<:icons_Wrong:1471896015165722747> This session is not yours to manage.", ephemeral=True)

        # Apply Ban again
        await interaction.guild.ban(self.user, reason=f"Re-banned via button by {interaction.user}")

        # Update UI to "Banned" state
        new_view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.red())
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Member Re-Banned\n{self.user.mention} has been restricted from the server again."),
            accessory=ui.Thumbnail(self.ctx.author.display_avatar.url)
        ))
        new_view.add_item(container)
        await interaction.response.edit_message(view=new_view)

class Unban(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.color = 0x2b2d31

    @commands.hybrid_command(name="unban", aliases=["forgive", "pardon"])
    @blacklist_check()
    @ignore_check()
    @commands.has_permissions(ban_members=True)
    @commands.bot_has_permissions(ban_members=True)
    @commands.guild_only()
    async def unban_command(self, ctx, user: discord.User, *, reason: str = "No reason provided"):
        
        # --- V2 Error Helper ---
        async def send_error(text):
            view = ui.LayoutView()
            container = ui.Container(accent_color=discord.Color.red())
            container.add_item(ui.Section(
                ui.TextDisplay(content=f"**Error:** {text}"),
                accessory=ui.Thumbnail(ctx.author.display_avatar.url)
            ))
            view.add_item(container)
            return await ctx.send(view=view, delete_after=10)

        # --- Minimal Ban Check ---
        try:
            await ctx.guild.fetch_ban(user)
        except discord.NotFound:
            return await send_error(f"{user} is not currently banned.")

        # --- Execution ---
        try:
            await user.send(f"<:j_icons_Correct:1471896016881189008> You have been unbanned from **{ctx.guild.name}** | {reason}")
        except:
            pass

        await ctx.guild.unban(user, reason=f"Unban by {ctx.author} | {reason}")

        # --- Short CV2 Style Success Layout ---
        view = UnbanView(ctx, user, self.color)
        container = ui.Container(accent_color=discord.Color(self.color))
        
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"### Unbanned\n**<:flame_invite:1471891450693156997> Target:** {user.mention}\n**<:features_icons:1471895432530497691> Moderator:** {ctx.author.mention}\n<:questions:1462107093904527502> **Reason:** {reason}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        
        view.add_item(container)
        await ctx.send(view=view)

    @unban_command.error
    async def unban_command_error(self, ctx, error):
        view = ui.LayoutView()
        container = ui.Container(accent_color=discord.Color.red())
        msg = "Permission error."
        if isinstance(error, commands.MissingPermissions):
            msg = "Missing `Ban Members` permission."
        elif isinstance(error, commands.BotMissingPermissions):
            msg = "I lack `Ban Members` permission."
            
        container.add_item(ui.Section(
            ui.TextDisplay(content=f"**Denied:** {msg}"),
            accessory=ui.Thumbnail(ctx.author.display_avatar.url)
        ))
        view.add_item(container)
        await ctx.send(view=view, delete_after=10)

