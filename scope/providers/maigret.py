import asyncio
import io
import logging
import re
import sys
import warnings
from collections import Counter
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import replace
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit

from scope.models import Outcome
from scope.providers.base import confirms, random_username
from scope.providers.registry import Category, Platform, Registry, Status

METHOD = "page marker"
NETWORK_ERRORS = ("timeout", "connect", "network", "dns", "ssl", "proxy")

CHUNK = 15
MAX_DNS_THREADS = 128
FILE_LIMIT = 4096
POPULAR = 500
BLOCKED_STATUSES = {401, 403, 429, 999}

TAG_CATEGORIES = {
    "social": Category.SOCIAL,
    "coding": Category.DEVELOPMENT,
    "tech": Category.DEVELOPMENT,
    "gaming": Category.GAMING,
    "forum": Category.COMMUNITIES,
    "discussion": Category.COMMUNITIES,
    "video": Category.MEDIA,
    "music": Category.MEDIA,
    "photo": Category.MEDIA,
    "art": Category.CREATIVE,
    "design": Category.CREATIVE,
    "blog": Category.PUBLISHING,
    "writing": Category.PUBLISHING,
    "business": Category.PROFESSIONAL,
    "career": Category.PROFESSIONAL,
    "science": Category.PROFESSIONAL,
    "messaging": Category.MESSAGING,
}

Search = Callable[..., Awaitable[dict]]
Deliver = Callable[[str, dict], None]


class MaigretUnavailable(Exception):
    pass


def normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower()) or name.lower()


