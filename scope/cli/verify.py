import asyncio
from collections.abc import Sequence

import httpx
from rich.console import Console
from rich.text import Text

from scope.cli.render import outcome_text, print_heading
from scope.cli.theme import FAILURE, SECONDARY, SUCCESS
from scope.configuration.settings import Settings
from scope.core.engine import Engine
from scope.http.client import HttpClient
from scope.models import Result
from scope.providers.base import confirms, random_username
from scope.providers.declarative import JsonProvider
from scope.providers.maigret import MaigretBatch
from scope.providers.registry import Platform


async def check_platform(
    engine: Engine, platform: Platform, provider: JsonProvider
) -> tuple[Result, Result]:
    existing = (await engine.scan(provider.sample_account, [platform]))[0]
    absent = (await engine.scan(random_username(provider.accepts), [platform]))[0]
    return existing, absent


def run_verification(
    console: Console,
    platforms: Sequence[Platform],
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bool:
    providers = {platform.id: JsonProvider(platform) for platform in platforms}
    print_heading(console, "SITE CHECK")

    async def execute() -> list[tuple[Result, Result]]:
        async with HttpClient(settings.timeout, settings.retries, transport=transport) as client:
            engine = Engine(providers, client, settings.concurrency)
            return await asyncio.gather(
                *(
                    check_platform(engine, platform, providers[platform.id])
                    for platform in platforms
                )
            )

    with console.status("Testing"):
        outcomes = asyncio.run(execute())
    passed = 0
    for platform, (existing, absent) in zip(platforms, outcomes):
        success = confirms(existing.status, absent.status)
        passed += success
        line = Text(f"{platform.name}  ")
        line.append("PASS" if success else "FAIL", style=SUCCESS if success else FAILURE)
        console.print(line)
        for label, result in ((existing.username, existing), ("random name", absent)):
            detail = Text(f"  {label}: ", style=SECONDARY)
            detail.append_text(outcome_text(result.status))
            extra = [str(result.http_status or ""), result.detail]
            detail.append("  " + " ".join(filter(None, extra)), style=SECONDARY)
            console.print(detail, overflow="fold")
    return passed == len(platforms)


def explain_site(console: Console, platform: Platform, batch: MaigretBatch) -> bool:
    print_heading(console, "SITE CHECK")
    if not batch.site_name(platform):
        console.print(Text(f"{platform.name}: {batch.state(platform)}"))
        return False
    with console.status(f"Testing {platform.name}"):
        success, evidence = asyncio.run(batch.explain(platform))
    line = Text(f"{platform.name}  ")
    line.append("PASS" if success else "FAIL", style=SUCCESS if success else FAILURE)
    console.print(line)
    console.print(Text(evidence, style=SECONDARY), overflow="fold")
    return success
