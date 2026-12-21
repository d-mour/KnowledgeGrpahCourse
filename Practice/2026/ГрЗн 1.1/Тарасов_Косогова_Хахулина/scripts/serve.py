"""Локальная демонстрация рассадки и парных связей из RDF."""
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import combinations

from embeddings import estimator_for, pair_votes
from rdf_demo import QUERIES, read_graph, run_query
from rdf_probe import ROOT

def tables(graph):
    seats = {}
    votes = {}
    for row in run_query(graph, QUERIES / "seating.rq"):
        key = str(row.game).rsplit("/", 1)[-1]
        seats.setdefault(key, []).append({
            "position": int(row.position), "nick": str(row.nick),
            "player": str(row.player) if row.player is not None else None,
        })
    for row in run_query(graph, QUERIES / "party_votes.rq"):
        key = str(row.game).rsplit("/", 1)[-1]
        votes.setdefault(key, []).append({
            "from": int(row["from"]), "to": int(row.to), "day": int(row.day), "round": int(row["round"]),
        })

    observations = pair_votes(graph)
    rooms = {}
    for key, roster in seats.items():
        estimate = estimator_for(observations, key)
        pairs = []
        for first, second in combinations(roster, 2):
            prediction = estimate(first["player"], second["player"])
            if prediction is None:
                continue
            score, support = prediction
            if score >= .5:
                pairs.append({
                    "from": first["position"], "to": second["position"],
                    "score": round(score, 4), "support": support,
                })
        pairs.sort(key=lambda pair: -pair["score"])
        rooms[key] = {"seats": roster, "votes": votes.get(key, []), "links": pairs[:5]}
    return rooms


def main():
    data = tables(read_graph())

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/api/parties":
                payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            super().do_GET()

    with ThreadingHTTPServer(("127.0.0.1", 8766), partial(Handler, directory=ROOT / "interface")) as server:
        print("http://127.0.0.1:8766", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
