"""Read a person's own export of their own activity.

Supported: the DriftGauge JSON and CSV formats, an X/Twitter archive `tweets.js`, and a
Mastodon `outbox.json`. Reposts and boosts are other people's content and are dropped
here, before anything is analysed. Replies keep only the user's own words.
"""

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime


class ImportError_(ValueError):
    """The file could not be read as a supported personal export."""


@dataclass
class Item:
    occurred_at: datetime
    text: str
    engagement: int = 0


@dataclass
class Parsed:
    source: str
    items: list[Item]
    excluded_third_party: int = 0


def _when(value: str) -> datetime:
    value = str(value).strip()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            try:
                parsed = datetime.strptime(value, "%a %b %d %H:%M:%S %z %Y")
            except ValueError as exc:
                raise ImportError_("A post has a date that could not be read.") from exc
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def _int(value) -> int:
    try:
        return max(int(float(value or 0)), 0)
    except (TypeError, ValueError):
        return 0


def _generic(rows: list[dict], source: str) -> Parsed:
    out = Parsed(source, [])
    for row in rows:
        if not isinstance(row, dict) or "created_at" not in row:
            raise ImportError_("Each post needs a created_at date.")
        kind = str(row.get("kind", "post")).lower()
        if kind in ("repost", "boost", "retweet", "share") or row.get("author_is_self") is False:
            out.excluded_third_party += 1
            continue
        out.items.append(Item(
            _when(row["created_at"]), str(row.get("text", "")),
            _int(row.get("likes")) + _int(row.get("replies")) + _int(row.get("shares")),
        ))
    return out


def _twitter(text: str) -> Parsed:
    body = text[text.index("["):]
    out = Parsed("x_archive", [])
    for entry in json.loads(body):
        tweet = entry.get("tweet", entry)
        full = tweet.get("full_text", tweet.get("text", ""))
        if full.startswith("RT @") or "retweeted_status" in tweet:
            out.excluded_third_party += 1
            continue
        out.items.append(Item(
            _when(tweet["created_at"]), full,
            _int(tweet.get("favorite_count")) + _int(tweet.get("retweet_count")),
        ))
    return out


def _mastodon(data: dict) -> Parsed:
    out = Parsed("mastodon_outbox", [])
    for activity in data.get("orderedItems", []):
        obj = activity.get("object")
        if activity.get("type") != "Create" or not isinstance(obj, dict):
            out.excluded_third_party += 1  # Announce = boost of someone else's post
            continue

        def total(name: str, obj=obj) -> int:
            value = obj.get(name)
            return _int(value.get("totalItems")) if isinstance(value, dict) else 0

        out.items.append(Item(
            _when(obj.get("published", activity.get("published", ""))), obj.get("content", ""),
            total("likes") + total("shares") + total("replies"),
        ))
    return out


def parse(raw: bytes, filename: str = "") -> Parsed:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportError_("The file is not UTF-8 text.") from exc
    stripped = text.lstrip()
    try:
        if re.match(r"window\.YTD\.tweets?\.part\d+\s*=", stripped):
            return _twitter(stripped)
        if stripped.startswith(("{", "[")):
            data = json.loads(stripped)
            if isinstance(data, dict) and "orderedItems" in data:
                return _mastodon(data)
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return _generic(data["items"], str(data.get("source", "driftgauge_json"))[:32])
            if isinstance(data, list):
                return _generic(data, "driftgauge_json")
            raise ImportError_("This JSON file is not a supported export.")
        if filename.lower().endswith(".csv") or "created_at" in stripped.split("\n", 1)[0]:
            return _generic(list(csv.DictReader(io.StringIO(text))), "driftgauge_csv")
    except ImportError_:
        raise
    except (json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ImportError_("The file could not be read as a supported export.") from exc
    raise ImportError_("Unsupported file. Use a DriftGauge JSON or CSV, tweets.js or outbox.json.")
