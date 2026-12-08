"""Konverteringsmotorn: varje årsredovisning till samma format (dokument/1), oavsett program och signering."""
from .motor import SCHEMA, konvertera

__all__ = ["SCHEMA", "konvertera"]
