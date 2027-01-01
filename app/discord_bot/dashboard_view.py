import discord

from app.discord_bot.dashboard_settings import BOOKMAKERS, MODES, TEST_SOURCES


class DashboardView(discord.ui.View):
    def __init__(self, settings, guild_id, channel_id, owner_id, session, refresh):
        super().__init__(timeout=None)
        self.settings = settings
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.owner_id = owner_id
        self.session = session
        self.refresh = refresh
        self.online = True
        self.update_controls()

    async def interaction_check(self, interaction):
        allowed = (
            self.online
            and interaction.guild_id == self.guild_id
            and interaction.channel_id == self.channel_id
            and interaction.user.id == self.owner_id
            and interaction.message is not None
            and interaction.message.id == self.settings.message_id
        )
        if not allowed:
            await interaction.response.send_message(
                "Access denied or controller offline.", ephemeral=True
            )
        return allowed

    def update_controls(self):
        for menu, selected in (
            (self.bookmaker_select, self.settings.bookmaker),
            (self.mode_select, self.settings.mode),
            (self.test_source_select, self.settings.test_source),
        ):
            for option in menu.options:
                option.default = option.value == selected
            menu.disabled = not self.online or self.session.running
        self.test_source_select.disabled |= self.settings.mode != "TEST"
        self.start_button.disabled = not (
            self.online and self.session.can_start(self.settings)
        )
        # A finite sample commits atomically and completes automatically.
        # Stop and Restart will be wired to the continuous collection worker.
        self.stop_button.disabled = True
        self.restart_button.disabled = True
        self.refresh_button.disabled = not self.online

    def make_embed(self, online=True):
        self.online = online
        self.update_controls()
        embed = discord.Embed(
            title="TILL THE BOOKIES BROKE",
            description="Tracker Control Panel - Sample testing",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(
            name="Discord", value="Online at last update" if online else "Offline"
        )
        embed.add_field(name="Sample session", value=self.session.status)
        database = "Not checked this controller session"
        if self.session.status == "RUNNING":
            database = "Collecting and verifying..."
        elif self.session.status == "FAILED":
            database = "Sample failed - check local logs"
        elif self.session.result:
            database = "Last sample verified"
        embed.add_field(name="Database", value=database)
        embed.add_field(
            name="Selected bookmaker (draft)",
            value=self.settings.bookmaker or "Not selected",
        )
        embed.add_field(name="Selected mode (draft)", value=self.settings.mode)
        embed.add_field(name="Test source", value=self.settings.test_source)
        embed.add_field(name="Live alerts", value="Disabled")
        if self.session.bookmaker:
            embed.add_field(
                name="Last/requested sample source",
                value=f"{self.session.bookmaker} (fictional)",
            )
        if self.session.result:
            result = self.session.result
            counts = result.counts
            embed.add_field(
                name="Last verified sample",
                value=(
                    f"Run: `{result.run_id}`\n"
                    f"3 racing codes | {counts['Price observations']} prices | "
                    f"{counts['Result snapshots']} result versions\n"
                    "Production isolation: OK\n"
                    f"Audit sync: {'OK' if result.audit_synced else 'Pending - local logs retained'}"
                ),
                inline=False,
            )
        embed.set_footer(text="TEST_SAMPLE only - no real prices, alerts or wagers")
        return embed

    async def refresh_panel(self, interaction):
        await interaction.response.defer()
        await self.refresh()

    async def select_setting(self, interaction, name, value):
        await interaction.response.defer()
        if not self.online or self.session.running:
            await interaction.followup.send("Settings are locked during a sample.", ephemeral=True)
            return
        old_value = getattr(self.settings, name)
        setattr(self.settings, name, value)
        try:
            self.settings.save()
        except (ValueError, OSError):
            setattr(self.settings, name, old_value)
            await interaction.followup.send("Could not save settings.", ephemeral=True)
            return
        await self.refresh()

    @discord.ui.select(
        placeholder="Select bookmaker",
        custom_id="ttbb:bookmaker",
        options=[discord.SelectOption(label=b, value=b) for b in BOOKMAKERS],
        row=0,
    )
    async def bookmaker_select(self, interaction, select):
        await self.select_setting(interaction, "bookmaker", select.values[0])

    @discord.ui.select(
        placeholder="Select operating mode",
        custom_id="ttbb:mode",
        options=[discord.SelectOption(label=m, value=m) for m in MODES],
        row=1,
    )
    async def mode_select(self, interaction, select):
        await self.select_setting(interaction, "mode", select.values[0])

    @discord.ui.select(
        placeholder="Select test data",
        custom_id="ttbb:test_source",
        options=[discord.SelectOption(label=s, value=s) for s in TEST_SOURCES],
        row=2,
    )
    async def test_source_select(self, interaction, select):
        if self.settings.mode != "TEST":
            await interaction.response.send_message("Select TEST mode first.", ephemeral=True)
            return
        await self.select_setting(interaction, "test_source", select.values[0])

    @discord.ui.button(label="Start", style=discord.ButtonStyle.success,
                       custom_id="ttbb:start", disabled=True, row=3)
    async def start_button(self, interaction, button):
        await interaction.response.defer()
        if not self.online or not self.session.start(self.settings, self.refresh):
            await interaction.followup.send(
                "Select a bookmaker, TEST mode and SAMPLE data. Only one sample can run at a time.",
                ephemeral=True,
            )
            return
        await self.refresh()

    @discord.ui.button(label="Stop", style=discord.ButtonStyle.danger,
                       custom_id="ttbb:stop", disabled=True, row=3)
    async def stop_button(self, interaction, button):
        await interaction.response.send_message("A sample finishes automatically.", ephemeral=True)

    @discord.ui.button(label="Restart", style=discord.ButtonStyle.secondary,
                       custom_id="ttbb:restart", disabled=True, row=3)
    async def restart_button(self, interaction, button):
        await interaction.response.send_message("Use Start for another sample.", ephemeral=True)

    @discord.ui.button(label="Refresh", style=discord.ButtonStyle.primary,
                       custom_id="ttbb:refresh", row=3)
    async def refresh_button(self, interaction, button):
        await self.refresh_panel(interaction)