def host(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


def is_eligible(site: object) -> bool:
    return bool(
        getattr(site, "check_type", "") == "message"
        and getattr(site, "presense_strs", None)
        and getattr(site, "username_claimed", "")
        and not getattr(site, "protection", None)
        and not getattr(site, "activation", None)
        and not getattr(site, "disabled", False)
        and not getattr(site, "similar_search", False)
    )


def is_blocked(status: object) -> bool:
    if not isinstance(status, int):
        return True
    return status in BLOCKED_STATUSES or 300 <= status < 400 or status >= 500


def interpret(entry: object) -> tuple[Outcome, str]:
    try:
        check = entry["status"]
        state = check.status.name
    except (KeyError, TypeError, AttributeError):
        return Outcome.INCONCLUSIVE, "No verdict returned"
    http_status = entry.get("http_status")
    if state == "CLAIMED" and http_status == 200:
        return Outcome.FOUND, ""
    if state == "AVAILABLE" and not is_blocked(http_status):
        return Outcome.NOT_FOUND, ""
    if state == "ILLEGAL":
        return Outcome.SKIPPED, "Username is not valid on this platform"
    error = getattr(check, "error", None)
    reason = str(getattr(error, "type", "") or "")
    if any(word in reason.lower() for word in NETWORK_ERRORS):
        return Outcome.ERROR, reason
    return Outcome.INCONCLUSIVE, reason or "Response could not be confirmed"


def accepts(site: object) -> Callable[[str], bool]:
    def check(username: str) -> bool:
        pattern = getattr(site, "regex_check", None)
        try:
            return not pattern or re.search(pattern, username) is not None
        except (re.error, TypeError):
            return True

    return check


def describe(entry: object) -> str:
    if not isinstance(entry, dict):
        return "no reply"
    check = entry.get("status")
    error = getattr(check, "error", None)
    parts = [
        getattr(getattr(check, "status", None), "name", "no verdict"),
        str(entry.get("http_status") or "no status"),
        str(getattr(error, "type", "") or ""),
        str(getattr(error, "desc", "") or "")[:80],
    ]
    return " ".join(filter(None, parts))


class MaigretBatch:
    def __init__(
        self,
        sites: Mapping[str, object],
        search: Search,
        timeout: int = 10,
        parallel: int = 10,
    ) -> None:
        self._sites = dict(sites)
        self._lower = {name.lower(): name for name in sites}
        counts = Counter(normalize(name) for name in sites)
        self._normalized = {
            normalize(name): name for name in sites if counts[normalize(name)] == 1
        }
        self._search = search
        self._timeout = timeout
        self._parallel = parallel
        ranked = sorted(
            (name for name, site in self._sites.items() if is_eligible(site)),
            key=lambda name: getattr(self._sites[name], "alexa_rank", 0) or sys.maxsize,
        )
        self._popular = set(ranked[:POPULAR])
        self.full = False
        self._logger = logging.getLogger("maigret")
        self._logger.handlers = [logging.NullHandler()]
        self._logger.propagate = False

    def _match(self, platform: Platform) -> str | None:
        keys = (platform.name, platform.id, *platform.aliases)
        for key in keys:
            if name := self._lower.get(key.lower()):
                return name
        for key in keys:
            if name := self._normalized.get(normalize(key)):
                return name
        return None

    def site_name(self, platform: Platform) -> str | None:
        if platform.rules or platform.status not in (Status.PLANNED, Status.IMPLEMENTED):
            return None
        name = self._match(platform)
        return name if name and is_eligible(self._sites[name]) else None

    def merge(self, registry: Registry) -> Registry:
        known = [
            replace(platform, status=Status.IMPLEMENTED) if self.site_name(platform) else platform
            for platform in registry.filter()
        ]
        added = [
            replace(platform, status=Status.IMPLEMENTED)
            if self.site_name(platform)
            else replace(platform, status=Status.UNAVAILABLE, note=self.state(platform))
            for platform in self.extra_platforms(registry)
        ]
        return Registry((*known, *added))

    def extra_platforms(self, registry: Registry) -> list[Platform]:
        known = registry.filter()
        catalog = {
            normalize(key)
            for platform in known
            for key in (platform.name, platform.id, *platform.aliases)
        }
        used = {key for platform in known for key in (platform.id, *platform.aliases)}
        native = {host(item.rules["profile_url"]) for item in known if item.rules} - {""}
        extra = []
        for name, site in self._sites.items():
            key = normalize(name)
            if key in catalog or getattr(site, "disabled", False):
                continue
            if host(getattr(site, "url_main", "")) in native:
                continue
            identifier, number = key, 1
            while identifier in used:
                number += 1
                identifier = f"{key}-{number}"
            used.add(identifier)
            tags = getattr(site, "tags", None) or []
            category = next(
                (TAG_CATEGORIES[tag] for tag in tags if tag in TAG_CATEGORIES), Category.OTHER
            )
            extra.append(Platform(identifier, name, category, Status.PLANNED))
        return extra

    def state(self, platform: Platform) -> str:
        if self.site_name(platform):
            return "searchable"
        name = self._match(platform)
        if not name:
            return "not available"
        site = self._sites[name]
        if getattr(site, "disabled", False):
            return "disabled upstream"
        if getattr(site, "protection", None) or getattr(site, "activation", None):
            return "site blocks automation"
        return "no reliable marker"

    def supports(self, platform: Platform) -> bool:
        name = self.site_name(platform)
        return name is not None and (self.full or name in self._popular)

    async def check(
        self, username: str, platforms: Sequence[Platform], deliver: Deliver
    ) -> None:
        threads = min(MAX_DNS_THREADS, CHUNK * self._parallel)
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(threads))
        gate = asyncio.Semaphore(self._parallel)

        async def run(chunk: Sequence[Platform]) -> None:
            async with gate:
                await self._check_chunk(username, chunk, deliver)

        with quiet():
            await asyncio.gather(
                *(
                    run(platforms[start : start + CHUNK])
                    for start in range(0, len(platforms), CHUNK)
                )
            )

    async def _check_chunk(
        self, username: str, platforms: Sequence[Platform], deliver: Deliver
    ) -> None:
        names = {platform.id: self.site_name(platform) for platform in platforms}
        try:
            replies = await self._run(username, list(names.values()))
        except Exception as error:
            logging.getLogger("scope").exception("batch failure")
            for platform_id in names:
                detail = f"Search failed: {type(error).__name__}"
                deliver(platform_id, {"status": Outcome.ERROR, "detail": detail})
            return
        verdicts = {name: interpret(replies.get(name)) for name in names.values()}
        hits = [name for name, verdict in verdicts.items() if verdict[0] is Outcome.FOUND]
        for platform_id, name in names.items():
            if name not in hits:
                deliver(platform_id, self._values(replies.get(name), *verdicts[name]))
        absent = await self._probe_random(hits)
        for platform_id, name in names.items():
            if name not in hits:
                continue
            status, detail = Outcome.FOUND, ""
            control = interpret(absent.get(name))[0]
            if control is Outcome.FOUND:
                status, detail = Outcome.INCONCLUSIVE, "Also matched a random name"
            elif control is not Outcome.NOT_FOUND:
                status, detail = Outcome.INCONCLUSIVE, "Could not be confirmed"
            deliver(platform_id, self._values(replies.get(name), status, detail))

    async def _probe_random(self, names: Sequence[str]) -> dict:
        groups: dict[str, list[str]] = {}
        shared: list[str] = []
        for name in names:
            check = accepts(self._sites[name])
            username = next((item for item in shared if check(item)), None)
            if username is None:
                username = random_username(check)
                shared.append(username)
            groups.setdefault(username, []).append(name)
        replies: dict = {}
        for username, group in groups.items():
            try:
                replies.update(await self._run(username, group))
            except Exception:
                logging.getLogger("scope").exception("confirmation failure")
        return replies

    @staticmethod
    def _values(entry: object, status: Outcome, detail: str) -> dict:
        answered = isinstance(entry, dict)
        return {
            "status": status,
            "detail": detail,
            "method": METHOD,
            "profile_url": entry.get("url_user", "") if answered else "",
            "http_status": entry.get("http_status") if answered else None,
        }

    async def explain(self, platform: Platform) -> tuple[bool, str]:
        name = self.site_name(platform)
        account = self._sites[name].username_claimed
        with quiet():
            existing = (await self._run(account, [name])).get(name)
            absent = (await self._probe_random([name])).get(name)
        success = confirms(interpret(existing)[0], interpret(absent)[0])
        return success, f"{account}: {describe(existing)}\nrandom: {describe(absent)}"

    async def _run(self, username: str, names: list[str]) -> dict:
        return await self._search(
            username=username,
            site_dict={name: self._sites[name] for name in names},
            logger=self._logger,
            timeout=self._timeout,
            max_connections=CHUNK,
            is_parsing_enabled=False,
            check_domains=False,
            no_progressbar=True,
            cookies=None,
            retries=0,
        )


