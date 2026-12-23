"""Padel Racket Recommender: find the right padel racket for your game."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("padel-recommender")
except PackageNotFoundError:  # run from a folder, without installing
    __version__ = "0"
