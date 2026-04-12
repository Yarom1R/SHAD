import typing as tp
import sqlite3


class DataBaseHandler:
    def __init__(self, sqlite_database_name: str):
        """
        Инициализируем соединение с базой данных.
        """
        self.connection = sqlite3.connect(sqlite_database_name)
        # По умолчанию sqlite возвращает кортежи, что нам и нужно по аннотациям типов.

    def get_most_expensive_track_names(self, number_of_tracks: int) -> tp.Sequence[tuple[str]]:
        """
        Возвращает названия самых дорогих треков.
        """
        cursor = self.connection.cursor()
        query = """
            SELECT Name
            FROM tracks
            ORDER BY UnitPrice DESC, TrackId ASC
            LIMIT ?
        """
        cursor.execute(query, (number_of_tracks,))
        return cursor.fetchall()

    def get_tracks_of_given_genres(self, genres: tp.Sequence[str], number_of_tracks: int) -> tp.Sequence[tuple[str]]:
        """
        Возвращает названия треков определенных жанров.
        """
        if not genres:
            return []

        cursor = self.connection.cursor()
        # Генерируем строку из знаков вопроса для IN (?, ?, ...)
        placeholders = ', '.join(['?'] * len(genres))
        query = f"""
            SELECT t.Name
            FROM tracks t
            JOIN genres g ON t.GenreId = g.GenreId
            WHERE g.Name IN ({placeholders})
            ORDER BY t.Milliseconds ASC
            LIMIT ?
        """
        # Передаем список жанров и лимит одним кортежем/списком
        cursor.execute(query, (*genres, number_of_tracks))
        return cursor.fetchall()

    def get_tracks_that_belong_to_playlist_found_by_name(self, name_needle: str) -> tp.Sequence[tuple[str, str]]:
        """
        Возвращает пары (название трека, название плейлиста), где имя плейлиста содержит name_needle.
        """
        cursor = self.connection.cursor()
        # В SQLite LIKE по умолчанию регистронезависим для ASCII.
        # Если тесты требуют строгой чувствительности, может понадобиться PRAGMA case_sensitive_like = ON;
        # Но обычно в таких задачах достаточно стандартного LIKE.
        query = """
            SELECT t.Name, p.Name
            FROM tracks t
            JOIN playlist_track pt ON t.TrackId = pt.TrackId
            JOIN playlists p ON pt.PlaylistId = p.PlaylistId
            WHERE p.Name LIKE ?
        """
        # Оборачиваем подстроку в % для поиска вхождения
        cursor.execute(query, (f'%{name_needle}%',))
        return cursor.fetchall()

    def teardown(self) -> None:
        """
        Закрываем соединение с БД.
        """
        self.connection.close()
