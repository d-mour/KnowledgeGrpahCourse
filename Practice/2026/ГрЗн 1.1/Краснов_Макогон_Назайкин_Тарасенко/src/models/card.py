from dataclasses import dataclass


@dataclass
class Card:
    name: str
    elixir_cost: int