from dataclasses import dataclass, field, InitVar
from abc import ABC, abstractmethod
from typing import List

DISCOUNT_PERCENTS = 15


@dataclass(order=True, frozen=True)
class Item:
    item_id: int = field(compare=False)
    title: str
    cost: float

    def __post_init__(self):
        assert self.title, "Item.title must be non-empty"
        assert self.cost > 0, "Item.cost must be positive"



@dataclass
class Position(ABC):
    item: Item

    @property
    @abstractmethod
    def cost(self) -> float:
        pass



@dataclass
class CountedPosition(Position):
    count: int = 1

    @property
    def cost(self) -> float:
        return self.item.cost * self.count



@dataclass
class WeightedPosition(Position):
    weight: float = 1.0

    @property
    def cost(self) -> float:
        return self.item.cost * self.weight



@dataclass
class Order:
    order_id: int
    positions: List[Position] = field(default_factory=list)
    have_promo: InitVar[bool] = False
    cost: int = field(init=False)

    def __post_init__(self, have_promo: bool):
        total = sum(pos.cost for pos in self.positions)

        if have_promo:
            total *= (100 - DISCOUNT_PERCENTS) / 100

        self.cost = int(total)
