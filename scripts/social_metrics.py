"""Save dated counts from the two public @bitsofnidhi profiles."""

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


HANDLE = "bitsofnidhi"
PROFILES = {
    "tiktok": f"https://www.tiktok.com/@{HANDLE}",
    "instagram": f"https://www.instagram.com/{HANDLE}/",
}
OUTPUT = Path(__file__).resolve().parents[1] / "data/social-metrics.json"
FIELDS = {"tiktok": ("followers", "posts", "likes"), "instagram": ("followers", "posts")}
MAX_SNAPSHOTS = 365


class ProfileHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.tiktok_json = ""
        self.in_profile_script = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("property") in {"og:url", "og:description"}:
            self.meta[attrs["property"]] = attrs.get("content") or ""
        if tag == "script":
            self.in_profile_script = attrs.get("id") == "__UNIVERSAL_DATA_FOR_REHYDRATION__"

    def handle_data(self, data):
        if self.in_profile_script:
            self.tiktok_json += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_profile_script = False


def instagram_counts(page):
    canonical = page.meta.get("og:url", "").rstrip("/")
    description = page.meta.get("og:description", "")
    if canonical != PROFILES["instagram"].rstrip("/") or f"(@{HANDLE})" not in description.lower():
        raise ValueError("Instagram did not return the requested public profile")
    # Full English-language integers only. A rounded display such as 12.4K is ambiguous.
    number = r"([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
    counts = re.match(
        rf"^{number}\s+followers?,\s*{number}\s+following,\s*{number}\s+posts?\b",
        description.strip(), re.IGNORECASE,
    )
    if not counts:
        raise ValueError("Instagram did not provide exact profile counts")
    return {"followers": int(counts[1].replace(",", "")), "posts": int(counts[3].replace(",", ""))}


def tiktok_counts(page):
    try:
        detail = json.loads(page.tiktok_json)["__DEFAULT_SCOPE__"]["webapp.user-detail"]
        profile = detail["userInfo"]["user"]
        if detail["statusCode"] != 0 or profile["uniqueId"].lower() != HANDLE or profile.get("privateAccount"):
            raise ValueError
        stats = detail["userInfo"]["stats"]
        counts = {"followers": stats["followerCount"], "posts": stats["videoCount"], "likes": stats["heartCount"]}
        if any(type(value) is not int or value < 0 for value in counts.values()):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ValueError("TikTok did not provide exact counts for the requested public profile") from error
    return counts


def fetch_counts(platform):
    url = PROFILES[platform]
    request = Request(url, headers={
        "User-Agent": "NidhiPortfolio/1.0 (+https://nidhisakpal.github.io/social.html)",
        "Accept": "text/html",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urlopen(request, timeout=25) as response:
        if response.geturl().rstrip("/") != url.rstrip("/") or response.headers.get_content_type() != "text/html":
            raise ValueError("the public profile was unavailable")
        limit = 4 * 1024 * 1024
        html = response.read(limit + 1)
        if len(html) > limit:
            raise ValueError("the profile response exceeded the size limit")
        page = ProfileHTML()
        page.feed(html.decode(response.headers.get_content_charset() or "utf-8"))
        page.close()
    return tiktok_counts(page) if platform == "tiktok" else instagram_counts(page)


def read_history(path):
    if not path.exists():
        return {"handle": HANDLE, "platforms": {name: [] for name in PROFILES}}
    history = json.loads(path.read_text(encoding="utf-8"))
    try:
        if history["handle"] != HANDLE:
            raise ValueError
        for name, fields in FIELDS.items():
            rows = history["platforms"][name]
            if not isinstance(rows, list):
                raise ValueError
            previous = ""
            for row in rows:
                day = row["date"]
                if date.fromisoformat(day).isoformat() != day or day <= previous:
                    raise ValueError
                if any(type(row[field]) is not int or row[field] < 0 for field in fields):
                    raise ValueError
                previous = day
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("invalid snapshot history; keeping the original file") from error
    return history


def save_history(path, history):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False)
    tmp_path = Path(tmp.name)
    try:
        with tmp:
            json.dump(history, tmp, indent=2)
            tmp.write("\n")
        tmp_path.chmod(0o644)
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def collect(path, day):
    history = read_history(path)
    failed = False
    changed = False
    for platform in PROFILES:
        try:
            counts = fetch_counts(platform)
        except (HTTPError, URLError, HTTPException, OSError, ValueError) as error:
            print(f"{platform}: {error}. Keeping the previous snapshot.", file=sys.stderr)
            failed = True
            continue
        rows = history["platforms"][platform]
        by_day = {row["date"]: row for row in rows}
        by_day[day] = {"date": day, **counts}
        updated = [by_day[key] for key in sorted(by_day)[-MAX_SNAPSHOTS:]]
        if updated != rows:
            history["platforms"][platform] = updated
            changed = True
        print(f"{platform}: verified counts for {day}")
    if changed:
        save_history(path, history)
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="public snapshot JSON")
    args = parser.parse_args()
    try:
        sys.exit(collect(args.output, datetime.now(timezone.utc).date().isoformat()))
    except (OSError, ValueError) as error:
        sys.exit(f"Could not update the social metrics file: {error}")
