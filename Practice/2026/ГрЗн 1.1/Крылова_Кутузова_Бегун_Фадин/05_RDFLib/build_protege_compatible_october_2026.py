"""Extend the user's Protégé ontology with sourced 2026 KYM candidates.

This script deliberately reuses the ontology namespace and vocabulary from
combined_readable_protege.ttl. It does not declare an alternative schema.
"""

import argparse
import hashlib
import re
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, URIRef
from rdflib.namespace import OWL, RDFS, XSD

from october_2026_kym_tiktok_graph import TRENDS
from meme_development_2026 import DEVELOPMENT_TRENDS


ROOT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = ROOT / "combined_readable_protege_2026_development.ttl"

KG = Namespace("https://example.org/tiktok-kg/hierarchy#")
PILOT = Namespace("https://example.org/tiktok-kg/pilot#")
ALL_TRENDS = [*TRENDS, *DEVELOPMENT_TRENDS]


def safe_id(value: str) -> str:
    """Make a readable, stable, ASCII-safe local name."""
    normalized = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return normalized or f"item_{hashlib.sha1(value.encode('utf-8')).hexdigest()[:8]}"


def literal(graph: Graph, subject, predicate, value, datatype=None):
    graph.add((subject, predicate, Literal(value, datatype=datatype) if datatype else Literal(value)))


def add_author(graph: Graph, handle: str, source_url: str):
    author = PILOT[f"author_{safe_id(handle.lstrip('@'))}"]
    graph.add((author, RDF.type, KG.Author))
    literal(graph, author, RDFS.label, f"@{handle.lstrip('@')}")
    literal(graph, author, KG.creatorUsername, handle.lstrip("@"))
    literal(graph, author, KG.sourceUrl, source_url)
    literal(graph, author, KG.provenanceMethod, "public_kym_article_reference")
    return author


def add_hashtag(graph: Graph, text: str, source_url: str):
    normalized = text if text.startswith("#") else f"#{text}"
    hashtag = PILOT[f"hashtag_{safe_id(normalized.lstrip('#'))}"]
    graph.add((hashtag, RDF.type, KG.Hashtag))
    literal(graph, hashtag, RDFS.label, normalized)
    literal(graph, hashtag, KG.hashtagText, normalized)
    literal(graph, hashtag, KG.sourceUrl, source_url)
    literal(graph, hashtag, KG.provenanceMethod, "public_kym_article_reference")
    return hashtag


def add_sound(graph: Graph, title: str, source_url: str):
    sound = PILOT[f"sound_{safe_id(title)}"]
    graph.add((sound, RDF.type, KG.Sound))
    literal(graph, sound, RDFS.label, title)
    literal(graph, sound, KG.sourceUrl, source_url)
    literal(graph, sound, KG.provenanceMethod, "public_kym_article_reference")
    return sound


def metric_operator(evidence: str) -> tuple[bool, bool]:
    lower_bound = bool(re.search(r"\b(over|more than)\b", evidence, flags=re.I))
    approximate = bool(re.search(r"\b(about|approximately|roughly)\b", evidence, flags=re.I))
    return lower_bound, approximate


def metric_label(metric: str, value: int, lower_bound: bool, trend_label: str, handle: str | None) -> str:
    ru_name = {"views": "Просмотры", "likes": "Лайки", "comments": "Комментарии", "soundUses": "Видео с оригинальным звуком"}.get(metric, metric)
    qualifier = "не менее " if lower_bound else ""
    owner = f" (@{handle})" if handle else ""
    return f"{ru_name}{owner} · {trend_label} · {qualifier}{value:,}".replace(",", " ")


