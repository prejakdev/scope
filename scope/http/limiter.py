import asyncio
import time
from collections.abc import Awaitable, Callable


class HostLimiter:
    def __init__(
        self,
        interval: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._interval = interval
        self._overrides = {"codeforces.com": 2.0}
        self._clock = clock
        self._sleep = sleep
        self._next_slot: dict[str, float] = {}

    async def wait(self, host: str) -> None:
        now = self._clock()
        slot = max(now, self._next_slot.get(host, now))
        self._next_slot[host] = slot + self._overrides.get(host, self._interval)
        if slot > now:
            await self._sleep(slot - now)
