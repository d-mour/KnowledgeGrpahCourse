import hashlib
import json
import re
from pathlib import Path
from rdflib import Graph, Namespace, Literal, RDF, RDFS, OWL

OUT = Path(__file__).resolve().parent
ROOT = OUT / "data"
NS = Namespace("https://w3id.org/ml-atlas/simple#")


def family(key):
    prefixes = [
        ("dinov2", "DINOv2"),
        ("dinov3", "DINOv3"),
        ("siglip2", "SigLIP 2"),
        ("pe_", "Perception Encoder"),
        ("aimv2", "AIMv2"),
        ("clip", "CLIP"),
        ("vjepa21", "V-JEPA 2.1"),
        ("vjepa2", "V-JEPA 2"),
        ("videomae", "VideoMAE"),
        ("sam31", "SAM 3.1"),
        ("sam3", "SAM 3"),
        ("sam2", "SAM 2.1"),
        ("grounding_dino", "Grounding DINO"),
        ("owlv2", "OWLv2"),
        ("internvideo2", "InternVideo2"),
        ("internvideo3", "InternVideo3"),
        ("qwen_embedding", "Qwen3-VL Embedding"),
        ("qwen25", "Qwen2.5-VL"),
        ("qwen35", "Qwen3.5"),
        ("qwen3", "Qwen3-VL"),
        ("internvl35", "InternVL3.5"),
        ("smolvlm2", "SmolVLM2"),
        ("gemma4", "Gemma 4"),
    ]
    return next(label for prefix, label in prefixes if key.startswith(prefix))


def stable(value):
    return hashlib.sha256(str(value).encode()).hexdigest()[:20]


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text("utf-8"))


