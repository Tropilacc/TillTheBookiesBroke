import asyncio
from pathlib import Path

import discord
from discord import app_commands
from dotenv import dotenv_values

from dashboard_settings import DashboardSettings
from dashboard_view import DashboardView

PROJECT = Path(__file__).resolve().parents[2]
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

    async def setup_hook(self):
        self.panel_lock = asyncio.Lock()
        self.dashboard = DashboardView(
            self.settings, GUILD.id, CHANNEL_ID, OWNER_ID
        )
        if self.settings.message_id is not None:
            self.add_view(
                self.dashboard, message_id=self.settings.message_id
            )
        await self.tree.sync(guild=GUILD)

    async def on_ready(self):
        print(f"Discord connected: {self.user}")
        if self.settings.message_id is not None:
            try:
                await self.update_dashboard(create=False)
            except discord.HTTPException as error:
                print(f"Dashboard refresh failed: {error}")

    async def update_dashboard(self, create):
        async with self.panel_lock:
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
                        embed=self.dashboard.make_embed(), view=self.dashboard
                    )
                    return message

            if not create:
                print("Dashboard missing. Run /panel to create it.")
                return None

            message = await channel.send(
                embed=self.dashboard.make_embed(),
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
        "Discord: Online\nTracker: Not yet implemented\nMode: Setup",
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
    bot.run(private_settings["DISCORD_BOT_TOKEN"])
