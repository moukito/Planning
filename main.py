from planning.bot import PlanningBot
from planning.config import Settings
from planning.logging_config import configure_logging
from planning.repository import EventRepository
from planning.services import PlanningService
from planning.synchronization import CalendarSynchronizer
from planning.weather_client import WeatherClient
from planning.weather_repository import WeatherRepository


def create_bot() -> PlanningBot:
    settings = Settings.from_environment()
    repository = EventRepository(settings.database_url)
    service = PlanningService(repository)
    weather_repository = (
        WeatherRepository(settings.database_url) if settings.database_url else None
    )
    weather_client = WeatherClient()
    return PlanningBot(
        settings,
        repository,
        service,
        configure_logging(),
        CalendarSynchronizer(repository),
        weather_repository=weather_repository,
        weather_client=weather_client,
    )


if __name__ == "__main__":
    bot = create_bot()
    bot.run(bot.settings.bot_token, log_handler=None)
