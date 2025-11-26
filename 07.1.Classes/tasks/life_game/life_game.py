
class LifeGame(object):
    """
    Class for Game life
    """

    EMPTY = 0
    ROCK = 1
    FISH = 2
    SHRIMP = 3

    def __init__(self, ocean):
        self.ocean = ocean
        self.rows = len(ocean)
        self.cols = len(ocean[0]) if self.rows > 0 else 0


    def _inside(self, i, j) -> bool:
        return 0 <= i < self.rows and 0 <= j < self.cols

    def _count_neighbors(self, i, j, creature_type):
        count = 0
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if di == 0 and dj == 0:
                    continue
                ni, nj = i + di, j + dj

                if not self._inside(ni, nj):
                    continue

                if self.ocean[ni][nj] == creature_type:
                    count += 1
        return count

    def _next_cell_state(self, i, j):
        current = self.ocean[i][j]

        if current == self.ROCK:
            return self.ROCK

        fish_nei = self._count_neighbors(i, j, self.FISH)
        shr_nei = self._count_neighbors(i, j, self.SHRIMP)

        if current == self.FISH:
            if fish_nei <= 1:
                return self.EMPTY
            if fish_nei >= 4:
                return self.EMPTY
            return self.FISH

        if current == self.SHRIMP:
            if shr_nei <= 1:
                return self.EMPTY
            if shr_nei >= 4:
                return self.EMPTY
            return self.SHRIMP

        if current == self.EMPTY:
            if fish_nei == 3:
                return self.FISH
            if shr_nei == 3:
                return self.SHRIMP
            return self.EMPTY

        return self.EMPTY


    def get_next_generation(self):
        new_ocean = [[0] * self.cols for _ in range(self.rows)]

        for i in range(self.rows):
            for j in range(self.cols):
                new_ocean[i][j] = self._next_cell_state(i, j)

        self.ocean = new_ocean
        return new_ocean
