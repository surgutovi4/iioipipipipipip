from __future__ import annotations
from typing import Callable, Any


class Loggers:
    """
    Loggers utility matching com.pedropathing.revhub.Loggers.
    Provides standard message dispatchers for FTC Telemetry or external loggers.
    """

    @staticmethod
    def telemetry_log(telemetry: Any) -> Callable[[str], None]:
        def _log(message: str) -> None:
            if hasattr(telemetry, "addData"):
                telemetry.addData("Pedro Pathing Log", message)
            elif hasattr(telemetry, "add_data"):
                telemetry.add_data("Pedro Pathing Log", message)
            elif hasattr(telemetry, "log"):
                telemetry.log("Pedro Pathing Log", message)
            elif callable(telemetry):
                try:
                    telemetry("Pedro Pathing Log", message)
                except TypeError:
                    telemetry(message)

        return _log

    @staticmethod
    def logger(custom_logger: Callable[[str, str], None]) -> Callable[[str], None]:
        def _log(message: str) -> None:
            custom_logger("Pedro Pathing Log", message)

        return _log

    # Aliases
    telemetryLog = telemetry_log