@contextmanager
def quiet() -> Iterator[None]:
    root = logging.getLogger()
    handler = logging.NullHandler()
    root.addHandler(handler)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            yield
    finally:
        root.removeHandler(handler)


def raise_file_limit(load: Callable[[str], object] = import_module) -> None:
    try:
        resource = load("resource")
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        target = FILE_LIMIT if hard == resource.RLIM_INFINITY else min(hard, FILE_LIMIT)
        if 0 <= soft < target:
            resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))
    except (ImportError, OSError, ValueError):
        pass


@contextmanager
def silenced() -> Iterator[None]:
    previous = logging.root.manager.disable
    logging.disable(logging.WARNING)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            yield
    finally:
        logging.disable(previous)


def use_system_resolver(load: Callable[[str], object] = import_module) -> None:
    threaded = load("aiohttp.resolver").ThreadedResolver
    for name in ("aiohttp", "aiohttp.resolver", "aiohttp.connector"):
        module = load(name)
        for attribute in ("DefaultResolver", "AsyncResolver"):
            if hasattr(module, attribute):
                setattr(module, attribute, threaded)


def load_batch(timeout: int = 10, parallel: int = 10) -> MaigretBatch:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            use_system_resolver()
            package = import_module("maigret")
            sites_module = import_module("maigret.sites")
    except ImportError as error:
        raise MaigretUnavailable("Installation is incomplete. Run: pip install -e .") from error
    raise_file_limit()
    source = Path(package.__file__).parent / "resources" / "data.json"
    with silenced():
        database = sites_module.MaigretDatabase().load_from_path(str(source))
    sites = {site.name: site for site in database.sites}
    return MaigretBatch(sites, package.search, timeout, parallel)
