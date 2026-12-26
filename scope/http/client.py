import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from scope import __version__
from scope.http.limiter import HostLimiter

MAX_BODY = 1_000_000
MAX_RETRY_AFTER = 10
RETRY_STATUSES = {429, 500, 502, 503, 504}


class HttpError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Reply:
    status: int
    text: str
    elapsed_ms: int


class HttpClient:
    def __init__(
        self,
        timeout: float,
        retries: int,
        limiter: HostLimiter | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._retries = retries
        self._limiter = limiter or HostLimiter()
        self._sleep = sleep
        self._client = httpx.AsyncClient(
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
            headers={"User-Agent": f"SCOPE/{__version__}"},
        )

    async def __aenter__(self) -> "HttpClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._client.aclose()

    async def get(self, url: str) -> Reply:
        host = urlsplit(url).netloc
        attempt = 0
        while True:
            await self._limiter.wait(host)
            delay: float = 2**attempt
            try:
                reply, retry_after = await self._send(url)
            except httpx.TimeoutException as error:
                if attempt >= self._retries:
                    raise HttpError("Request timed out") from error
            except httpx.TransportError as error:
                if attempt >= self._retries:
                    raise HttpError(f"Connection failed: {error}") from error
            else:
                if reply.status not in RETRY_STATUSES or attempt >= self._retries:
                    return reply
                if retry_after.isdigit():
                    delay = int(retry_after)
                if delay > MAX_RETRY_AFTER:
                    return reply
            await self._sleep(delay)
            attempt += 1

    async def _send(self, url: str) -> tuple[Reply, str]:
        started = time.monotonic()
        body = bytearray()
        async with self._client.stream("GET", url) as response:
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > MAX_BODY:
                    raise HttpError("Response exceeded the size limit")
            elapsed = round((time.monotonic() - started) * 1000)
            text = body.decode("utf-8", errors="replace")
            reply = Reply(response.status_code, text, elapsed)
            return reply, response.headers.get("retry-after", "")
