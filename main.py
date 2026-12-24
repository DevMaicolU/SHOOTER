"""Punto de entrada del juego (compatible con escritorio y web/móvil vía pygbag).

Uso:
    python main.py
    python main.py --mobile
"""

from __future__ import annotations

import asyncio
import sys

from shooter.game import async_main


async def main() -> None:
    await async_main(sys.argv[1:])


if __name__ == "__main__":
    asyncio.run(main())
