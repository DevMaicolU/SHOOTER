"""Punto de entrada del juego (compatible con escritorio y web/móvil vía pygbag).

Uso:
    python main.py
    python main.py --mobile
"""

from __future__ import annotations

import asyncio
import os
import sys

from shooter.game import async_main
from shooter.game import main as sync_main


async def main() -> None:
    await async_main(sys.argv[1:])


if __name__ == "__main__":
    # python-for-android does not need an asyncio event loop for the SDL2
    # application. Keeping the native Android entrypoint synchronous avoids
    # leaving the bootstrap on its `Loading...` screen on older devices.
    if "ANDROID_ARGUMENT" in os.environ:
        sync_main(sys.argv[1:])
    else:
        asyncio.run(main())
