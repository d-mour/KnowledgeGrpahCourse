"""Compare unsupervised clustering of the video–feature graph."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA, TruncatedSVD
from sklearn.feature_extraction import DictVectorizer
from sklearn.metrics import adjusted_rand_score
from sklearn.preprocessing import normalize

from compare_graph_models import SEED, features, name_filter, read_csv


def cluster_graph(metadata, is_name, n_clusters):
    encoder = DictVectorizer()
    x = encoder.fit_transform([features(row, is_name) for row in metadata.itertuples(index=False)])
    counts = np.asarray(x.sum(axis=0)).ravel()
    columns = encoder.get_feature_names_out()
    relation_weight = np.array([3 if col.startswith("id:") else 1.5 if col.startswith("title:")
                                else 1 for col in columns])
    idf = np.log1p(len(metadata) / np.maximum(counts, 1))
    weight = np.sqrt(relation_weight) * (idf / idf.max()) ** 0.7
    weighted = normalize(x.multiply(weight).tocsr())
    embedding = TruncatedSVD(n_components=min(96, x.shape[1] - 1),
                             n_iter=9, random_state=SEED)
    vectors = normalize(embedding.fit_transform(weighted))
    predicted = KMeans(n_clusters=n_clusters, n_init=25,
                       random_state=SEED).fit_predict(vectors)
    score = adjusted_rand_score(metadata.trend_id, predicted)
    points = PCA(n_components=2, random_state=SEED).fit_transform(vectors)
    projection = pd.DataFrame(dict(video_id=metadata.video_id, x=points[:, 0], y=points[:, 1],
                                   trend=metadata.trend_id, cluster=predicted + 1))
    return score, projection


def clustering_comparison(base, additions, graph_path, output_dir):
    is_name = name_filter(sorted(set(base.trend_id) | set(additions.trend_id)), graph_path)
    n_clusters = base.trend_id.nunique()
    output = []
    for metadata in (base, pd.concat([base, additions], ignore_index=True)):
        score, points = cluster_graph(metadata, is_name, n_clusters)
        output.append(dict(videos=len(metadata), clusters=n_clusters, ARI=score))
        points.to_csv(output_dir / f"updated_cluster_points_{len(metadata)}.csv", index=False)
    return pd.DataFrame(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="Распакованный локальный пакет")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = clustering_comparison(
        read_csv(args.data_dir / "video_metadata_520.csv"),
        read_csv(args.data_dir / "new_video_metadata.csv"),
        args.data_dir / "tiktok_knowledge_graph.ttl",
        args.output_dir,
    )
    results.to_csv(args.output_dir / "comparison_clustering.csv", index=False)
    print(results.round(4).to_string(index=False))
