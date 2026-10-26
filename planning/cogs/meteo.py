from __future__ import annotations

import asyncio
import datetime as dt
import logging

import discord
from discord import app_commands
from discord.ext import commands, tasks

from ..weather_client import WeatherClient, WeatherClientError
from ..weather_image_renderer import (
    render_day_weather_image,
    render_week_weather_image,
)
from ..weather_repository import WeatherRepository


def parse_schedule_date(value: str, timezone: dt.tzinfo) -> dt.date:
    try:
        return dt.datetime.strptime(value, "%d-%m-%Y").date()
    except ValueError as error:
        raise ValueError("La date doit être au format JJ-MM-AAAA (ex: 21-09-2026).") from error


class MeteoCog(commands.Cog):
    def __init__(
        self,
        bot: commands.Bot,
        weather_client: WeatherClient | None = None,
        weather_repository: WeatherRepository | None = None,
    ) -> None:
        self.bot = bot
        self.logger = logging.getLogger("planning.cogs.meteo")
        self.weather_client = weather_client or getattr(bot, "weather_client", None) or WeatherClient()
        
        database_url = getattr(bot.settings, "database_url", "")
        self.weather_repository = (
            weather_repository
            or getattr(bot, "weather_repository", None)
            or (WeatherRepository(database_url) if database_url else None)
        )

    async def cog_load(self) -> None:
        if hasattr(self.bot, "settings") and hasattr(self.bot.settings, "meteo_evening_time"):
            evening_time = self.bot.settings.meteo_evening_time.replace(
                tzinfo=self.bot.settings.timezone
            )
            self.evening_meteo_loop.change_interval(time=evening_time)
            self.evening_meteo_loop.start()

    async def cog_unload(self) -> None:
        self.evening_meteo_loop.cancel()

    def _get_user_location(self, user_id: int) -> tuple[str, float, float]:
        if self.weather_repository is not None:
            pref = self.weather_repository.get_preference(user_id)
            if pref is not None:
                return pref.location_name, pref.latitude, pref.longitude

        settings = self.bot.settings
        return (
            settings.default_meteo_location,
            settings.default_latitude,
            settings.default_longitude,
        )

    @app_commands.command(
        name="meteo",
        description="Affiche la météo du jour (ou de demain en soirée).",
    )
    async def meteo(self, interaction: discord.Interaction) -> None:
        now = dt.datetime.now(self.bot.settings.timezone)
        evening_time = self.bot.settings.meteo_evening_time

        # Switch to tomorrow's forecast if at or after evening time
        if now.time() >= evening_time:
            target_date = now.date() + dt.timedelta(days=1)
            period_label = "demain"
        else:
            target_date = now.date()
            period_label = "aujourdhui"

        await self._send_day_weather(interaction, target_date, period_label)

    @app_commands.command(
        name="meteo_day",
        description="Affiche la météo pour une date donnée.",
    )
    @app_commands.describe(date="Date à afficher au format JJ-MM-AAAA (ex: 21-09-2026).")
    async def meteo_day(
        self, interaction: discord.Interaction, date: str | None = None
    ) -> None:
        try:
            target_date = (
                parse_schedule_date(date, self.bot.settings.timezone)
                if date is not None
                else dt.datetime.now(self.bot.settings.timezone).date()
            )
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return

        await self._send_day_weather(interaction, target_date, "jour")

    @app_commands.command(
        name="meteo_next_day",
        description="Affiche la météo de demain.",
    )
    async def meteo_next_day(self, interaction: discord.Interaction) -> None:
        tomorrow = dt.datetime.now(self.bot.settings.timezone).date() + dt.timedelta(days=1)
        await self._send_day_weather(interaction, tomorrow, "demain")

    @app_commands.command(
        name="meteo_week",
        description="Affiche les prévisions météo pour la semaine.",
    )
    @app_commands.describe(date="N'importe quelle date de la semaine au format JJ-MM-AAAA.")
    async def meteo_week(
        self, interaction: discord.Interaction, date: str | None = None
    ) -> None:
        try:
            ref_date = (
                parse_schedule_date(date, self.bot.settings.timezone)
                if date is not None
                else dt.datetime.now(self.bot.settings.timezone).date()
            )
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return

        start_date = ref_date - dt.timedelta(days=ref_date.weekday())
        await self._send_week_weather(interaction, start_date, "semaine")

    @app_commands.command(
        name="meteo_next_week",
        description="Affiche les prévisions météo pour la semaine prochaine.",
    )
    async def meteo_next_week(self, interaction: discord.Interaction) -> None:
        today = dt.datetime.now(self.bot.settings.timezone).date()
        this_monday = today - dt.timedelta(days=today.weekday())
        next_monday = this_monday + dt.timedelta(days=7)
        await self._send_week_weather(interaction, next_monday, "semaine_prochaine")

    @app_commands.command(
        name="meteo_set_location",
        description="Définit votre ville pour les prévisions météo.",
    )
    @app_commands.describe(city="Nom de votre ville (ex: Paris, Lyon, Villeurbanne...)")
    async def meteo_set_location(
        self, interaction: discord.Interaction, city: str
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            result = await self.weather_client.geocode(city)
        except WeatherClientError as error:
            self.logger.warning("Geocoding failed for %s: %s", city, error)
            await interaction.followup.send(
                "❌ Impossible de joindre le service météo pour le moment. Réessayez plus tard.",
                ephemeral=True,
            )
            return

        if result is None:
            await interaction.followup.send(
                f"❌ Ville introuvable : **{city}**. Veuillez préciser le nom de la ville.",
                ephemeral=True,
            )
            return

        location_name, lat, lon = result
        if self.weather_repository is not None:
            self.weather_repository.set_location(interaction.user.id, location_name, lat, lon)

        await interaction.followup.send(
            f"📍 Localisation météo mise à jour : **{location_name}** (`{lat:.2f}°N, {lon:.2f}°E`).",
            ephemeral=True,
        )

    @app_commands.command(
        name="meteo_subscribe",
        description="Active la notification météo quotidienne chaque soir pour le lendemain.",
    )
    async def meteo_subscribe(self, interaction: discord.Interaction) -> None:
        if self.weather_repository is None:
            await interaction.response.send_message(
                "❌ Base de données météo non disponible.", ephemeral=True
            )
            return

        settings = self.bot.settings
        self.weather_repository.set_subscription(
            interaction.user.id,
            True,
            default_location=settings.default_meteo_location,
            default_latitude=settings.default_latitude,
            default_longitude=settings.default_longitude,
        )
        evening_str = settings.meteo_evening_time.strftime("%H:%M")
        await interaction.response.send_message(
            f"🔔 Vous êtes maintenant abonné aux prévisions météo du lendemain chaque soir à **{evening_str}** !",
            ephemeral=True,
        )

    @app_commands.command(
        name="meteo_unsubscribe",
        description="Désactive la notification météo quotidienne du soir.",
    )
    async def meteo_unsubscribe(self, interaction: discord.Interaction) -> None:
        if self.weather_repository is None:
            await interaction.response.send_message(
                "❌ Base de données météo non disponible.", ephemeral=True
            )
            return

        self.weather_repository.set_subscription(interaction.user.id, False)
        await interaction.response.send_message(
            "🔕 Vous êtes désabonné des notifications météo du soir.",
            ephemeral=True,
        )

    async def _send_day_weather(
        self,
        interaction: discord.Interaction,
        target_date: dt.date,
        period_label: str,
    ) -> None:
        await interaction.response.send_message(
            "Je vous ai envoyé la météo par message privé.", ephemeral=True
        )

        location_name, lat, lon = self._get_user_location(interaction.user.id)
        tz_str = str(self.bot.settings.timezone)
        try:
            forecast = await self.weather_client.get_forecast(
                lat, lon, location_name, timezone=tz_str
            )
        except WeatherClientError as error:
            self.logger.warning("Forecast fetch failed: %s", error)
            await interaction.followup.send(
                "❌ Impossible de récupérer les prévisions météo pour le moment.",
                ephemeral=True,
            )
            return

        image = await asyncio.to_thread(
            render_day_weather_image,
            forecast,
            target_date,
            self.bot.settings.timezone,
        )

        filename = f"meteo_{period_label}.png"
        try:
            await interaction.user.send(file=discord.File(image, filename=filename))
        except discord.HTTPException:
            await interaction.followup.send(
                "Je n'ai pas pu vous envoyer de message privé. Veuillez autoriser les messages privés des membres du serveur.",
                ephemeral=True,
            )

    async def _send_week_weather(
        self,
        interaction: discord.Interaction,
        start_date: dt.date,
        period_label: str,
    ) -> None:
        await interaction.response.send_message(
            "Je vous ai envoyé la météo de la semaine par message privé.", ephemeral=True
        )

        location_name, lat, lon = self._get_user_location(interaction.user.id)
        tz_str = str(self.bot.settings.timezone)
        try:
            forecast = await self.weather_client.get_forecast(
                lat, lon, location_name, timezone=tz_str
            )
        except WeatherClientError as error:
            self.logger.warning("Forecast fetch failed: %s", error)
            await interaction.followup.send(
                "❌ Impossible de récupérer les prévisions météo pour le moment.",
                ephemeral=True,
            )
            return

        image = await asyncio.to_thread(
            render_week_weather_image,
            forecast,
            start_date,
            self.bot.settings.timezone,
        )

        filename = f"meteo_{period_label}.png"
        try:
            await interaction.user.send(file=discord.File(image, filename=filename))
        except discord.HTTPException:
            await interaction.followup.send(
                "Je n'ai pas pu vous envoyer de message privé. Veuillez autoriser les messages privés des membres du serveur.",
                ephemeral=True,
            )

    @tasks.loop(time=dt.time(hour=20, minute=0, tzinfo=dt.UTC))
    async def evening_meteo_loop(self) -> None:
        if self.weather_repository is None:
            return

        subscribers = self.weather_repository.list_subscribers()
        if not subscribers:
            return

        now = dt.datetime.now(self.bot.settings.timezone)
        tomorrow = (now + dt.timedelta(days=1)).date()
        tz_str = str(self.bot.settings.timezone)

        for subscriber in subscribers:
            try:
                user = self.bot.get_user(subscriber.user_id) or await self.bot.fetch_user(
                    subscriber.user_id
                )
                forecast = await self.weather_client.get_forecast(
                    subscriber.latitude,
                    subscriber.longitude,
                    subscriber.location_name,
                    timezone=tz_str,
                )
                image = await asyncio.to_thread(
                    render_day_weather_image,
                    forecast,
                    tomorrow,
                    self.bot.settings.timezone,
                )
                filename = "meteo_demain.png"
                await user.send(
                    content=f"🌆 **Météo de demain ({tomorrow.strftime('%d/%m/%Y')})** pour **{forecast.location_name}** :",
                    file=discord.File(image, filename=filename),
                )
            except discord.HTTPException:
                self.logger.warning(
                    "Could not send evening weather notification to user %s (DMs disabled)",
                    subscriber.user_id,
                )
            except Exception:
                self.logger.exception(
                    "Failed to dispatch evening weather notification to user %s",
                    subscriber.user_id,
                )

    @evening_meteo_loop.before_loop
    async def before_evening_meteo_loop(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MeteoCog(bot))
