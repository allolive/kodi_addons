"""The picture's and the subtitles' 3D depth of each film, kept in the add-on's
films.json. No Kodi imports: the service gives the paths.

A film is keyed as Kodi keyed it when Kodi kept these (the library's path of the
item, else the item's own path: Player.GetItem's "file"), so the depths Kodi kept
are found under the same keys. Each film is {"picture": px, "subtitles": px}; a
depth of 0 is not kept, and a film with neither is dropped."""

import json
import os

from . import core

NAMES = ("picture", "subtitles")


def _read(path):
    """A JSON object from path, or None (missing, unreadable, not an object)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _depth(value):
    """A kept depth, clamped as Kodi read it; None for anything else."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return core.clamp_depth(value)


def _film(entry):
    """{"picture": px, "subtitles": px} with the non-zero depths of a stored entry. Kodi's
    stereodepth.json held a film's picture depth alone, or its picture's and its
    subtitles'; its films.json holds other values beside them (a disc's region)."""
    if not isinstance(entry, dict):
        entry = {"picture": entry}
    film = {}
    for name in NAMES:
        depth = _depth(entry.get(name))
        if depth:
            film[name] = depth
    return film


class Store:
    """path: the add-on's films.json. imports: Kodi's own files, read once, the
    first time the add-on has no file of its own: the films they hold that this
    one lacks are taken in, and the file is written so they are not read again."""

    def __init__(self, path, imports=(), log=lambda msg: None):
        self.path = path
        self.log = log
        self.films = {}
        mine = _read(path)
        if mine is not None:
            for key, entry in mine.items():
                film = _film(entry)
                if film:
                    self.films[key] = film
            return
        taken = 0
        for source in imports:
            for key, entry in (_read(source) or {}).items():
                film = _film(entry)
                if film and key not in self.films:
                    self.films[key] = film
                    taken += 1
        self.save()
        if taken:
            self.log("took the 3D depths of %d films from Kodi" % taken)

    def get(self, key):
        """(picture, subtitles) of a film, 0 where none is kept."""
        film = self.films.get(key) or {}
        return film.get("picture", 0), film.get("subtitles", 0)

    def set(self, key, picture, subtitles):
        """Keeps a film's depths, written at once when they changed."""
        film = {name: depth for name, depth in zip(NAMES, (picture, subtitles), strict=True) if depth}
        if self.films.get(key, {}) == film:
            return
        if film:
            self.films[key] = film
        else:
            self.films.pop(key, None)
        self.save()

    def save(self):
        """Written aside and renamed over: a power cut leaves the old file or the new one."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".new", "w", encoding="utf-8") as f:
                json.dump(self.films, f, sort_keys=True)
            os.replace(self.path + ".new", self.path)
        except OSError as e:
            self.log("could not save the 3D depths: %s" % e)
