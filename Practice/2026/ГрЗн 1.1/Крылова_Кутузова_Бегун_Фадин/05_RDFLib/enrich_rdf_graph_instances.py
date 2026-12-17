"""Create a sourced enrichment of the full TikTok meme knowledge graph.

The enrichment materializes logical parent types and OWL inverse relations that
are already entailed by the ontology. It also adds a small set of source-backed
individuals for previously empty, substantive classes.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, URIRef
from rdflib.namespace import OWL, RDFS, XSD


ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "combined_readable_protege_2026_development.ttl"
DEFAULT_OUTPUT = ROOT / "combined_readable_protege_2026_enriched.ttl"

KG = Namespace("https://example.org/tiktok-kg/hierarchy#")
PILOT = Namespace("https://example.org/tiktok-kg/pilot#")
KYM_BIG5 = "https://knowyourmeme.com/memes/the-big-5-tiktok"
KYM_BUSS_IT = "https://knowyourmeme.com/memes/buss-it-challenge"
KYM_BICEP_HEART = "https://knowyourmeme.com/memes/bicep-heart-trend"
KYM_BICEP_TREND = "https://knowyourmeme.com/memes/bicep-trend"
KYM_BENDY = "https://knowyourmeme.com/memes/cause-were-playing-bendy"
KYM_TURN_IT_OFF = "https://knowyourmeme.com/memes/turn-it-off-tiktok-challenge"
KYM_ONE_PIECE = "https://knowyourmeme.com/memes/yohohoho-binkusuno-sake-by-ado"
ATLANTIC_HYPE_HOUSE = "https://www.theatlantic.com/magazine/archive/2020/12/charli-damelio-tiktok-teens/616929/"
CHECKED_AT = "2026-11-12"


def literal(graph: Graph, subject, predicate, value, datatype=None) -> None:
    graph.add((subject, predicate, Literal(value, datatype=datatype) if datatype else Literal(value)))


def add_source(graph: Graph, subject, source: str, method: str) -> None:
    literal(graph, subject, KG.sourceUrl, source)
    literal(graph, subject, KG.provenanceMethod, method)
    literal(graph, subject, KG.checkedAt, CHECKED_AT, XSD.date)


def ensure_author(graph: Graph, local_id: str, label: str, username: str, source: str):
    author = PILOT[f"author_{local_id}"]
    graph.add((author, RDF.type, KG.Author))
    literal(graph, author, RDFS.label, label)
    literal(graph, author, KG.creatorUsername, username)
    add_source(graph, author, source, "manual_public_source_enrichment")
    return author


def ensure_hashtag(graph: Graph, text: str, source: str):
    clean = text.lstrip("#")
    tag = PILOT[f"hashtag_{re.sub(r'[^a-z0-9]+', '_', clean.lower()).strip('_')}"]
    graph.add((tag, RDF.type, KG.Hashtag))
    literal(graph, tag, RDFS.label, f"#{clean}")
    literal(graph, tag, KG.hashtagText, f"#{clean}")
    add_source(graph, tag, source, "manual_public_source_enrichment")
    return tag


def add_video(graph: Graph, trend, local_id: str, handle: str, published: str, source: str, kind):
    video = PILOT[f"video_{local_id}"]
    author = ensure_author(graph, re.sub(r"[^a-z0-9]+", "_", handle.lower()).strip("_"), f"@{handle}", handle, source)
    graph.add((video, RDF.type, KG.Video))
    graph.add((video, RDF.type, kind))
    literal(graph, video, RDFS.label, f"Источник TikTok · @{handle} · {published}")
    literal(graph, video, KG.videoPublishedAt, published, XSD.date)
    literal(graph, video, KG.creatorUsername, handle)
    add_source(graph, video, source, "reported_in_public_source")
    graph.add((video, KG.videoCreatedBy, author))
    graph.add((author, KG.authorCreatedVideo, video))
    graph.add((trend, KG.trendReferencesVideo, video))
    graph.add((video, KG.videoHasTrend, trend))
    return video, author


def add_metric(graph: Graph, trend, video, local_id: str, metric: str, value: int, evidence: str) -> None:
    observation = PILOT[f"obs_{local_id}_{metric}"]
    graph.add((observation, RDF.type, KG.MetricObservation))
    literal(graph, observation, RDFS.label, f"{metric} · {value:,}".replace(",", " "))
    literal(graph, observation, KG.metricName, metric)
    literal(graph, observation, KG.metricValue, value, XSD.nonNegativeInteger)
    literal(graph, observation, KG.metricRawValue, f"> {value}")
    literal(graph, observation, KG.metricUnit, metric)
    literal(graph, observation, KG.metricScope, "historical_report_single_video")
    literal(graph, observation, KG.isLowerBound, True, XSD.boolean)
    literal(graph, observation, KG.isApproximate, False, XSD.boolean)
    literal(graph, observation, KG.metricRetrievedOn, CHECKED_AT, XSD.date)
    literal(graph, observation, KG.metricCaveat, evidence)
    add_source(graph, observation, KYM_BICEP_HEART if "bicep" in local_id else KYM_TURN_IT_OFF,
               "manual_public_kym_article_extraction")
    graph.add((observation, KG.observationForVideo, video))
    graph.add((observation, KG.observationForTrend, trend))


def materialize_existing_inferences(graph: Graph) -> None:
    """Add only RDF facts entailed by class hierarchy and inverse properties."""
    changed = True
    while changed:
        changed = False
        for instance, _, cls in list(graph.triples((None, RDF.type, None))):
            if not isinstance(cls, URIRef):
                continue
            for parent in graph.objects(cls, RDFS.subClassOf):
                if isinstance(parent, URIRef) and (instance, RDF.type, parent) not in graph:
                    graph.add((instance, RDF.type, parent))
                    changed = True

    for video, _, author in list(graph.triples((None, KG.videoCreatedBy, None))):
        graph.add((author, KG.authorCreatedVideo, video))


def repair_legacy_object_property_literal(graph: Graph) -> None:
    """Repair a legacy object-property value serialized as an IRI string."""
    predicate = KG.hashtagAssociatedWithTrend
    for subject, _, target in list(graph.triples((None, predicate, None))):
        if isinstance(target, Literal) and str(target).startswith(("http://", "https://")):
            graph.remove((subject, predicate, target))
            graph.add((subject, predicate, URIRef(str(target))))


def add_enrichment(graph: Graph) -> None:
    # New property: keeps a fandom/community connected to a trend without
    # asserting that every author who used a related hashtag is a member.
    graph.add((KG.communityAssociatedWithTrend, RDF.type, OWL.ObjectProperty))
    graph.add((KG.communityAssociatedWithTrend, RDFS.label, Literal("сообщество связано с трендом", lang="ru")))
    graph.add((KG.communityAssociatedWithTrend, RDFS.domain, KG.Community))
    graph.add((KG.communityAssociatedWithTrend, RDFS.range, KG.Trend))

    # Source-backed classifications already represented by existing trends.
    buss_it = PILOT.trend_buss_it_challenge
    graph.add((buss_it, RDF.type, KG.TransformationChallengeTrend))
    graph.add((buss_it, RDF.type, KG.ChallengeTrend))
    erika = ensure_author(graph, "erikadavila120", "@erikadavila120", "erikadavila120", KYM_BUSS_IT)
    original_buss_video = PILOT.video_6912987595630775558
    graph.add((original_buss_video, RDF.type, KG.TrendParticipationVideo))
    graph.add((original_buss_video, KG.videoCreatedBy, erika))
    graph.add((erika, KG.authorCreatedVideo, original_buss_video))
    graph.add((buss_it, KG.trendCreatedBy, erika))

    obsession = PILOT.trend_obsession_dance
    graph.add((obsession, RDF.type, KG.DanceChallengeTrend))
    graph.add((obsession, RDF.type, KG.ChallengeTrend))
    for local in [
        "video_kym_obsession_dance_2026-05-30_daproppelerbaddies_1",
        "video_kym_obsession_dance_2026-05-31_lina_sunmee_2",
    ]:
        graph.add((PILOT[local], RDF.type, KG.TrendParticipationVideo))

    big_five = PILOT.trend_the_big_5_tiktok
    graph.add((big_five, RDF.type, KG.LipSyncChallengeTrend))
    graph.add((big_five, RDF.type, KG.ChallengeTrend))
    big_five_community = PILOT.community_the_big_5_tiktok
    graph.add((big_five_community, RDF.type, KG.Community))
    literal(graph, big_five_community, RDFS.label, "The Big 5 (TikTok)")
    add_source(graph, big_five_community, KYM_BIG5, "manual_public_kym_article_extraction")
    graph.add((big_five_community, KG.communityAssociatedWithTrend, big_five))
    members = [
        ("p3rsussy", "@p3rsussy", "p3rsussy"),
        ("nardioooooo", "@nardioooooo", "nardioooooo"),
        ("ryryspam000", "@ryryspam000", "ryryspam000"),
        ("jaquelinearagonn", "@jaquelinearagonn", "jaquelinearagonn"),
        ("askaboutnathan", "@askaboutnathan", "askaboutnathan"),
    ]
    member_nodes = [ensure_author(graph, local, label, username, KYM_BIG5) for local, label, username in members]
    for author in member_nodes:
        graph.add((author, KG.authorBelongsToCommunity, big_five_community))
    for left_index, left in enumerate(member_nodes):
        for right in member_nodes[left_index + 1:]:
            graph.add((left, KG.authorCollaboratedWith, right))
            graph.add((right, KG.authorCollaboratedWith, left))
    graph.add((big_five, KG.trendCreatedBy, member_nodes[0]))
    p3_video = PILOT["video_kym_the_big_5_tiktok_2026-04-22_p3rsussy_1"]
    graph.add((p3_video, RDF.type, KG.TrendParticipationVideo))
    graph.add((p3_video, KG.videoUsesSound, PILOT.sound_the_bottom_2_by_glorb_glorb))
    graph.add((p3_video, KG.videoContainsHashtag, ensure_hashtag(graph, "lipsync", KYM_BIG5)))
    graph.add((PILOT["video_kym_the_big_5_tiktok_2026-05-23_notmejono_2"], RDF.type, KG.TrendParticipationVideo))
    commentary_video = PILOT["video_kym_the_big_5_tiktok_2026-05-25_trevorlarcom_3"]
    graph.add((commentary_video, RDF.type, KG.TrendCommentaryVideo))
    graph.add((commentary_video, KG.videoDiscussesTrend, big_five))

    parent_split = PILOT.trend_parent_split_face
    parent_tutorial = PILOT["video_kym_parent_split_face_2026-09-08_clzl3vnad2_1"]
    graph.add((parent_tutorial, RDF.type, KG.TrendCommentaryVideo))
    graph.add((parent_tutorial, KG.videoDiscussesTrend, parent_split))

    # The next five trends are harvested from KYM in the reproducible 2026
    # dataset. Their placement in these subclasses follows the definitions in
    # this ontology: a repeatable dance is a dance challenge, and the Lunch
    # format is explicitly described by KYM as an internet challenge.
    babydoll = PILOT.trend_babydoll_dance_trend
    graph.add((babydoll, RDF.type, KG.DanceChallengeTrend))
    graph.add((babydoll, RDF.type, KG.ChallengeTrend))
    for local in [
        "video_kym_babydoll_dance_trend_2026-07-24_jamiemillmusic_1",
        "video_kym_babydoll_dance_trend_2026-09-28_shelbanddyl_2",
        "video_kym_babydoll_dance_trend_2026-09-30_perrie_3",
        "video_kym_babydoll_dance_trend_2026-10-06_dadandcloshow_4",
    ]:
        graph.add((PILOT[local], RDF.type, KG.TrendParticipationVideo))

    lunch = PILOT.trend_lunch_in_my_city_trend
    graph.add((lunch, RDF.type, KG.ChallengeTrend))
    for local in [
        "video_kym_lunch_in_my_city_trend_2026-06-29_deluxeklexeats_1",
        "video_kym_lunch_in_my_city_trend_2026-07-08_sarahbetts_2",
        "video_kym_lunch_in_my_city_trend_2026-07-14_tabbymoschetti_3",
        "video_kym_lunch_in_my_city_trend_2026-09-04_b1gbimbo_4",
        "video_kym_remember_november_2026_is_coming_2026-08-28_bigbakdiskk28_1",
        "video_kym_remember_november_2026_is_coming_2026-09-07_monitorr_r_2",
        "video_kym_remember_november_2026_is_coming_2026-09-09_fatguynamedbigcheezy_3",
        "video_kym_im_feeling_tremendous_2026-09-08_lilgodd33_1",
        "video_kym_im_feeling_tremendous_2026-09-16_eiryy9_2",
        "video_kym_celebrity_lookalike_trend_star_by_face_2026-09-17_w1ld_lynxx_1",
        "video_kym_celebrity_lookalike_trend_star_by_face_2026-09-17_r_eeanne_2",
        "video_kym_celebrity_lookalike_trend_star_by_face_2026-09-18_renitence_3",
        "video_kym_celebrity_lookalike_trend_star_by_face_2026-09-18_sambrohow_4",
    ]:
        graph.add((PILOT[local], RDF.type, KG.TrendParticipationVideo))

    # Further KYM-backed cases are classified by the repeated action described
    # in their source entry. We type the already harvested videos rather than
    # creating synthetic examples.
    def classify_harvested_videos(trend, *trend_classes) -> None:
        for cls in trend_classes:
            graph.add((trend, RDF.type, cls))
        for video in graph.objects(trend, KG.trendReferencesVideo):
            graph.add((video, RDF.type, KG.TrendParticipationVideo))

    classify_harvested_videos(
        PILOT.trend_bicep_trend, KG.ChallengeTrend, KG.FitnessChallengeTrend,
    )
    classify_harvested_videos(
        PILOT.trend_universal_language_united_by_67, KG.ChallengeTrend, KG.GestureChallengeTrend,
    )
    classify_harvested_videos(
        PILOT.trend_everybody_hit_the_sea_lion, KG.ChallengeTrend,
        KG.DanceChallengeTrend, KG.LipSyncChallengeTrend,
    )
    classify_harvested_videos(
        PILOT.trend_bff4l_by_holottacheese_put_his_body_in_that_attic,
        KG.ChallengeTrend, KG.LipSyncChallengeTrend,
    )
    classify_harvested_videos(
        PILOT.trend_cause_were_playing_bendy, KG.ChallengeTrend,
        KG.ActingChallengeTrend, KG.LipSyncChallengeTrend,
    )
    classify_harvested_videos(
        PILOT.trend_more_like_a_quesadilla_guy, KG.ChallengeTrend,
        KG.ActingChallengeTrend,
    )
    classify_harvested_videos(
        PILOT.trend_skull_cap_trend, KG.ChallengeTrend,
        KG.TransformationChallengeTrend,
    )

    # Community and fandom links deliberately stop at the trend level unless a
    # source explicitly identifies a person as a member. A creator using a
    # meme format is not, by itself, evidence of membership in a fandom.
    gymtok = PILOT.community_gymtok
    graph.add((gymtok, RDF.type, KG.Community))
    literal(graph, gymtok, RDFS.label, "GymTok")
    add_source(graph, gymtok, KYM_BICEP_TREND, "manual_public_kym_article_extraction")
    graph.add((gymtok, KG.communityAssociatedWithTrend, PILOT.trend_bicep_trend))

    bendy_fandom = PILOT.fandom_bendy_and_the_ink_machine
    graph.add((bendy_fandom, RDF.type, KG.Community))
    graph.add((bendy_fandom, RDF.type, KG.Fandom))
    literal(graph, bendy_fandom, RDFS.label, "Bendy and the Ink Machine fandom")
    add_source(graph, bendy_fandom, KYM_BENDY, "manual_public_kym_series_context")
    graph.add((bendy_fandom, KG.communityAssociatedWithTrend, PILOT.trend_cause_were_playing_bendy))

    # The Atlantic describes Bryce Hall as Sway House's most famous member in
    # 2020, so this is represented as historical rather than current membership.
    sway_house = PILOT.house_sway_house
    graph.add((sway_house, RDF.type, KG.TikTokHouse))
    literal(graph, sway_house, RDFS.label, "Sway House")
    add_source(graph, sway_house, ATLANTIC_HYPE_HOUSE, "manual_public_source_enrichment")
    bryce = ensure_author(graph, "brycehall", "Bryce Hall", "brycehall", ATLANTIC_HYPE_HOUSE)
    graph.add((bryce, KG.authorPreviouslyMemberOfHouse, sway_house))
    literal(graph, bryce, KG.historicalMembershipNote, "Documented as a Sway House member in a 2020 source.")

    # A 2026 case that fills the fitness and gesture challenge classes.
    bicep = PILOT.trend_bicep_heart
    for cls in (KG.Trend, KG.Meme, KG.ChallengeTrend, KG.FitnessChallengeTrend, KG.GestureChallengeTrend):
        graph.add((bicep, RDF.type, cls))
    literal(graph, bicep, RDFS.label, "Bicep Heart Trend")
    literal(graph, bicep, KG.kymEntryUrl, KYM_BICEP_HEART)
    literal(graph, bicep, KG.trendYear, "2026", XSD.gYear)
    literal(graph, bicep, KG.trendTypeLabel, "Participatory Media")
    literal(graph, bicep, KG.trendOriginLabel, "TikTok")
    add_source(graph, bicep, KYM_BICEP_HEART, "manual_public_kym_article_extraction")
    for hashtag in ("bicepheart", "fitness", "gesture"):
        graph.add((bicep, KG.trendMentionsHashtag, ensure_hashtag(graph, hashtag, KYM_BICEP_HEART)))
    bicep_data = [
        ("bicep_heart_2026_10_31_kavithageorge", "kavithageorge", "2026-10-31", 5300000,
         "KYM reports @kavithageorge's first known Bicep Heart video received over 5.3 million views in one week.", KG.TrendParticipationVideo),
        ("bicep_heart_2026_11_01_chrisphamne", "chrisphamne", "2026-11-01", 8200000,
         "KYM reports @chrisphamne performing the trend received over 8.2 million views in five days.", KG.TrendParticipationVideo),
        ("bicep_heart_2026_11_04_brookemonk", "brookemonk_", "2026-11-04", 8300000,
         "KYM reports @brookemonk_'s tutorial on how to do the trend received over 8.3 million views in two days.", KG.TrendCommentaryVideo),
    ]
    for local, handle, published, views, evidence, kind in bicep_data:
        video, author = add_video(graph, bicep, local, handle, published, KYM_BICEP_HEART, kind)
        graph.add((bicep, KG.trendPopularizedBy, author))
        if handle == "kavithageorge":
            graph.add((bicep, KG.trendCreatedBy, author))
        if kind == KG.TrendCommentaryVideo:
            graph.add((video, KG.videoDiscussesTrend, bicep))
        add_metric(graph, bicep, video, local, "views", views, evidence)

    # A source explicitly describes this as an acting challenge.
    turn_it_off = PILOT.trend_turn_it_off_tiktok_challenge
    for cls in (KG.Trend, KG.Meme, KG.ChallengeTrend, KG.ActingChallengeTrend):
        graph.add((turn_it_off, RDF.type, cls))
    literal(graph, turn_it_off, RDFS.label, "Turn It Off TikTok Challenge")
    literal(graph, turn_it_off, KG.kymEntryUrl, KYM_TURN_IT_OFF)
    literal(graph, turn_it_off, KG.trendYear, "2021", XSD.gYear)
    literal(graph, turn_it_off, KG.trendTypeLabel, "Participatory Media, Social Game")
    literal(graph, turn_it_off, KG.trendOriginLabel, "TikTok")
    add_source(graph, turn_it_off, KYM_TURN_IT_OFF, "manual_public_kym_article_extraction")
    turn_video, turn_author = add_video(
        graph, turn_it_off, "turn_it_off_2021_05_29_saracarstens", "saracarstens", "2021-05-29",
        KYM_TURN_IT_OFF, KG.TrendParticipationVideo,
    )
    graph.add((turn_it_off, KG.trendPopularizedBy, turn_author))
    add_metric(
        graph, turn_it_off, turn_video, "turn_it_off_2021_05_29_saracarstens", "views", 4400000,
        "KYM describes @saracarstens's May 29, 2021 video as the earliest known fake-crying video over the sound and reports over 4.4 million views in under a month.",
    )

    # Fandom is connected to a trend only when the KYM entry explicitly places
    # the trend in the One Piece series; it does not claim author membership.
    one_piece = PILOT.fandom_one_piece
    graph.add((one_piece, RDF.type, KG.Community))
    graph.add((one_piece, RDF.type, KG.Fandom))
    literal(graph, one_piece, RDFS.label, "One Piece fandom")
    add_source(graph, one_piece, KYM_ONE_PIECE, "manual_public_kym_article_extraction")
    graph.add((one_piece, KG.communityAssociatedWithTrend, PILOT.trend_yohohoho_binkusuno_sake))

    # The graph already contains Charli D'Amelio and a Renegade video. The
    # historical affiliation is represented explicitly rather than as current.
    hype_house = PILOT.house_hype_house
    graph.add((hype_house, RDF.type, KG.TikTokHouse))
    literal(graph, hype_house, RDFS.label, "Hype House")
    add_source(graph, hype_house, ATLANTIC_HYPE_HOUSE, "manual_public_source_enrichment")
    charli = PILOT.author_charlidamelio
    graph.add((charli, KG.authorPreviouslyMemberOfHouse, hype_house))
    literal(graph, charli, KG.historicalMembershipNote, "Briefly affiliated with Hype House in 2020.")
    add_source(graph, charli, ATLANTIC_HYPE_HOUSE, "manual_public_source_enrichment")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    graph = Graph()
    graph.parse(args.input, format="turtle")
    graph.bind("kg", KG)
    graph.bind("pilot", PILOT)
    repair_legacy_object_property_literal(graph)
    materialize_existing_inferences(graph)
    add_enrichment(graph)
    materialize_existing_inferences(graph)
    graph.serialize(destination=args.output, format="turtle")
    print(f"Wrote {args.output}")
    print(f"Triples: {len(graph)}")


if __name__ == "__main__":
    main()
