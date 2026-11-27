DOMAIN = "grenton"

# ---------------------------------------------------------------------------
# Semantic mapping keyword tables
# All keys are already normalised: lowercase, ASCII (diacritics stripped).
# ---------------------------------------------------------------------------

# Room keywords → canonical HA area name
ROOM_KEYWORDS: dict[str, str] = {
    # Living Room
    "salon": "Living Room", "living": "Living Room", "lounge": "Living Room", "sitting": "Living Room",
    # Bedroom
    "sypialnia": "Bedroom", "bedroom": "Bedroom", "bed": "Bedroom", "master": "Bedroom", "sleep": "Bedroom",
    # Kitchen
    "kuchnia": "Kitchen", "kitchen": "Kitchen", "kitch": "Kitchen",
    # Bathroom
    "lazienka": "Bathroom", "bathroom": "Bathroom", "bath": "Bathroom", "ensuite": "Bathroom", "shower": "Bathroom",
    # Toilet
    "wc": "Toilet", "toaleta": "Toilet", "toilet": "Toilet", "restroom": "Toilet", "powder": "Toilet",
    # Hallway
    "przedpokoj": "Hallway", "korytarz": "Hallway", "hol": "Hallway",
    "hallway": "Hallway", "hall": "Hallway", "entrance": "Hallway", "entry": "Hallway",
    "foyer": "Hallway", "corridor": "Hallway",
    # Garage
    "garaz": "Garage", "garage": "Garage",
    # Office
    "biuro": "Office", "gabinet": "Office", "office": "Office", "study": "Office", "den": "Office", "work": "Office",
    # Garden
    "ogrod": "Garden", "garden": "Garden", "outdoor": "Garden", "outside": "Garden",
    "yard": "Garden", "backyard": "Garden",
    # Basement (as area)
    "piwnica": "Basement", "suterena": "Basement", "basement": "Basement", "cellar": "Basement",
    # Attic (as area)
    "poddasze": "Attic", "strych": "Attic", "attic": "Attic", "loft": "Attic",
    # Laundry
    "pralnia": "Laundry", "laundry": "Laundry", "utility": "Laundry", "washing": "Laundry",
    # Boiler Room
    "kotlownia": "Boiler Room", "boiler": "Boiler Room", "mechanical": "Boiler Room", "plant": "Boiler Room",
    # Dining Room
    "jadalnia": "Dining Room", "dining": "Dining Room", "diningroom": "Dining Room", "diner": "Dining Room",
    # Room (generic)
    "pokoj": "Room", "room": "Room",
    # Storage
    "schowek": "Storage", "skladzik": "Storage", "spizarnia": "Storage",
    "storage": "Storage", "closet": "Storage", "storeroom": "Storage", "pantry": "Storage", "larder": "Storage",
    # Terrace
    "taras": "Terrace", "terrace": "Terrace", "patio": "Terrace", "deck": "Terrace",
    # Balcony
    "balkon": "Balcony", "balcony": "Balcony",
    # Vestibule
    "wiatrolap": "Vestibule", "mudroom": "Vestibule", "vestibule": "Vestibule",
    # Wardrobe
    "garderoba": "Wardrobe", "wardrobe": "Wardrobe", "dressing": "Wardrobe", "walkin": "Wardrobe",
    # Library
    "biblioteka": "Library", "library": "Library",
    # Gym
    "silownia": "Gym", "gym": "Gym", "fitness": "Gym", "workout": "Gym",
    # Pool
    "basen": "Pool", "pool": "Pool", "swimming": "Pool",
    # Sauna
    "sauna": "Sauna",
    # Veranda
    "weranda": "Veranda", "veranda": "Veranda",
    # Porch
    "ganek": "Porch", "porch": "Porch", "stoop": "Porch",
    # Staircase
    "klatka": "Staircase", "schody": "Staircase", "stairs": "Staircase",
    "staircase": "Staircase", "stairwell": "Staircase",
    # Kids Room
    "dzieciecy": "Kids Room", "dziecinny": "Kids Room", "dziecko": "Kids Room",
    "kids": "Kids Room", "children": "Kids Room", "nursery": "Kids Room",
    "playroom": "Kids Room", "baby": "Kids Room",
    # Guest Room
    "goscinny": "Guest Room", "guest": "Guest Room", "guestroom": "Guest Room", "spare": "Guest Room",
    # Workshop
    "warsztat": "Workshop", "pracownia": "Workshop", "workshop": "Workshop",
    "studio": "Workshop", "craft": "Workshop",
    # Drying Room
    "suszarnia": "Drying Room", "drying": "Drying Room",
    # Server Room
    "serwerownia": "Server Room", "server": "Server Room", "technical": "Server Room",
}

