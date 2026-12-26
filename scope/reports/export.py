import json
import os
import re
from collections import Counter
from dataclasses import asdict, dataclass
from html import escape
from pathlib import Path

from scope import __version__
from scope.models import Outcome, Result, utc_now
from scope.storage.history import Investigation

FORMATS = ("html", "txt", "json")

LIMITATIONS = (
    "A matching username does not show that two accounts belong to the same person.",
    "A site without a result does not prove that no account exists.",
    "Results reflect the moment of collection and may have changed since.",
)

STYLE = """
:root { color-scheme: dark; }
body { margin: 0 auto; max-width: 52rem; padding: 2rem 1rem; background: #0b0b0b;
  color: #e8e8e8; font: 15px/1.5 system-ui, sans-serif; }
h1 { font-size: 1.4rem; letter-spacing: .2em; margin: 0; }
h2 { font-size: .8rem; letter-spacing: .15em; color: #9a9a9a; margin: 2rem 0 .5rem;
  border-bottom: 1px solid #2a2a2a; padding-bottom: .3rem; text-transform: uppercase; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: .2rem 1.5rem; }
dt { color: #9a9a9a; } dd { margin: 0; overflow-wrap: anywhere; }
ul { list-style: none; padding: 0; margin: 0; }
li { padding: .45rem 0; border-bottom: 1px solid #1a1a1a; overflow-wrap: anywhere; }
a { color: #bdbdbd; display: block; }
footer { color: #777; margin-top: 2rem; font-size: .85rem; }
"""


@dataclass(frozen=True, slots=True)
class Report:
    investigation: Investigation
    results: list[Result]

    def summary(self) -> list[tuple[str, str]]:
        counts = Counter(result.status for result in self.results)
        rows = [
            ("Investigation ID", str(self.investigation.id)),
            ("Target", self.investigation.username),
            ("Date (UTC)", self.investigation.created_at[:19].replace("T", " ")),
            ("Sites queried", str(len(self.results))),
            ("Profiles found", str(counts[Outcome.FOUND])),
            ("Not found", str(counts[Outcome.NOT_FOUND])),
            ("Inconclusive", str(counts[Outcome.INCONCLUSIVE])),
            ("Errors", str(counts[Outcome.ERROR])),
        ]
        if self.investigation.interrupted:
            rows.append(("Note", "The search was interrupted. Results are partial."))
        return rows

    def found(self) -> dict[str, list[Result]]:
        groups: dict[str, list[Result]] = {}
        ordered = sorted(
            (result for result in self.results if result.status is Outcome.FOUND),
            key=lambda item: (
                item.category or "other",
                item.platform_name.lower(),
            ),
        )
        for result in ordered:
            groups.setdefault(result.category or "other", []).append(result)
        return groups


def render_json(report: Report) -> str:
    document = {
        "tool": f"SCOPE {__version__}",
        "generated_at": utc_now(),
        "investigation": asdict(report.investigation),
        "results": [asdict(result) for result in report.results],
        "limitations": LIMITATIONS,
    }
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def render_txt(report: Report) -> str:
    lines = ["SCOPE REPORT", ""]
    lines += [f"{label:<18}{value}" for label, value in report.summary()]
    for category, results in report.found().items():
        lines += ["", category.upper()]
        for result in results:
            lines += [
                f"  {result.platform_name}",
                f"    {result.profile_url}",
                f"    {result.method}, {result.timestamp}",
            ]
    lines += ["", "LIMITATIONS"]
    lines += [f"  {line}" for line in LIMITATIONS]
    return "\n".join(lines) + "\n"


def render_link(url: str) -> str:
    if not url.startswith(("https://", "http://")):
        return escape(url)
    return f'<a href="{escape(url)}" rel="noreferrer noopener">{escape(url)}</a>'


def render_html(report: Report) -> str:
    summary = "".join(
        f"<dt>{escape(label)}</dt><dd>{escape(value)}</dd>" for label, value in report.summary()
    )
    sections = []
    for category, results in report.found().items():
        items = "".join(
            f"<li><strong>{escape(result.platform_name)}</strong>"
            f"{render_link(result.profile_url)}"
            f"<small>{escape(result.method)}, {escape(result.timestamp)}</small></li>"
            for result in results
        )
        sections.append(f"<h2>{escape(category)}</h2><ul>{items}</ul>")
    limitations = "".join(f"<li>{escape(line)}</li>" for line in LIMITATIONS)
    title = f"SCOPE report: {escape(report.investigation.username)}"
    body = "".join(sections) or "<p>No profiles confirmed.</p>"
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" '
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        f"<title>{title}</title><style>{STYLE}</style></head><body>"
        f"<h1>SCOPE</h1><dl>{summary}</dl>{body}"
        f"<h2>Limitations</h2><ul>{limitations}</ul>"
        f"<footer>Generated by SCOPE {__version__} on {utc_now()}</footer></body></html>\n"
    )


RENDERERS = {"html": render_html, "txt": render_txt, "json": render_json}


def default_directory(data_path: Path) -> Path:
    downloads = Path.home() / "storage" / "downloads"
    if "com.termux" in os.environ.get("PREFIX", "") and downloads.is_dir():
        return downloads
    return data_path / "reports"


def write_report(report: Report, file_format: str, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", report.investigation.username)
    path = directory / f"scope-{name}-{report.investigation.id}.{file_format}"
    path.write_text(RENDERERS[file_format](report), "utf-8")
    return path
