"""Single source of truth for demo airports/routes.

Used by both the one-time initial seed (app.database.init_db) and the
rolling weekly schedule generator (app.services.flight_schedule_service),
so route definitions never drift out of sync between the two.
"""
from app.utils.constants import FareClass

SEED_AIRPORTS = [
    {"iata_code": "LHE", "name": "Allama Iqbal International", "city": "Lahore", "country": "Pakistan", "timezone": "Asia/Karachi", "latitude": 31.5216, "longitude": 74.4036},
    {"iata_code": "KHI", "name": "Jinnah International", "city": "Karachi", "country": "Pakistan", "timezone": "Asia/Karachi", "latitude": 24.9065, "longitude": 67.1608},
    {"iata_code": "ISB", "name": "Islamabad International", "city": "Islamabad", "country": "Pakistan", "timezone": "Asia/Karachi", "latitude": 33.5607, "longitude": 72.8516},
    {"iata_code": "DXB", "name": "Dubai International", "city": "Dubai", "country": "UAE", "timezone": "Asia/Dubai", "latitude": 25.2532, "longitude": 55.3657},
    {"iata_code": "DOH", "name": "Hamad International", "city": "Doha", "country": "Qatar", "timezone": "Asia/Qatar", "latitude": 25.2731, "longitude": 51.6081},
    {"iata_code": "IST", "name": "Istanbul Airport", "city": "Istanbul", "country": "Turkey", "timezone": "Europe/Istanbul", "latitude": 41.2753, "longitude": 28.7519},
    {"iata_code": "LHR", "name": "London Heathrow", "city": "London", "country": "United Kingdom", "timezone": "Europe/London", "latitude": 51.4700, "longitude": -0.4543},
    {"iata_code": "JFK", "name": "John F. Kennedy International", "city": "New York", "country": "USA", "timezone": "America/New_York", "latitude": 40.6413, "longitude": -73.7781},
    {"iata_code": "CDG", "name": "Charles de Gaulle", "city": "Paris", "country": "France", "timezone": "Europe/Paris", "latitude": 49.0097, "longitude": 2.5479},
    {"iata_code": "FRA", "name": "Frankfurt Airport", "city": "Frankfurt", "country": "Germany", "timezone": "Europe/Berlin", "latitude": 50.0379, "longitude": 8.5622},
    {"iata_code": "SIN", "name": "Changi Airport", "city": "Singapore", "country": "Singapore", "timezone": "Asia/Singapore", "latitude": 1.3644, "longitude": 103.9915},
    {"iata_code": "BKK", "name": "Suvarnabhumi", "city": "Bangkok", "country": "Thailand", "timezone": "Asia/Bangkok", "latitude": 13.6900, "longitude": 100.7501},
]

# Routes: (origin, dest, flight_no, hours, base_price, distance_km, aircraft)
# flight_no is reused daily (real-world style — e.g. "AL201" flies every day),
# so the rolling generator keys existence checks on (flight_number, departure date).
SEED_ROUTES = [
    ("LHE", "DXB", "AL201", 3.5, 220, 1950, "A320"),
    ("DXB", "LHE", "AL202", 3.5, 230, 1950, "A320"),
    ("LHE", "KHI", "AL101", 1.75, 75, 1030, "A320"),
    ("KHI", "LHE", "AL102", 1.75, 75, 1030, "A320"),
    ("LHE", "ISB", "AL111", 1.0, 55, 260, "ATR72"),
    ("ISB", "LHE", "AL112", 1.0, 55, 260, "ATR72"),
    ("KHI", "DXB", "AL211", 2.25, 180, 1190, "A321"),
    ("DXB", "KHI", "AL212", 2.25, 185, 1190, "A321"),
    ("LHE", "IST", "AL301", 6.0, 410, 4200, "B787"),
    ("IST", "LHE", "AL302", 5.75, 420, 4200, "B787"),
    ("DXB", "LHR", "AL401", 7.5, 520, 5500, "B777"),
    ("LHR", "DXB", "AL402", 7.0, 540, 5500, "B777"),
    ("DXB", "JFK", "AL501", 14.0, 890, 11000, "B777"),
    ("JFK", "DXB", "AL502", 12.5, 920, 11000, "B777"),
    ("IST", "CDG", "AL601", 3.5, 210, 2250, "A321"),
    ("CDG", "IST", "AL602", 3.5, 215, 2250, "A321"),
    ("LHE", "DOH", "AL221", 3.75, 250, 2500, "A320"),
    ("DOH", "LHE", "AL222", 3.75, 255, 2500, "A320"),
    ("KHI", "SIN", "AL701", 6.5, 380, 4700, "A330"),
    ("SIN", "BKK", "AL801", 2.25, 160, 1430, "A320"),
]

# Seat layout per class: (start_row, columns)
SEAT_LAYOUTS = {
    FareClass.FIRST.value: (1, "AB"),
    FareClass.BUSINESS.value: (5, "ACDF"),
    FareClass.PREMIUM_ECONOMY.value: (12, "ABCD"),
    FareClass.ECONOMY.value: (20, "ABCDEF"),
}
