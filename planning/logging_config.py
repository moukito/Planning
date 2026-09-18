import logging
import logging.handlers


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("planning")
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        "[{asctime}] [{levelname:<8}] {name}: {message}",
        "%Y-%m-%d %H:%M:%S",
        style="{",
    )
    file_handler = logging.handlers.RotatingFileHandler(
        "discord.log",
        encoding="utf-8",
        maxBytes=32 * 1024 * 1024,
        backupCount=1,
    )
    file_handler.setFormatter(formatter)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger
