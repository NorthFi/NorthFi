# root/tools/check-profile.py
"""Audit the public project directory without credentials or repository writes."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

OWNER = "NorthFi"
README = Path(__file__).resolve().parents[1] / "README.md"
START = "<!-- public-directory:start -->"
END = "<!-- public-directory:end -->"
LINK = re.compile(r"\]\(https://github\.com/NorthFi/([A-Za-z0-9_.-]+)\)", re.IGNORECASE)


def directory_names(markdown: str) -> list[str]:
    # Audit only the directory, not featured projects or external links.
    if markdown.count(START) != 1 or markdown.count(END) != 1:
        raise ValueError("README must contain exactly one pair of directory markers.")
    section = markdown.split(START, 1)[1]
    if END not in section:
        raise ValueError("Directory markers are out of order.")
    return [name.casefold() for name in LINK.findall(section.split(END, 1)[0])]


def public_repositories() -> set[str]:
    # Deliberately unauthenticated: private repository metadata is never requested.
    names: set[str] = set()
    for page in range(1, 101):
        url = (
            f"https://api.github.com/users/{OWNER}/repos"
            f"?type=owner&per_page=100&page={page}"
        )
        request = Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "NorthFi-profile-audit",
        })
        with urlopen(request, timeout=20) as response:
            rows = json.load(response)
        if not isinstance(rows, list):
            raise ValueError("Unexpected GitHub API response.")
        for row in rows:
            if row["private"] is False and row["archived"] is False:
                name = row["name"].casefold()
                if name != OWNER.casefold():
                    names.add(name)
        if len(rows) < 100:
            return names
    raise ValueError("Pagination limit reached; refusing to report an incomplete audit.")


def main() -> int:
    try:
        listed = directory_names(README.read_text(encoding="utf-8"))
        expected = public_repositories()
    except (OSError, HTTPError, URLError, ValueError, KeyError, TypeError) as exc:
        print(f"Audit could not complete: {exc}", file=sys.stderr)
        return 2

    actual = set(listed)
    missing = sorted(expected - actual)
    stale = sorted(actual - expected)
    duplicates = sorted(name for name in actual if listed.count(name) > 1)
    for label, entries in (
        ("Missing public repositories", missing),
        ("Unlisted, archived or inaccessible repositories", stale),
        ("Duplicate directory entries", duplicates),
    ):
        if entries:
            print(f"{label}: {', '.join(entries)}", file=sys.stderr)
    if missing or stale or duplicates:
        return 1
    print(f"OK: {len(actual)} active public repositories listed exactly once.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