# Floor keywords → canonical HA floor name
FLOOR_KEYWORDS: dict[str, str] = {
    "piwnica": "Basement", "suterena": "Basement", "basement": "Basement", "cellar": "Basement",
    "b1": "Basement", "b": "Basement",
    "parter": "Ground Floor", "ground": "Ground Floor", "gf": "Ground Floor", "g": "Ground Floor",
    "p0": "Ground Floor", "f0": "Ground Floor", "l0": "Ground Floor", "level0": "Ground Floor",
    "pietro": "1st Floor", "pietro1": "1st Floor", "pierwsze": "1st Floor", "first": "1st Floor",
    "p1": "1st Floor", "1f": "1st Floor", "f1": "1st Floor", "l1": "1st Floor", "level1": "1st Floor",
    "pietro2": "2nd Floor", "p2": "2nd Floor", "drugie": "2nd Floor", "second": "2nd Floor",
    "2f": "2nd Floor", "f2": "2nd Floor", "l2": "2nd Floor", "level2": "2nd Floor",
    "poddasze": "Attic", "strych": "Attic", "attic": "Attic", "top": "Attic",
}

# Module type prefix (uppercase) → (HA domain, device_class | None)
MODULE_TYPE_MAP: dict[str, tuple[str, str | None]] = {
    "DIM":   ("light",          None),
    "ROL":   ("cover",          "blind"),
    "ZAS":   ("cover",          "blind"),
    "DMX":   ("light",          None),
    "LED":   ("light",          None),
    "MDB":   ("switch",         "switch"),
    "TRM":   ("climate",        None),
    "THERM": ("climate",        None),
}

# type_id → module prefix used by the suggestion engine
TYPE_ID_TO_MODULE_PREFIX: dict[int, str] = {
    4:  "DOUT",   # generic relay — no deterministic domain
    5:  "DIM",
    9:  "LED",
    11: "LED",
    49: "LED",
    24: "ROL",
    3:  "DIN",    # digital input — no deterministic domain
    18: "THERM",
    40: "PRE",    # presence — no deterministic domain
    12: "SEN",
    20: "SEN",
    22: "SEN",
    34: "SEN",
    36: "SEN",
    37: "SEN",
    41: "SEN",
    42: "SEN",
}

