"""Mock flight inventory and booking store.

Swap this module for a real provider (Amadeus, Duffel, Sabre, your airline's
own API) later -- the tools only depend on the functions below.
"""

from __future__ import annotations

import hashlib
import random
import string
import threading
from datetime import date, datetime, timedelta

AIRPORTS = {
    "DEL": "Delhi - Indira Gandhi Intl",
    "BOM": "Mumbai - Chhatrapati Shivaji Maharaj Intl",
    "BLR": "Bengaluru - Kempegowda Intl",
    "MAA": "Chennai Intl",
    "HYD": "Hyderabad - Rajiv Gandhi Intl",
    "CCU": "Kolkata - Netaji Subhas Chandra Bose Intl",
    "LKO": "Lucknow - Chaudhary Charan Singh Intl",
    "GOI": "Goa - Dabolim",
    "DXB": "Dubai Intl",
    "SIN": "Singapore Changi",
    "LHR": "London Heathrow",
    "JFK": "New York JFK",
    "PAT": "Patna - Jay Prakash Narayan Intl"
}

AIRLINES = {
    "6E": "IndiGo",
    "AI": "Air India",
    "QP": "Akasa Air",
    "SG": "SpiceJet",
    "EK": "Emirates",
    "SQ": "Singapore Airlines",
}

CABIN_MULTIPLIER = {"economy": 1.0, "premium_economy": 1.6, "business": 3.2}

_bookings: dict[str, dict] = {}
_lock = threading.Lock()


def _seeded_rng(*parts: str) -> random.Random:
    seed = int(hashlib.sha256("|".join(parts).encode()).hexdigest(), 16) % (2**32)
    return random.Random(seed)


def _is_international(a: str, b: str) -> bool:
    intl = {"DXB", "SIN", "LHR", "JFK"}
    return a in intl or b in intl


def search(origin: str, destination: str, travel_date: date, cabin: str) -> list[dict]:
    """Deterministic fake schedule: same query -> same flights."""
    rng = _seeded_rng(origin, destination, travel_date.isoformat())
    intl = _is_international(origin, destination)
    carriers = ["AI", "6E", "EK", "SQ"] if intl else ["6E", "AI", "QP", "SG"]
    base_duration = rng.randint(300, 900) if intl else rng.randint(70, 180)
    base_fare = rng.randint(18000, 55000) if intl else rng.randint(3200, 9500)

    flights = []
    for i in range(rng.randint(3, 6)):
        carrier = rng.choice(carriers)
        dep = datetime.combine(travel_date, datetime.min.time()) + timedelta(
            hours=rng.randint(5, 22), minutes=rng.choice([0, 15, 30, 45])
        )
        stops = 0 if not intl else rng.choice([0, 0, 1])
        duration = base_duration + stops * rng.randint(90, 200) + rng.randint(-15, 25)
        fare = int(base_fare * rng.uniform(0.8, 1.45) * CABIN_MULTIPLIER[cabin])
        number = f"{carrier}{rng.randint(100, 2999)}"
        flights.append(
            {
                "flight_id": f"{number}-{travel_date:%Y%m%d}-{origin}{destination}",
                "flight_number": number,
                "airline": AIRLINES[carrier],
                "origin": origin,
                "destination": destination,
                "departure": dep.isoformat(timespec="minutes"),
                "arrival": (dep + timedelta(minutes=duration)).isoformat(timespec="minutes"),
                "duration_minutes": duration,
                "stops": stops,
                "cabin": cabin,
                "fare_inr": fare,
                "seats_left": rng.randint(1, 9),
                "refundable": rng.random() < 0.4,
                "baggage": "25kg check-in + 7kg cabin" if intl else "15kg check-in + 7kg cabin",
            }
        )
    return sorted(flights, key=lambda f: f["departure"])


def find_flight(flight_id: str) -> dict | None:
    try:
        _num, day, route = flight_id.split("-")
        origin, dest = route[:3], route[3:]
        travel_date = datetime.strptime(day, "%Y%m%d").date()
    except ValueError:
        return None
    for cabin in CABIN_MULTIPLIER:
        for f in search(origin, dest, travel_date, cabin):
            if f["flight_id"] == flight_id:
                return f
    return None


def create_booking(flight: dict, cabin: str, passengers: list[dict], email: str) -> dict:
    # Re-price for the requested cabin.
    priced = next(
        (f for f in search(flight["origin"], flight["destination"],
                           date.fromisoformat(flight["departure"][:10]), cabin)
         if f["flight_id"] == flight["flight_id"]),
        flight,
    )
    pnr = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    booking = {
        "pnr": pnr,
        "status": "CONFIRMED",
        "flight": priced,
        "cabin": cabin,
        "passengers": passengers,
        "contact_email": email,
        "total_fare_inr": priced["fare_inr"] * len(passengers),
        "booked_at": datetime.now().isoformat(timespec="seconds"),
    }
    with _lock:
        _bookings[pnr] = booking
    return booking


def get_booking(pnr: str) -> dict | None:
    return _bookings.get(pnr.upper())


def cancel_booking(pnr: str) -> dict | None:
    with _lock:
        booking = _bookings.get(pnr.upper())
        if not booking:
            return None
        if booking["status"] == "CANCELLED":
            return booking
        refund = booking["total_fare_inr"] if booking["flight"]["refundable"] else int(
            booking["total_fare_inr"] * 0.15
        )
        booking["status"] = "CANCELLED"
        booking["refund_inr"] = refund
        return booking
