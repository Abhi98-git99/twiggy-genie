"""The catalogue the running server uses, loaded from the database at startup."""

from app.domain.catalogue import Catalogue

_catalogue: Catalogue | None = None


def set_catalogue(value: Catalogue) -> None:
    global _catalogue
    _catalogue = value


def catalogue() -> Catalogue:
    if _catalogue is None:
        raise RuntimeError("Catalogue not loaded yet.")
    return _catalogue
