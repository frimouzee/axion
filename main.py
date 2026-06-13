

import os
import subprocess
import sys
import asyncio
import traceback
from threading import Thread
from datetime import datetime
import aiohttp
import discord
from discord.ext import commands

from core import Context
from core.Cog import Cog
from core.axion import axion
from utils.Tools import *
from utils.config import *
from cogs.commands.owner import add_badge_async

import jishaku
import cogs

os.environ["JISHAKU_NO_DM_TRACEBACK"] = "False"
os.environ["JISHAKU_HIDE"] = "True"
os.environ["JISHAKU_NO_UNDERSCORE"] = "True"
os.environ["JISHAKU_FORCE_PAGINATOR"] = "True"

from dotenv import load_dotenv
load_dotenv()
TOKEN = os.getenv("TOKEN")

client = axion()
tree = client.tree

@client.event
async def on_ready():
    await client.wait_until_ready()
    
    print("""
           \033[1;31m



           \033[0m
           """)
    print("Loaded & Online!")
    print(f"Logged in as: {client.user}")
    print(f"Connected to: {len(client.guilds)} guilds")
    print(f"Connected to: {len(client.users)} users")
    try:
        synced = await client.tree.sync()
        all_commands = list(client.commands)
        print(f"Synced Total {len(all_commands)} Client Commands and {len(synced)} Slash Commands")
    except Exception as e:
        print(e)

@client.event
async def on_command_completion(context: commands.Context) -> None:
    if context.author.id == 1297729779105009725:
        return

    # Award Member badge to the user
    try:
        await add_badge_async(context.author.id, "member")
    except Exception as e:
        print(f"Failed to award member badge: {e}")

    full_command_name = context.command.qualified_name
    split = full_command_name.split("\n")
    executed_command = str(split[0])
    webhook_url = "https://discord.com/api/webhooks/1507187906245038180/80X68fqoC3d9IXE103eL1VB-2AUw6Uy107kNHTeVg3JsOVTU_VflWyOSLYJ8DASl4YDF"
    async with aiohttp.ClientSession() as session:
        webhook = discord.Webhook.from_url(webhook_url, session=session)

        if context.guild is not None:
            try:
                embed = discord.Embed(color=0x1A1818)
                avatar_url = context.author.avatar.url if context.author.avatar else context.author.default_avatar.url
                embed.set_author(
                    name=f"Executed {executed_command} Command By : {context.author}",
                    icon_url=avatar_url
                )
                embed.set_thumbnail(url=avatar_url)
                embed.add_field(name=" Command Name :",
                                value=f"{executed_command}",
                                inline=False)
                embed.add_field(
                    name=" Command used by :",
                    value=f"{context.author} | ID: [{context.author.id}](https://discord.com/users/{context.author.id})",
                    inline=False)
                embed.add_field(
                    name=" Command Executed In :",
                    value=f"{context.guild.name} | ID: [{context.guild.id}](https://discord.com/guilds/{context.guild.id})",
                    inline=False)
                embed.add_field(
                    name=" Command Executed In Channel :",
                    value=f"{context.channel.name} | ID: [{context.channel.id}](https://discord.com/channels/{context.guild.id}/{context.channel.id})",
                    inline=False)

                embed.timestamp = discord.utils.utcnow()
                embed.set_footer(text="AxioN Development ❤️",
                                 icon_url=client.user.display_avatar.url)
                await webhook.send(embed=embed)
            except Exception as e:
                print(f'Command failed: {e}')
                traceback.print_exc()
        else:
            try:
                embed1 = discord.Embed(color=0x1A1818)
                avatar_url = context.author.avatar.url if context.author.avatar else context.author.default_avatar.url
                embed1.set_author(
                    name=f"Executed {executed_command} Command By : {context.author}",
                    icon_url=avatar_url
                )
                embed1.set_thumbnail(url=avatar_url)
                embed1.add_field(name=" Command Name :",
                                 value=f"{executed_command}",
                                 inline=False)
                embed1.add_field(
                    name=" Command used by :",
                    value=f"{context.author} | ID: [{context.author.id}](https://discord.com/users/{context.author.id})",
                    inline=False)
                embed1.set_footer(text=f"Powered by AxioN Development",
                                  icon_url=client.user.display_avatar.url)
                await webhook.send(embed=embed1)
            except Exception as e:
                print(f'Command failed: {e}')
                traceback.print_exc()

from flask import Flask
from threading import Thread
import uvicorn

# Flask app (keep-alive)
app = Flask(__name__)

@app.route('/')
def home():
    return f"AxioN Development 2025"

def run_flask():
    app.run(host='0.0.0.0', port=8080)

# Dashboard server
from axion.surface.server import app as dashboard_app
from axion.surface.runtime import bind_bot
from axion.config.config import BotConfigClass

BOT_CONFIG = BotConfigClass()

def run_dashboard():
    uvicorn.run(
        dashboard_app,
        host=BOT_CONFIG.WEB_HOST,
        port=BOT_CONFIG.WEB_PORT,
        log_level="info"
    )

def keep_alive():
    # Start Flask keep-alive on 8080
    flask_server = Thread(target=run_flask, daemon=True)
    flask_server.start()
    
    # Start Dashboard on 8000 (or WEB_PORT)
    dashboard_server = Thread(target=run_dashboard, daemon=True)
    dashboard_server.start()

keep_alive()

async def main():
    async with client:
        os.system("clear")
        # Bind bot to dashboard so it can access bot instance
        bind_bot(client)
        await client.load_extension("jishaku")
        await client.start(TOKEN)

if __name__ == "__main__":
    asyncio.run(main())