def main():
    g = Graph().parse(OUT / "schema.owl", format="xml")
    references = read("references")

    def node(key, cls, label, row=None):
        u = NS[key]
        g.add((u, RDF.type, OWL.NamedIndividual))
        g.add((u, RDF.type, NS[cls]))
        g.add((u, RDFS.label, Literal(label)))
        if row is not None:
            g.add(
                (
                    u,
                    NS.originalRecord,
                    Literal(json.dumps(row, ensure_ascii=False, sort_keys=True)),
                )
            )
        return u

    def data(u, key, value):
        if value is not None:
            g.add((u, NS[key], Literal(value)))

    def link(u, key, v):
        g.add((u, NS[key], v))

    models = read("models")
    datasets = read("datasets")
    papers = read("papers")
    evaluations = read("reported_evaluations")
    relations = read("overlaps")
    fams = {
        f: NS["family_" + re.sub("[^a-z0-9]+", "_", f.lower()).strip("_")]
        for f in sorted(set(family(m["key"]) for m in models))
    }
    for f, u in fams.items():
        node(str(u).split("#")[1], "Family", f)
    for p in papers:
        u = node("paper_" + stable(p["id"]), "Paper", p["title"], p)
        for target, src in [
            ("sourceURL", "id"),
            ("authors", "authors"),
            ("published", "published"),
            ("updated", "updated"),
            ("evidenceFile", "evidence_path"),
        ]:
            data(u, target, p.get(src))
    for m in models:
        u = node("model_" + m["key"], "Model", m["repo_id"].split("/")[-1], m)
        link(u, "inFamily", fams[family(m["key"])])
        for target, src in [
            ("task", "task"),
            ("architecture", "architecture_curated"),
            ("repository", "repo_id"),
            ("revision", "revision"),
            ("parameters", "params_from_hub"),
            ("bf16WeightsGiB", "bf16_weights_only_gib"),
            ("priority", "local_priority"),
            ("status", "local_inference_status"),
            ("trainingData", "training_data_curated"),
            ("sourceURL", "source_url"),
            ("evidenceFile", "evidence_path"),
            ("note", "notes"),
        ]:
            data(u, target, m.get(src))
        data(u, "license", m.get("license_name") or m.get("license_declared"))
        data(u, "access", str(m.get("gated")))
        for prop, target in references["model_" + m["key"]].items():
            link(u, prop, NS[target])
    for d in datasets:
        u = node("dataset_" + d["key"], "Dataset", d["key"], d)
        for target, src in [
            ("task", "task"),
            ("split", "planned_split"),
            ("metric", "metric"),
            ("sourceURL", "primary_source"),
            ("note", "notes"),
            ("mediaDownloaded", "media_downloaded"),
            ("revision", "hf_revision"),
        ]:
            data(u, target, d.get(src))
        data(
            u,
            "status",
            "training_corpus"
            if d["key"] in ["lvd142m", "lvd1689m", "webli"]
            else "evaluation_dataset",
        )
    sources = read("sources")
    for i, e in enumerate(evaluations, 1):
        u = node(
            f"evaluation_{i:03}",
            "PublishedResult",
            f"{e['model_key']} / {e['dataset']}: {e['value']} {e['unit']}",
            e,
        )
        model = NS["model_" + e["model_key"]]
        dataset = NS["dataset_" + e["dataset"]]
        link(u, "aboutModel", model)
        link(u, "onDataset", dataset)
        link(model, "hasPublishedResult", u)
        for target, src in [
            ("split", "split"),
            ("metric", "metric"),
            ("value", "value"),
            ("unit", "unit"),
            ("verifiedLocally", "verified_locally"),
            ("protocolStatus", "protocol_status"),
            ("evidenceFile", "evidence_path"),
            ("note", "notes"),
        ]:
            data(u, target, e.get(src))
        data(u, "status", "author_reported")
        data(u, "sourceURL", sources.get(e["evidence_path"].replace("\\", "/")))
    for i, r in enumerate(relations, 1):
        if r["relation"] == "reported_evaluation":
            continue
        training = r["relation"] == "reported_pretraining"
        u = node(
            ("training_claim_" if training else "proposal_") + f"{i:03}",
            "TrainingClaim" if training else "PlannedExperiment",
            r["model"] + " / " + r["dataset"],
            r,
        )
        model = NS["model_" + r["model"]]
        dataset = NS["dataset_" + r["dataset"]]
        link(u, "aboutModel", model)
        link(u, "onDataset", dataset)
        link(model, "hasTrainingClaim" if training else "hasPlannedExperiment", u)

        data(u, "status", "author_training_claim" if training else "planned")
        data(u, "scope", r["scope"])
        data(u, "note", r["note"])
        src = r["source"]
        data(u, "sourceURL" if src.startswith("http") else "evidenceFile", src)

    A = NS
    groups = {
        "ImageTask": "image_classification image_text_retrieval image_reasoning_qa document_qa chart_qa semantic_segmentation depth_estimation object_detection long_tail_detection",
        "VideoTask": "video_object_segmentation video_action_classification temporal_action_classification fine_grained_action_classification video_text_retrieval video_qa temporal_video_qa",
        "SpatialTask": "semantic_segmentation depth_estimation object_detection long_tail_detection video_object_segmentation concept_segmentation",
        "VisionLanguageTask": "image_text_retrieval video_text_retrieval image_reasoning_qa document_qa chart_qa video_qa temporal_video_qa",
    }
    for group, keys in groups.items():
        for key in keys.split():
            cls = A["".join(w.title() for w in key.split("_")) + "Task"]
            task = A["task_" + key]
            g.add((task, RDF.type, OWL.NamedIndividual))
            g.add((task, RDF.type, cls))
    for kind in (A.PlannedExperiment, A.PublishedResult):
        for record in list(g.subjects(RDF.type, kind)):
            dataset = g.value(record, A.onDataset)
            task = A["task_" + str(g.value(dataset, A.task))]
            assert (task, RDF.type, OWL.NamedIndividual) in g
            g.add((record, A.targetsTask, task))
    assert len(g) == 4942, len(g)
    g.serialize(OUT / "ML_Atlas.owl", format="xml")
    g.serialize(OUT / "ML_Atlas.ttl", format="turtle")
    print(len(g), "троек")


if __name__ == "__main__":
    main()