# Device-type name keywords (normalised) → (HA domain, device_class | None)
DEVICE_TYPE_KEYWORDS: dict[str, tuple[str, str | None]] = {
    # light
    "swiatlo": ("light", None), "lampa": ("light", None), "oswietlenie": ("light", None),
    "reflektor": ("light", None), "kinkiet": ("light", None), "zyrandol": ("light", None),
    "listwa": ("light", None), "spot": ("light", None), "tasma": ("light", None),
    "light": ("light", None), "lamp": ("light", None), "lighting": ("light", None),
    "bulb": ("light", None), "ceiling": ("light", None), "downlight": ("light", None),
    "strip": ("light", None), "spotlight": ("light", None),
    # cover – blind
    "roleta": ("cover", "blind"), "zaluzja": ("cover", "blind"), "zaslona": ("cover", "blind"),
    "rolety": ("cover", "blind"), "zaluzje": ("cover", "blind"),
    "blind": ("cover", "blind"), "roller": ("cover", "blind"), "shutter": ("cover", "blind"),
    "shade": ("cover", "blind"), "curtain": ("cover", "blind"),
    # cover – shutter (venetian slat)
    "okiennica": ("cover", "shutter"), "louvre": ("cover", "shutter"),
    # cover – garage
    "brama": ("cover", "garage"), "garagedoor": ("cover", "garage"),
    "gate": ("cover", "garage"),
    # cover – awning
    "markiza": ("cover", "awning"), "awning": ("cover", "awning"), "pergola": ("cover", "awning"),
    # switch – outlet
    "gniazdo": ("switch", "outlet"), "kontakt": ("switch", "outlet"), "gniazdko": ("switch", "outlet"),
    "outlet": ("switch", "outlet"), "socket": ("switch", "outlet"),
    "plug": ("switch", "outlet"), "powerpoint": ("switch", "outlet"),
    # switch – switch
    "przekaznik": ("switch", "switch"), "wlacznik": ("switch", "switch"),
    "przelacznik": ("switch", "switch"), "relay": ("switch", "switch"), "toggle": ("switch", "switch"),
    # binary_sensor – motion
    "ruch": ("binary_sensor", "motion"), "pir": ("binary_sensor", "motion"),
    "motion": ("binary_sensor", "motion"), "occupancy": ("binary_sensor", "motion"),
    # binary_sensor – door
    "drzwi": ("binary_sensor", "door"), "drzwiczki": ("binary_sensor", "door"), "door": ("binary_sensor", "door"),
    # binary_sensor – window
    "okno": ("binary_sensor", "window"), "okna": ("binary_sensor", "window"), "window": ("binary_sensor", "window"),
    # binary_sensor – smoke
    "dym": ("binary_sensor", "smoke"), "smoke": ("binary_sensor", "smoke"), "fire": ("binary_sensor", "smoke"),
    # binary_sensor – safety
    "alarm": ("binary_sensor", "safety"), "security": ("binary_sensor", "safety"),
    # binary_sensor – flood
    "woda": ("binary_sensor", "flood"), "zalanie": ("binary_sensor", "flood"),
    "flood": ("binary_sensor", "flood"), "leak": ("binary_sensor", "flood"), "water": ("binary_sensor", "flood"),
    # sensor – temperature
    "temperatura": ("sensor", "temperature"), "temp": ("sensor", "temperature"),
    "temperature": ("sensor", "temperature"), "thermometer": ("sensor", "temperature"),
    # sensor – humidity
    "wilgotnosc": ("sensor", "humidity"), "humidity": ("sensor", "humidity"), "humid": ("sensor", "humidity"),
    # sensor – illuminance
    "jasnosc": ("sensor", "illuminance"), "lux": ("sensor", "illuminance"),
    "luminance": ("sensor", "illuminance"), "brightness": ("sensor", "illuminance"),
    # sensor – power
    "moc": ("sensor", "power"), "power": ("sensor", "power"),
    "watt": ("sensor", "power"), "consumption": ("sensor", "power"),
    # sensor – energy
    "energia": ("sensor", "energy"), "zuzycie": ("sensor", "energy"),
    "energy": ("sensor", "energy"), "kwh": ("sensor", "energy"), "usage": ("sensor", "energy"),
    # sensor – co2
    "co2": ("sensor", "co2"), "dwutlenek": ("sensor", "co2"), "carbondioxide": ("sensor", "co2"),
    # climate
    "termostat": ("climate", None), "ogrzewanie": ("climate", None), "klimatyzacja": ("climate", None),
    "hvac": ("climate", None), "thermostat": ("climate", None), "heating": ("climate", None),
    "cooling": ("climate", None), "ac": ("climate", None), "climate": ("climate", None),
    # fan
    "wentylator": ("fan", None), "wentylacja": ("fan", None),
    "fan": ("fan", None), "ventilation": ("fan", None), "exhaust": ("fan", None),
    # lock
    "zamek": ("lock", None), "blokada": ("lock", None),
    "lock": ("lock", None), "bolt": ("lock", None), "deadbolt": ("lock", None),
    # button
    "przycisk": ("button", None), "dzwonek": ("button", None),
    "button": ("button", None), "doorbell": ("button", None), "bell": ("button", None), "push": ("button", None),
}

# Device class options per domain (for the options flow selectors)
SWITCH_DEVICE_CLASSES = ["outlet", "switch"]
BINARY_SENSOR_DEVICE_CLASSES = [
    "battery", "battery_charging", "carbon_monoxide", "cold", "connectivity", "door",
    "garage_door", "gas", "heat", "light", "lock", "moisture", "motion", "moving",
    "occupancy", "opening", "plug", "power", "presence", "problem", "running",
    "safety", "smoke", "sound", "tamper", "update", "vibration", "window",
]
SENSOR_DEVICE_CLASSES = [
    "apparent_power", "aqi", "area", "atmospheric_pressure", "battery",
    "carbon_dioxide", "carbon_monoxide", "conductivity", "current", "data_rate",
    "data_size", "distance", "duration", "energy", "energy_storage", "frequency",
    "gas", "humidity", "illuminance", "irradiance", "moisture", "monetary",
    "nitrogen_dioxide", "nitrogen_monoxide", "nitrous_oxide", "ozone", "ph",
    "pm1", "pm10", "pm25", "power", "power_factor", "precipitation",
    "precipitation_intensity", "pressure", "reactive_power", "signal_strength",
    "sound_pressure", "speed", "sulphur_dioxide", "temperature",
    "volatile_organic_compounds", "volatile_organic_compounds_parts",
    "voltage", "volume", "volume_flow_rate", "volume_storage", "water",
    "weight", "wind_speed",
]
COVER_DEVICE_CLASSES = [
    "awning", "blind", "curtain", "damper", "door", "garage", "gate",
    "shade", "shutter", "window",
]
