"""Extract TikTok IDs, music IDs, and hashtags from five KYM entries."""

import argparse
import csv
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import urlopen

from bs4 import BeautifulSoup


ENTRIES = {
    "babydoll": ("babydoll-dance-trend", "babydoll_dance_trend"),
    "bicep": ("bicep-trend", "bicep_trend"),
    "boo": ("boo-trend", "boo_trend"),
    "skull": ("skull-cap-trend", "skull_cap_trend"),
    "universal": ("universal-language-united-by-67", "universal_language_united_by_67"),
}

# A piano cover is background for the dance story. The 2022 bicep video
# is a precursor that KYM explicitly places outside the current trend.
EXCLUDE = {"7672970492302724366", "7181916221204368645"}
FIELDS = ("video_id", "handle", "video_url", "trend_id", "kym_url",
          "sound_id", "sound_title", "sound_url", "hashtags_json")


def extract(html, slug, trend_id):
    source = f"https://knowyourmeme.com/memes/{slug}"
    soup = BeautifulSoup(html, "html.parser")
    for embed in soup.select("blockquote.tiktok-embed"):
        video_url = embed.get("cite", "")
        match = re.fullmatch(r"https://www\.tiktok\.com/@([^/]+)/video/(\d+)", video_url)
        if match is None:
            continue
        handle, video_id = match.groups()
        if video_id in EXCLUDE:
            continue
        hashtags = set()
        sounds = set()
        for link in embed.select("a[href]"):
            url = urlsplit(link["href"])
            if url.hostname != "www.tiktok.com":
                continue
            if url.path.startswith("/tag/"):
                hashtags.add(unquote(url.path.removeprefix("/tag/")).casefold())
            elif url.path.startswith("/music/"):
                sound_id = re.search(r"-(\d+)$", url.path)
                if sound_id:
                    sounds.add((sound_id.group(1), link.get_text(" ", strip=True)
                                .removeprefix("♬").strip(), f"https://www.tiktok.com{url.path}"))
        if len(sounds) > 1:
            raise ValueError(f"Ambiguous soundtrack metadata for {video_id}")
        if not sounds and not hashtags:
            continue
        sound_id, sound_title, sound_url = next(iter(sounds), ("", "", ""))
        yield dict(zip(FIELDS, (video_id, handle, video_url, trend_id, source,
                                sound_id, sound_title, sound_url,
                                json.dumps(sorted(hashtags), ensure_ascii=False))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html-dir", type=Path, help="Optional directory of saved KYM HTML pages")
    parser.add_argument("--output", type=Path, default=Path("pilot_video_metadata.csv"))
    args = parser.parse_args()
    records = {}
    for key, (slug, trend_id) in ENTRIES.items():
        if args.html_dir:
            html = (args.html_dir / f"{key}.html").read_text(encoding="utf-8")
        else:
            with urlopen(f"https://knowyourmeme.com/memes/{slug}", timeout=20) as response:
                html = response.read()
        rows = list(extract(html, slug, trend_id))
        if not rows:
            raise ValueError(f"No verifiable TikTok metadata at {slug}")
        for row in rows:
            video_id = row["video_id"]
            if video_id in records and records[video_id] != row:
                raise ValueError(f"Conflicting records for TikTok ID {video_id}")
            records[video_id] = row
        print(f"{trend_id}: {len(rows)} extracts")
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(sorted(records.values(), key=lambda row: row["video_id"]))
    print(f"Unique videos: {len(records)}")


if __name__ == "__main__":
    main()
