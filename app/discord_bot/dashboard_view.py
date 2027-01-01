import discord

from dashboard_settings import BOOKMAKERS, MODES


class DashboardView(discord.ui.View):
    def __init__(self, settings, guild_id, channel_id, owner_id):
        super().__init__(timeout=None)
        self.settings = settings
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.owner_id = owner_id
        self.update_dropdowns()

    async def interaction_check(self, interaction):
        allowed = (
            interaction.guild_id == self.guild_id
            and interaction.channel_id == self.channel_id
            and interaction.user.id == self.owner_id
            and interaction.message is not None
            and interaction.message.id == self.settings.message_id
        )
        if not allowed:
            await interaction.response.send_message(
                "Access denied.", ephemeral=True
            )
        return allowed

    def update_dropdowns(self):
        for option in self.bookmaker_select.options:
            option.default = option.value == self.settings.bookmaker
        for option in self.mode_select.options:
            option.default = option.value == self.settings.mode

    def make_embed(self, online=True):
        self.update_dropdowns()
        if not online:
            for item in self.children:
                item.disabled = True
        embed = discord.Embed(
            title="TILL THE BOOKIES BROKE",
            description="Tracker Control Panel - Setup",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(
            name="Discord", value="Online at last update" if online else "Offline"
        )
        embed.add_field(name="Tracker", value="Not implemented")
        embed.add_field(name="Database", value="Not connected")
        embed.add_field(
            name="Selected bookmaker (draft)",
            value=self.settings.bookmaker or "Not selected",
        )
        embed.add_field(name="Selected mode (draft)", value=self.settings.mode)
        embed.add_field(name="Live alerts", value="Disabled")
        embed.set_footer(text="Setup only - no live alerts")
        return embed

    async def refresh_panel(self, interaction):
        await interaction.response.edit_message(
            embed=self.make_embed(), view=self
        )

    @discord.ui.select(
        placeholder="Select bookmaker",
        custom_id="ttbb:bookmaker",
        options=[discord.SelectOption(label=b, value=b) for b in BOOKMAKERS],
        row=0,
    )
    async def bookmaker_select(self, interaction, select):
        self.settings.bookmaker = select.values[0]
        self.settings.save()
        await self.refresh_panel(interaction)

    @discord.ui.select(
        placeholder="Select operating mode",
        custom_id="ttbb:mode",
        options=[discord.SelectOption(label=m, value=m) for m in MODES],
        row=1,
    )
    async def mode_select(self, interaction, select):
        self.settings.mode = select.values[0]
        self.settings.save()
        await self.refresh_panel(interaction)

    @discord.ui.button(label="Start", style=discord.ButtonStyle.success,
                       custom_id="ttbb:start", disabled=True, row=2)
    async def start_button(self, interaction, button):
        pass

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger,
                       custom_id="ttbb:stop", disabled=True, row=2)
    async def stop_button(self, interaction, button):
        pass

    @discord.ui.button(label="Restart", style=discord.ButtonStyle.secondary,
                       custom_id="ttbb:restart", disabled=True, row=2)
    async def restart_button(self, interaction, button):
        pass

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.primary,
                       custom_id="ttbb:refresh", row=2)
    async def refresh_button(self, interaction, button):
        await self.refresh_panel(interaction)
