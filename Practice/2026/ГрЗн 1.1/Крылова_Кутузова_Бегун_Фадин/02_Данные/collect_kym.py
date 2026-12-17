"""Collect source-attested metadata for TikTok posts embedded in the KG's KYM entries."""

import argparse
import csv
import json
import re
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from rdflib import Graph, Namespace, RDF, RDFS, URIRef

KG = Namespace("https://example.org/tiktok-kg/hierarchy#")
VIDEO_URL = re.compile(r"/@([^/]+)/video/(\d+)/?")
EXCLUDED = {"7672970492302724366", "7181916221204368645"}
FIELDS = ("video_id", "handle", "video_url", "trend_id", "kym_url",
          "sound_id", "sound_title", "sound_url", "hashtags_json")


def article_embeds(html, trend, source):
    if isinstance(html, bytes):
        html = html.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    visited = set()
    for block in soup.select("blockquote.tiktok-embed[cite]"):
        url = urlsplit(block["cite"])
        match = VIDEO_URL.fullmatch(url.path)
        if url.hostname != "www.tiktok.com" or not match:
            continue
        handle, video = match.groups()
        if video in visited or video in EXCLUDED:
            continue
        tags, sounds = set(), {}
        for link in block.select("a[href]"):
            ref = urlsplit(link["href"])
            if ref.hostname != "www.tiktok.com":
                continue
            if ref.path.startswith("/tag/"):
                tags.add(unquote(ref.path.removeprefix("/tag/")).casefold())
            elif ref.path.startswith("/music/"):
                sound_id = re.search(r"-(\d+)/?$", ref.path)
                if sound_id:
                    sounds[sound_id[1]] = (
                        link.get_text(" ", strip=True).removeprefix("♬").strip(),
                        f"https://www.tiktok.com{ref.path}",
                    )
        if len(sounds) > 1 or not (tags or sounds):
            continue
        visited.add(video)
        sound, (title, sound_url) = next(iter(sounds.items()), ("", ("", "")))
        yield dict(zip(FIELDS, (video, handle, f"https://www.tiktok.com{url.path}",
                               trend, source, sound, title, sound_url,
                               json.dumps(sorted(tags), ensure_ascii=False))))


def collect(entry, cache):
    trend, source = entry
    path = cache / f"{trend}.html"
    try:
        if path.is_file():
            html = path.read_bytes()
        else:
            html = subprocess.check_output(
                ["curl", "--fail", "--location", "--silent", "--show-error",
                 "--max-time", "20", source], stderr=subprocess.PIPE,
            )
            path.write_bytes(html)
        rows = list(article_embeds(html, trend, source))
        status = "ok" if rows else "no_supported_embeds"
        return rows, (trend, source, status, len(rows))
    except subprocess.CalledProcessError as error:
        message = error.stderr.decode("utf-8", errors="replace").strip()
        return [], (trend, source, message or f"curl exit {error.returncode}", 0)
    except (OSError, ValueError) as error:
        return [], (trend, source, f"{type(error).__name__}: {error}", 0)


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--previous-csv", type=Path, help="Verified earlier snapshot to retain")
    parser.add_argument("--offline", action="store_true", help="Use archived pages and the prior coverage log")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    g = Graph().parse(args.graph, format="turtle")
    entries = sorted({
        (str(trend).split("#trend_", 1)[1], str(source))
        for trend, source in g.subject_objects(KG.kymEntryUrl)
        if isinstance(trend, URIRef) and "#trend_" in str(trend)
        and (trend, RDF.type, KG.Trend) in g
        and re.fullmatch(r"https://knowyourmeme\.com/memes/(?:[A-Za-z0-9_-]+/)?[A-Za-z0-9_-]+/?", str(source))
    })
    all_rows, coverage = [], []
    previous_coverage = {}
    coverage_path = args.output_dir / "collection_coverage.csv"
    if args.offline and coverage_path.is_file():
        with coverage_path.open(encoding="utf-8") as source:
            previous_coverage = {r["trend_id"]: r["status"] for r in csv.DictReader(source)}

    def read_entry(entry):
        trend, source = entry
        if args.offline and not (args.cache / f"{trend}.html").is_file():
            return [], (trend, source, previous_coverage.get(trend, "no_cached_page"), 0)
        return collect(entry, args.cache)

    with ThreadPoolExecutor(max_workers=4) as pool:
        for rows, audit in pool.map(read_entry, entries):
            all_rows.extend(rows)
            coverage.append(audit)
            print(audit[0], audit[2], audit[3], flush=True)
    by_video = defaultdict(list)
    for row in all_rows:
        by_video[row["video_id"]].append(row)
    if args.previous_csv:
        known_entries = set(entries)
        with args.previous_csv.open(encoding="utf-8") as previous:
            for row in csv.DictReader(previous):
                if (row["trend_id"], row["kym_url"]) in known_entries and row["video_id"] not in by_video:
                    by_video[row["video_id"]].append(row)
    unique, ambiguous = [], []
    for _, group in sorted(by_video.items()):
        if len({r["trend_id"] for r in group}) != 1 or len({r["sound_id"] for r in group if r["sound_id"]}) > 1:
            ambiguous.extend(group)
        else:
            unique.append(max(group, key=lambda r: (bool(r["sound_id"]), len(json.loads(r["hashtags_json"])))))
    for name, rows in (("expanded_video_metadata.csv", unique), ("ambiguous_article_mentions.csv", ambiguous)):
        write_csv(args.output_dir / name, FIELDS, ([r[f] for f in FIELDS] for r in rows))
    write_csv(args.output_dir / "collection_coverage.csv",
              ("trend_id", "kym_url", "status", "records"), coverage)
    counts = Counter(r["trend_id"] for r in unique)
    print(f"Pages {len(entries)} | labels {len(counts)} | unique video IDs {len(unique)} "
          f"| ambiguous IDs {len({r['video_id'] for r in ambiguous})}", flush=True)
    print(counts.most_common(), flush=True)


if __name__ == "__main__":
    main()
