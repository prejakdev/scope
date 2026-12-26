import asyncio
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace

from scope.http.cache import ResultCache
from scope.http.client import HttpClient, HttpError
from scope.models import Outcome, Result, utc_now
from scope.providers.base import Provider
from scope.providers.maigret import MaigretBatch
from scope.providers.registry import Platform

USERNAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
logger = logging.getLogger("scope")


def validate_username(username: str) -> str:
    username = username.strip()
    if not USERNAME.fullmatch(username) or username.strip(".") == "":
        raise ValueError("Use 1 to 64 letters, digits, dots, hyphens or underscores")
    return username


class Engine:
    def __init__(
        self,
        providers: Mapping[str, Provider],
        client: HttpClient,
        concurrency: int,
        cache: ResultCache | None = None,
        batch: MaigretBatch | None = None,
    ) -> None:
        self._providers = providers
        self._client = client
        self._slots = asyncio.Semaphore(concurrency)
        self._cache = cache
        self._batch = batch

    async def scan(
        self,
        username: str,
        platforms: Sequence[Platform],
        on_result: Callable[[Result], None] = lambda result: None,
    ) -> list[Result]:
        username = validate_username(username)

        def emit(result: Result) -> Result:
            logger.info(
                "result",
                extra={"platform": result.platform_id, "outcome": result.status},
            )
            on_result(result)
            return result

        async def run(platform: Platform) -> Result:
            return emit(await self._check(username, platform))

        batched = [
            platform
            for platform in platforms
            if platform.id not in self._providers
            and self._batch
            and self._batch.supports(platform)
        ]
        batched_ids = {platform.id for platform in batched}
        async with asyncio.TaskGroup() as group:
            tasks = [
                group.create_task(run(platform))
                for platform in platforms
                if platform.id not in batched_ids
            ]
            batch_task = group.create_task(self._check_batch(username, batched, emit))
        results = [task.result() for task in tasks] + batch_task.result()
        by_id = {result.platform_id: result for result in results}
        return [by_id[platform.id] for platform in platforms]

    async def _check_batch(
        self, username: str, platforms: list[Platform], emit: Callable[[Result], Result]
    ) -> list[Result]:
        results = []
        pending = {}
        for platform in platforms:
            cached = self._cache.get(platform.id, username) if self._cache else None
            if cached:
                results.append(emit(replace(cached, category=str(platform.category))))
            else:
                pending[platform.id] = platform
        if not pending:
            return results

        def deliver(platform_id: str, values: dict) -> None:
            platform = pending[platform_id]
            result = Result(
                platform.id,
                platform.name,
                username,
                timestamp=utc_now(),
                category=str(platform.category),
                **values,
            )
            if self._cache:
                self._cache.put(result)
            results.append(emit(result))

        await self._batch.check(username, list(pending.values()), deliver)
        return results

    async def _check(self, username: str, platform: Platform) -> Result:
        def result(status: Outcome, **values: object) -> Result:
            return Result(
                platform.id,
                platform.name,
                username,
                status,
                timestamp=utc_now(),
                category=str(platform.category),
                **values,
            )

        provider = self._providers.get(platform.id)
        if provider is None:
            return result(Outcome.SKIPPED, detail=f"No integration ({platform.status})")
        if not provider.accepts(username):
            return result(Outcome.SKIPPED, detail="Username is not valid on this platform")
        if self._cache and (cached := self._cache.get(platform.id, username)):
            return replace(cached, category=str(platform.category))
        values: dict = {}
        try:
            values["profile_url"] = provider.profile_url(username)
            values["method"] = provider.method
            async with self._slots:
                reply = await self._client.get(provider.request_url(username))
            verdict = provider.evaluate(username, reply)
        except HttpError as error:
            return result(Outcome.ERROR, detail=str(error), **values)
        except Exception as error:
            logger.exception("provider failure", extra={"platform": platform.id})
            return result(Outcome.ERROR, detail=f"Provider failed: {type(error).__name__}", **values)
        checked = result(
            verdict.status,
            detail=verdict.detail,
            http_status=reply.status,
            response_ms=reply.elapsed_ms,
            **values,
        )
        if self._cache:
            self._cache.put(checked)
        return checked
