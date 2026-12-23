from rdflib import RDF


class DeckRecommender:

    def __init__(self, ontology):
        self.graph = ontology.graph
        self.CR = ontology.CR

    def complete_deck(self, card_names):
        if not 1 <= len(card_names) <= 7:
            raise ValueError(
                "Передай от 1 до 7 карт."
            )

        card_uris = {}

        for card_uri, name in self.graph.subject_objects(
            self.CR.name
        ):
            card_uris[str(name).casefold()] = card_uri

        selected_cards = []

        for name in card_names:
            card_uri = card_uris.get(name.casefold())

            if card_uri is None:
                raise ValueError(f"Карта не найдена: {name}")

            if card_uri in selected_cards:
                raise ValueError(f"Карта указана повторно: {name}")

            selected_cards.append(card_uri)

        synergy_scores = {}

        for synergy in self.graph.subjects(
            RDF.type, self.CR.CardSynergy
        ):
            cards = list(
                self.graph.objects(
                    synergy, self.CR.involvesCard
                )
            )

            score = self.graph.value(
                synergy, self.CR.synergyScore
            )

            if len(cards) == 2 and score is not None:
                synergy_scores[frozenset(cards)] = float(score)

        added_cards = []

        while len(selected_cards) < 8:

            recommendations = []

            for candidate in self.graph.subjects(
                RDF.type, self.CR.Card
            ):
                if candidate in selected_cards:
                    continue

                scores = []

                for selected_card in selected_cards:
                    pair = frozenset(
                        (candidate, selected_card)
                    )

                    scores.append(
                        synergy_scores.get(pair, 0)
                    )

                average_synergy = (
                    sum(scores) / len(scores)
                    if scores else 0
                )

                candidate_name = self.graph.value(
                    candidate, self.CR.name
                )

                elixir = self.graph.value(
                    candidate, self.CR.elixirCost
                )

                stat = self.graph.value(
                    candidate, self.CR.hasCardStatistic
                )

                win_rate = 0
                usage_rate = 0

                if stat is not None:
                    win = self.graph.value(
                        stat, self.CR.cardWinRate
                    )

                    usage = self.graph.value(
                        stat, self.CR.cardUsageRate
                    )

                    if win is not None:
                        win_rate = float(win)

                    if usage is not None:
                        usage_rate = float(usage)

                recommendations.append({
                    "uri": candidate,
                    "name": str(candidate_name),
                    "elixir": int(elixir) if elixir is not None else 0,
                    "synergy": average_synergy,
                    "win_rate": win_rate,
                    "usage_rate": usage_rate
                })

            if not recommendations:
                break

            recommendations.sort(
                key=lambda item: (
                    item["synergy"],
                    item["win_rate"]
                ),
                reverse=True
            )

            best_card = recommendations[0]

            selected_cards.append(best_card["uri"])

            added_cards.append({
                "name": best_card["name"],
                "elixir": best_card["elixir"],
                "synergy": best_card["synergy"],
                "win_rate": best_card["win_rate"],
                "usage_rate": best_card["usage_rate"]
            })

        return added_cards
