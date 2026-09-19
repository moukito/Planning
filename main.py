from planning.bot import PlanningBot
from planning.config import Settings
from planning.logging_config import configure_logging
from planning.repository import EventRepository
from planning.services import PlanningService
from planning.synchronization import CalendarSynchronizer


def create_bot() -> PlanningBot:
    settings = Settings.from_environment()
    repository = EventRepository(settings.database_path)
    service = PlanningService(repository)
    return PlanningBot(
        settings,
        repository,
        service,
        configure_logging(),
        CalendarSynchronizer(repository),
    )


if __name__ == "__main__":
    bot = create_bot()
    bot.run(bot.settings.bot_token, log_handler=None)
