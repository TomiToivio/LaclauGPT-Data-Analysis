import logging
import os
from logging.handlers import RotatingFileHandler

import geocoder

MAPBOX_API_KEY = os.getenv("LACLAUGPT_MAPBOX_API_KEY") or os.getenv("MAPBOX_API_KEY")

# Create logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)  # Only ERROR and above get logged
# Set up a rotating file handler
handler = RotatingFileHandler(
    filename="../data/logs/geocode.log",  # "virheet" means "errors" in Finnish
    maxBytes=5 * 1024 * 1024,  # 5 MB per file
    backupCount=3,  # Keep 3 rotated files
    encoding="utf-8",
)
# Craft a formatter with Finnish-style datetime
formatter = logging.Formatter(
    fmt="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%d.%m.%Y %H:%M:%S",  # Finnish format: day.month.year hour:minute:second
)
handler.setFormatter(formatter)
logger.addHandler(handler)


def get_geolocation(address):
    geo_string = ""
    lat = None
    lng = None
    try:
        geo = geocoder.mapbox(address, key=MAPBOX_API_KEY)
        geojson = geo.json
        json_address = geojson["address"]
        lat = geojson["lat"]
        lng = geojson["lng"]
        geo_string = f"{json_address} ({lat}, {lng})"
        print(f"Geolocation for {address}: {geo_string}")
        logger.info(f"Geolocation for {address}: {geo_string}")
    except Exception as e:
        logger.error(f"Error getting geolocation for {address}: {e}")
        print(f"Error getting geolocation for {address}: {e}")
    return lat, lng


def geocode_events():
    """Placeholder — this function references undefined DB helpers (query_mongo, insert_to_*).

    The downstream modules were refactored away; this script needs full reimplementation
    using laclaugpt/pipeline_io.py for reads and src/laclaugpt_data_analysis/mongo_write.py
    for writes before it can run.
    """
    raise NotImplementedError(
        "geocode_events references undefined helpers (query_mongo, check_if_in_dashboard, "
        "insert_to_entities, insert_to_sentiments, insert_to_topics, insert_to_map, "
        "insert_to_timeline, insert_to_network, insert_to_dashboard)."
    )
