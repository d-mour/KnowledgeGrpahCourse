"""Attach source-attested video metadata to a separate RDF snapshot."""

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from rdflib import Graph, Literal, Namespace, RDF, RDFS

KG = Namespace("https://example.org/tiktok-kg/hierarchy#")
PILOT = Namespace("https://example.org/tiktok-kg/pilot#")


def numeric_video_ids(graph, video):
    for value in graph.objects(video, KG.externalId):
        if str(value).isdigit():
            yield str(value)
    values = [str(video), *(str(v) for v in graph.objects(video, KG.contentUrl))]
    for value in values:
        match = re.search(r"(?:[#]video_|/video/|/embed/v2/)(\d+)(?:[/?#]|$)", value)
        if match:
            yield match[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("Use a separate output graph.")
    g = Graph().parse(args.input, format="turtle")
    g.bind("kg", KG)
    g.bind("pilot", PILOT)
    before = len(g)
    video_index = defaultdict(set)
    for video in g.subjects(RDF.type, KG.Video):
        for video_id in numeric_video_ids(g, video):
            video_index[video_id].add(video)
    tag_index = {}
    for tag, value in sorted(g.subject_objects(KG.hashtagText)):
        tag_index.setdefault(str(value).lstrip("#").casefold(), tag)
    matched = set()
    with args.dataset.open(encoding="utf-8", newline="") as dataset:
        for row in csv.DictReader(dataset):
            video_id = row["video_id"]
            existing = video_index[video_id]
            video = min(existing, key=str) if existing else PILOT[f"video_{video_id}"]
            if existing:
                matched.add(video_id)
            trend = PILOT[f"trend_{row['trend_id']}"]
            assert (trend, RDF.type, KG.Trend) in g
            if not existing:
                g.add((video, RDF.type, KG.Video))
                g.add((video, RDFS.label, Literal(f"@{row['handle']} · {video_id}")))
            g.add((video, KG.externalId, Literal(video_id)))
            g.add((video, KG.contentUrl, Literal(row["video_url"])))
            g.add((video, KG.sourceUrl, Literal(row["kym_url"])))
            g.add((video, KG.creatorUsername, Literal(row["handle"])))
            g.add((trend, KG.trendReferencesVideo, video))
            if row["sound_id"]:
                sound = PILOT[f"sound_tiktok_{row['sound_id']}"]
                g.add((sound, RDF.type, KG.Sound))
                g.add((sound, RDFS.label, Literal(row["sound_title"])))
                g.add((sound, KG.sourceUrl, Literal(row["sound_url"])))
                g.add((video, KG.videoUsesSound, sound))
            for name in json.loads(row["hashtags_json"]):
                tag = tag_index.get(name, PILOT[f"hashtag_tiktok_{quote(name, safe='')}"])
                g.add((tag, RDF.type, KG.Hashtag))
                if name not in tag_index:
                    g.add((tag, RDFS.label, Literal(f"#{name}")))
                    g.add((tag, KG.hashtagText, Literal(f"#{name}")))
                g.add((video, KG.videoContainsHashtag, tag))
    g.serialize(destination=args.output, format="turtle")
    print(f"RDF triples {before} → {len(g)} | matched existing TikTok IDs {len(matched)}")
    for relation in (KG.videoUsesSound, KG.videoContainsHashtag):
        print(str(relation).split("#")[-1], len(set(g.subjects(relation, None))))


if __name__ == "__main__":
    main()
