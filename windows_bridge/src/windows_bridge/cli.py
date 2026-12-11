"""CLI entrypoint for launching the Jarvis Windows 11 Bridge."""

import argparse
import asyncio
import logging

from windows_bridge.agent import WindowsBridgeAgent
from windows_bridge.config import get_bridge_settings


def main() -> None:
    """Start the authenticated Windows 11 Bridge agent."""
    parser = argparse.ArgumentParser(description="Jarvis Master App - Windows 11 Bridge")
    parser.add_argument(
        "--wakeword",
        action="store_true",
        help="Override WAKEWORD_ENABLED=true to listen offline for 'Hey Jarvis'.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    settings = get_bridge_settings()
    if args.wakeword:
        settings = settings.model_copy(update={"wakeword_enabled": True})

    agent = WindowsBridgeAgent(settings)
    try:
        asyncio.run(agent.connect_and_serve())
    except KeyboardInterrupt:
        print("\nJarvis Windows Bridge stopped.")


if __name__ == "__main__":
    main()
