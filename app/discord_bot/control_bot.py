import asyncio
import os
import sys
from pathlib import Path

import discord
from discord import app_commands
from dotenv import dotenv_values

PROJECT = Path(__file__).resolve().parents[2]
# Support the existing Windows launcher and direct script invocation.
sys.path.insert(0, str(PROJECT))

from app.discord_bot.controller_lock import controller_lock
from app.discord_bot.dashboard_settings import DashboardSettings
from app.discord_bot.dashboard_view import DashboardView
from app.racing.sample_session import SampleSession

private_settings = dotenv_values(PROJECT / ".env")

GUILD = discord.Object(id=int(private_settings["DISCORD_GUILD_ID"]))
CHANNEL_ID = int(private_settings["DISCORD_CONTROL_CHANNEL_ID"])
OWNER_ID = int(private_settings["DISCORD_OWNER_ID"])


def is_owner_in_control_channel(interaction):
    return (
        interaction.guild_id == GUILD.id
        and interaction.channel_id == CHANNEL_ID
        and interaction.user.id == OWNER_ID
    )


class ControlBot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.settings = DashboardSettings.load()
        self.sample_session = SampleSession()

    async def setup_hook(self):
        self.panel_lock = asyncio.Lock()
        self.dashboard = DashboardView(
            self.settings, GUILD.id, CHANNEL_ID, OWNER_ID,
            self.sample_session, self.refresh_sample_dashboard
        )
        if self.settings.message_id is not None:
            self.add_view(
                self.dashboard, message_id=self.settings.message_id
            )
        await self.tree.sync(guild=GUILD)
        self.stop_task = asyncio.create_task(self.watch_for_stop())

    async def refresh_sample_dashboard(self):
        if not getattr(self, "shutdown_started", False):
            await self.update_dashboard(create=False)

    async def watch_for_stop(self):
        """A launcher-owned stop file requests a graceful shutdown."""
        stop_file = os.environ.get("TTBB_CONTROLLER_STOP_FILE")
        if not stop_file:
            return
        path = Path(stop_file)
        while not path.exists():
            await asyncio.sleep(0.25)
        print("Launcher requested shutdown.", flush=True)
        await self.close()

    async def close(self):
        if not getattr(self, "shutdown_started", False):
            self.shutdown_started = True
            try:
                if hasattr(self, "dashboard"):
                    self.dashboard.online = False
                # A finite sample finishes its transaction before shutdown.
                await self.sample_session.wait()
                if self.is_ready() and self.settings.message_id is not None:
                    await asyncio.wait_for(
                        self.update_dashboard(create=False, online=False),
                        timeout=5,
                    )
            except Exception as error:
                print(f"Could not mark dashboard offline: {type(error).__name__}")
        await super().close()

    async def on_ready(self):
        if getattr(self, "shutdown_started", False):
            return
        print(f"Discord connected: {self.user}")
        if self.settings.message_id is not None:
            try:
                await self.update_dashboard(create=False)
            except (discord.HTTPException, RuntimeError, OSError) as error:
                print(f"Dashboard refresh failed: {type(error).__name__}")

    async def update_dashboard(self, create, online=True):
        async with self.panel_lock:
            if getattr(self, "shutdown_started", False):
                if create:
                    raise RuntimeError("Controller is shutting down")
                online = False
            channel = await self.fetch_channel(CHANNEL_ID)
            if not isinstance(channel, discord.TextChannel):
                raise RuntimeError("Control channel must be a text channel")
            if channel.guild.id != GUILD.id:
                raise RuntimeError("Wrong Discord server")

            if self.settings.message_id is not None:
                try:
                    message = await channel.fetch_message(
                        self.settings.message_id
                    )
                except discord.NotFound:
                    message = None
                if message is not None:
                    if message.author.id != self.user.id:
                        raise RuntimeError("Dashboard is not owned by this bot")
                    await message.edit(
                        embed=self.dashboard.make_embed(online=online), view=self.dashboard,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    return message

            if not create:
                print("Dashboard missing. Run /panel to create it.")
                return None

            message = await channel.send(
                embed=self.dashboard.make_embed(online=online),
                view=self.dashboard,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            self.settings.message_id = message.id
            self.settings.save()
            return message


bot = ControlBot()


@bot.tree.command(name="status", description="Show tracker status", guild=GUILD)
@app_commands.default_permissions(administrator=True)
async def status(interaction: discord.Interaction):
    if not is_owner_in_control_channel(interaction):
        await interaction.response.send_message("Access denied.", ephemeral=True)
        return
    await interaction.response.send_message(
        f"Discord: Online\nSample session: {bot.sample_session.status}\n"
        f"Draft mode: {bot.settings.mode}\nLive alerts: Disabled",
        ephemeral=True,
    )


@bot.tree.command(name="panel", description="Open tracker dashboard", guild=GUILD)
@app_commands.default_permissions(administrator=True)
async def panel(interaction: discord.Interaction):
    if not is_owner_in_control_channel(interaction):
        await interaction.response.send_message("Access denied.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        message = await bot.update_dashboard(create=True)
        await interaction.followup.send(
            f"Dashboard ready: {message.jump_url}", ephemeral=True
        )
    except (discord.HTTPException, RuntimeError, OSError) as error:
        print(f"Dashboard error: {type(error).__name__}")
        await interaction.followup.send(
            "Dashboard could not be updated. Check the terminal.",
            ephemeral=True,
        )


if __name__ == "__main__":
    with controller_lock(PROJECT / "data" / "discord_controller.lock"):
        bot.run(private_settings["DISCORD_BOT_TOKEN"])
