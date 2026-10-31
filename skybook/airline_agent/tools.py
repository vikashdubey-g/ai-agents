"""Strands tools the agent can call. Docstrings are what the model reads."""

from __future__ import annotations

import re
from datetime import date, datetime

from strands import tool

from . import flight_data as fd

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
NAME_RE = re.compile(r"[A-Za-z .'-]+")


@tool
def list_airports() -> list[dict]:
    """List the airports this agent can book, with their IATA codes and names.

    Use this when the user names a city and you are not sure of its airport code.
    """
    return [{"code": c, "name": n} for c, n in fd.AIRPORTS.items()]


@tool
def search_flights(
        origin: str,
        destination: str,
        travel_date: str,
        cabin: str = "economy",
        max_stops: int = 1,
        sort_by: str = "price",
) -> dict:
    """Search available one-way flights.

    Args:
        origin: 3-letter IATA code of the departure airport, e.g. "LKO".
        destination: 3-letter IATA code of the arrival airport, e.g. "BOM".
        travel_date: Date of travel in YYYY-MM-DD format.
        cabin: One of "economy", "premium_economy", "business".
        max_stops: Maximum number of stops allowed (0 for non-stop only).
        sort_by: One of "price", "departure", "duration".

    Returns:
        A dict with a list of matching flights (each has a flight_id to use for booking)
        or an error message.
    """
    origin, destination, cabin = origin.upper(), destination.upper(), cabin.lower()
    print(f"\n[DEBUG] search_flights called with: {origin}, {destination}, {travel_date}, {cabin}")
    if origin not in fd.AIRPORTS or destination not in fd.AIRPORTS:
        return {"error": "Unknown airport code. Call list_airports to see supported codes."}
    if origin == destination:
        return {"error": "Origin and destination must be different."}
    if cabin not in fd.CABIN_MULTIPLIER:
        return {"error": f"Cabin must be one of {list(fd.CABIN_MULTIPLIER)}."}
    try:
        day = date.fromisoformat(travel_date)
    except ValueError:
        return {"error": "travel_date must be YYYY-MM-DD."}
    if day < date.today():
        return {"error": "That date is in the past."}

    flights = [f for f in fd.search(origin, destination, day, cabin) if f["stops"] <= max_stops]
    key = {"price": "fare_inr", "departure": "departure", "duration": "duration_minutes"}.get(
        sort_by, "fare_inr"
    )
    flights.sort(key=lambda f: f[key])
    return {"count": len(flights), "currency": "INR", "flights": flights}


@tool
def get_flight_details(flight_id: str) -> dict:
    """Get full details (baggage, refundability, seats left) for one flight_id from search results."""
    flight = fd.find_flight(flight_id)
    return flight or {"error": f"No flight found with id {flight_id}."}


@tool
def book_flight(
        flight_id: str,
        passengers: list[dict],
        contact_email: str,
        cabin: str = "economy",
        user_confirmed: bool = False,
) -> dict:
    """Book a flight. ONLY call with user_confirmed=True after the user has explicitly
    agreed to the exact flight, passenger names and total price you showed them.

    Args:
        flight_id: The flight_id from search_flights.
        passengers: List of passengers, each {"full_name": str, "age": int}.
            Names must match the passengers' government ID.
        contact_email: Email address to send the e-ticket to.
        cabin: Cabin class for the booking.
        user_confirmed: Must be True; set it only after explicit user confirmation.

    Returns:
        The confirmed booking with its PNR, or an error.
    """
    if not user_confirmed:
        return {"error": "Booking not confirmed. Show the summary and total price, then ask the user to confirm."}
    flight = fd.find_flight(flight_id)
    if not flight:
        return {"error": f"No flight found with id {flight_id}."}
    if not passengers:
        return {"error": "At least one passenger is required."}
    if len(passengers) > flight["seats_left"]:
        return {"error": f"Only {flight['seats_left']} seats left on this flight."}
    for p in passengers:
        if not str(p.get("full_name", "")).strip() or "age" not in p:
            return {"error": "Each passenger needs full_name and age."}
        full_name = str(p["full_name"]).strip()

        # Name must be at least 3 characters and contain no digits.
        if len(full_name) < 3:
            return {"error": "The passenger name must be at least 3 characters long."}

        if any(char.isdigit() for char in full_name):
            return {"error": "The passenger name must not contain digits."}

        if not NAME_RE.fullmatch(full_name):
            return {"error": "The passenger name must contain only letters."}

    # At least one passenger must be 18 or older.
    if all(p["age"] < 18 for p in passengers):
        return {"error": "At least one passenger must be 18 or older"}

    if not EMAIL_RE.match(contact_email):
        return {"error": "contact_email is not a valid email address."}
    return fd.create_booking(flight, cabin.lower(), passengers, contact_email)


@tool
def get_booking(pnr: str) -> dict:
    """Look up an existing booking by its 6-character PNR."""
    return fd.get_booking(pnr) or {"error": f"No booking found for PNR {pnr}."}


@tool
def cancel_booking(pnr: str, user_confirmed: bool = False) -> dict:
    """Cancel a booking by PNR. ONLY call with user_confirmed=True after telling the user
    the refund they will get (full if refundable, otherwise 15%) and getting explicit agreement.
    """
    if not user_confirmed:
        return {"error": "Cancellation not confirmed. Explain the refund and ask the user to confirm."}
    booking = fd.cancel_booking(pnr)
    return booking or {"error": f"No booking found for PNR {pnr}."}


@tool
def today() -> str:
    """Return today's date (YYYY-MM-DD) so relative dates like 'next Friday' can be resolved."""
    return datetime.now().date().isoformat()


@tool
def get_baggage_policy(cabin: str = "all") -> dict | str:
    """Return the baggage allowance. Pass a cabin (economy, premium_economy, business)
    or leave it as "all" to get every cabin at once."""
    policy = {"economy": "15kg", "premium_economy": "20kg", "business": "35kg"}
    if cabin.lower() == "all":
        return policy
    return policy.get(cabin.lower(), "unknown cabin")


@tool
def get_seat_map(flight_id: str) -> dict:
    """Return available sets for a flight. Use the flight_id from search_flights.
    Each seat shows its position (window/middle/aisle), whether it is free, and any extra fee in INR."""
    if not fd.find_flight(flight_id):
        return {"error": f"No flight found with id {flight_id}."}
    return {
        "flight_id": flight_id,
        "seats": {
            "12A": {"position": "window", "status": "free", "fee_inr": 0},
            "12B": {"position": "middle", "status": "taken", "fee_inr": 0},
            "12C": {"position": "aisle", "status": "free", "fee_inr": 350},
            "14A": {"position": "window", "status": "free", "fee_inr": 0},
            "14F": {"position": "window", "status": "taken", "fee_inr": 0},
        }
    }


@tool
def convert_currency(amount_inr: int, to: str) -> dict:
    """Convert an amount in Indian rupees (INR) to another currency.
    Supported: USD, AED, EUR, GBP.

    Args:
        amount_inr: The amount in INR, e.g. a flight fare.
        to: Target currency code, e.g. "USD"
    """
    rates = {"USD": 0.012, "AED": 0.044, "EUR": 0.011, "GBP": 0.0095}

    code = to.upper()

    if code not in rates:
        return {"error": f"Unsupported currency {to}. Use one of {list(rates)}"}
    converted = amount_inr * rates[code]
    return {"amount_inr": amount_inr, "amount": round(converted, 2), "currency": code}


ALL_TOOLS = [list_airports, search_flights, get_flight_details, book_flight, get_booking, cancel_booking, today,
             get_baggage_policy, get_seat_map, convert_currency]
