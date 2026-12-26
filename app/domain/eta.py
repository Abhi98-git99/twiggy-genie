"""Delivery ETA = kitchen time + straight-line travel time."""

from math import asin, ceil, cos, radians, sin, sqrt

from app.domain.types import Dish, Restaurant

SPEED_KMPH = 25
EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    lat1, lng1, lat2, lng2 = map(radians, (lat1, lng1, lat2, lng2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


def travel_minutes(restaurant: Restaurant, lat: float, lng: float) -> int:
    return ceil(haversine_km(restaurant.lat, restaurant.lng, lat, lng) / SPEED_KMPH * 60)


def eta_minutes(dishes: list[Dish], restaurant: Restaurant, lat: float, lng: float) -> int:
    """For a cart: the slowest dish sets the kitchen time."""
    prep = max((d.prep_minutes for d in dishes), default=0)
    return prep + travel_minutes(restaurant, lat, lng)