def build_graph(base_file: Path) -> Graph:
    graph = Graph()
    graph.parse(base_file, format="turtle")
    graph.bind("kg", KG)
    graph.bind("pilot", PILOT)

    # A meme is a first-class kind of trend. It deliberately is not disjoint
    # from challenge subclasses: one meme can spread as a challenge.
    graph.add((KG.Meme, RDF.type, OWL.Class))
    graph.add((KG.Meme, RDFS.subClassOf, KG.Trend))
    graph.add((KG.Meme, RDFS.label, Literal("Мем", lang="ru")))
    graph.add((KG.Meme, RDFS.comment, Literal("Мем — разновидность интернет-тренда; может распространяться в том числе в формате челленджа.", lang="ru")))

    for item in ALL_TRENDS:
        trend = PILOT[f"trend_{safe_id(item['slug'])}"]
        graph.add((trend, RDF.type, KG.Trend))
        graph.add((trend, RDF.type, KG.Meme))
        literal(graph, trend, RDFS.label, item["label"])
        literal(graph, trend, KG.kymEntryUrl, item["source"])
        literal(graph, trend, KG.sourceUrl, item["source"])
        literal(graph, trend, KG.provenanceMethod, "manual_public_kym_article_extraction")
        literal(graph, trend, KG.checkedAt, "2026-11-04", XSD.date)
        if item.get("kym_year") is not None:
            literal(graph, trend, KG.trendYear, str(item["kym_year"]), XSD.gYear)
        if item.get("kym_type"):
            literal(graph, trend, KG.trendTypeLabel, item["kym_type"])
        if item.get("origin"):
            literal(graph, trend, KG.trendOriginLabel, item["origin"])

        for note in item.get("notes", []):
            literal(graph, trend, KG.metricCaveat, note)

        authors = {}
        for handle, role in item.get("people", []):
            author = add_author(graph, handle, item["source"])
            authors[handle.lstrip("@").lower()] = author
            if "central" in role or "originating" in role or "creator" in role:
                graph.add((trend, KG.trendPopularizedBy, author))

        for tag in item.get("keys", []):
            hashtag = add_hashtag(graph, tag, item["source"])
            graph.add((trend, KG.trendMentionsHashtag, hashtag))

        for title in item.get("sounds", []):
            sound = add_sound(graph, title, item["source"])
            graph.add((trend, KG.trendUsesSound, sound))

        for index, (observed, metric, value, evidence) in enumerate(item["metrics"], start=1):
            handle_match = re.search(r"@([\w.×]+)", evidence)
            handle = handle_match.group(1) if handle_match else None
            lower_bound, approximate = metric_operator(evidence)
            observation = PILOT[f"obs_{safe_id(item['slug'])}_{observed}_{metric}_{index}"]

            graph.add((observation, RDF.type, KG.MetricObservation))
            literal(graph, observation, RDFS.label, metric_label(metric, value, lower_bound, item["label"], handle))
            literal(graph, observation, KG.metricName, metric)
            literal(graph, observation, KG.metricValue, value, XSD.nonNegativeInteger)
            literal(graph, observation, KG.metricRawValue, f"> {value}" if lower_bound else str(value))
            literal(graph, observation, KG.metricUnit, metric)
            literal(graph, observation, KG.isLowerBound, lower_bound, XSD.boolean)
            literal(graph, observation, KG.isApproximate, approximate, XSD.boolean)
            literal(graph, observation, KG.metricRetrievedOn, "2026-11-04", XSD.date)
            literal(graph, observation, KG.sourceUrl, item["source"])
            literal(graph, observation, KG.provenanceMethod, "manual_public_kym_article_extraction")
            literal(graph, observation, KG.metricCaveat, evidence)

            if metric == "soundUses":
                literal(graph, observation, KG.metricScope, "historical_report_trend_sound")
                graph.add((observation, KG.observationForTrend, trend))
                continue

            literal(graph, observation, KG.metricScope, "historical_report_single_video")
            if not handle:
                graph.add((observation, KG.observationForTrend, trend))
                continue

            handle_key = handle.lower()
            author = authors.get(handle_key) or add_author(graph, handle, item["source"])
            video = PILOT[f"video_kym_{safe_id(item['slug'])}_{observed}_{safe_id(handle)}_{index}"]
            graph.add((video, RDF.type, KG.Video))
            literal(graph, video, RDFS.label, f"KYM TikTok example · {item['label']} · @{handle} · {observed}")
            literal(graph, video, KG.creatorUsername, handle)
            literal(graph, video, KG.videoPublishedAt, observed, XSD.date)
            literal(graph, video, KG.sourceUrl, item["source"])
            literal(graph, video, KG.provenanceMethod, "reported_in_public_kym_article")
            graph.add((video, KG.videoCreatedBy, author))
            graph.add((trend, KG.trendReferencesVideo, video))
            graph.add((observation, KG.observationForVideo, video))

    return graph


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", type=Path, required=True, help="Existing Protégé-compatible Turtle graph")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Combined Turtle output path")
    args = parser.parse_args()

    graph = build_graph(args.base)
    graph.serialize(destination=args.output, format="turtle")
    print(f"Wrote {args.output}")
    print(f"Triples: {len(graph)}")
    print(f"New trends: {len(ALL_TRENDS)}")
