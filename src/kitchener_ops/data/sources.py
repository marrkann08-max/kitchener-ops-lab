"""Every dataset the project uses: where it comes from, its licence, and how to download it."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

import pandas as pd

from . import energy, phone, places, weather
from .arcgis import fetch_layer

KITCHENER_ARCGIS = "https://services1.arcgis.com/qAo1OsXi67t7XgmS/arcgis/rest/services"

KITCHENER_LICENCE = {
    "name": "Open Government Licence - The Corporation of the City of Kitchener",
    "url": "https://www.kitchener.ca/council-and-city-administration/data-and-maps/open-data-licence/",
    "attribution": "Contains information licensed under the Open Government Licence - The Corporation of the City of Kitchener",
}
ONTARIO_LICENCE = {
    "name": "Open Government Licence - Ontario",
    "url": "https://www.ontario.ca/page/open-government-licence-ontario",
    "attribution": "Contains information licensed under the Open Government Licence - Ontario",
}
CANADA_LICENCE = {
    "name": "Open Government Licence - Canada",
    "url": "https://open.canada.ca/en/open-government-licence-canada",
    "attribution": "Contains information licensed under the Open Government Licence - Canada",
}
ECCC_LICENCE = {
    "name": "Environment and Climate Change Canada Data Licence Agreement",
    "url": "https://climate.weather.gc.ca/prods_servs/attachment1_e.html",
    "attribution": "Data provided by Environment and Climate Change Canada",
}


@dataclass(frozen=True)
class Source:
    name: str
    title: str
    publisher: str
    url: str
    licence: dict
    loader: Callable[..., pd.DataFrame] = field(repr=False)
    used_for: str = ""


def _kitchener(layer: str, geometry: bool = False) -> Callable[..., pd.DataFrame]:
    return partial(fetch_layer, f"{KITCHENER_ARCGIS}/{layer}/FeatureServer", geometry=geometry)


SOURCES: dict[str, Source] = {s.name: s for s in [
    Source("contact_centre_requests", "Corporate Contact Centre Requests", "City of Kitchener",
           f"{KITCHENER_ARCGIS}/Corporate_Contact_Centre_Requests/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Corporate_Contact_Centre_Requests", geometry=True), "demand forecasting and staffing"),
    Source("phone_queue_metrics", "Phone Queue Metrics", "City of Kitchener", phone.URL, KITCHENER_LICENCE,
           phone.fetch, "call volumes, handle times and service levels for staffing"),
    Source("water_main_breaks", "Water Main Breaks", "City of Kitchener",
           f"{KITCHENER_ARCGIS}/Water_Main_Breaks/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Water_Main_Breaks", geometry=True), "break risk model"),
    Source("water_mains", "Water Mains", "City of Kitchener",
           f"{KITCHENER_ARCGIS}/Water_Mains/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Water_Mains", geometry=True), "break risk model"),
    Source("water_service_pipes", "Water Service Pipes", "City of Kitchener",
           f"{KITCHENER_ARCGIS}/Water_Service_Pipes/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Water_Service_Pipes"), "break risk model (service connections per main)"),
    Source("water_hydrants", "Water Hydrant", "City of Kitchener",
           f"{KITCHENER_ARCGIS}/Water_Hydrant/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Water_Hydrant", geometry=True), "break risk model (static pressure per main)"),
    Source("water_valves", "Water Valve", "City of Kitchener",
           f"{KITCHENER_ARCGIS}/Water_Valve/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Water_Valve", geometry=True), "consequence of failure (valve isolation segments)"),
    Source("roads", "Roads", "City of Kitchener", f"{KITCHENER_ARCGIS}/Roads/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Roads"), "break risk model (traffic, trucks and buses over each main)"),
    Source("traffic_collisions", "Traffic Collisions", "City of Kitchener",
           f"{KITCHENER_ARCGIS}/Traffic_Collisions/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Traffic_Collisions"), "road safety (later module)"),
    Source("buildings_city_owned", "Buildings City-Owned", "City of Kitchener",
           f"{KITCHENER_ARCGIS}/Buildings_City_Owned/FeatureServer", KITCHENER_LICENCE,
           _kitchener("Buildings_City_Owned"), "facility energy benchmarking"),
    Source("facility_energy", "Energy use and GHG emissions for the Broader Public Sector (2021 onward)",
           "Government of Ontario", f"https://data.ontario.ca/dataset/{energy.DATASET_ID}", ONTARIO_LICENCE,
           energy.fetch_yearly, "facility energy benchmarking"),
    Source("ontario_municipal_energy", "Energy use and GHG emissions for the Broader Public Sector, all municipalities",
           "Government of Ontario", f"https://data.ontario.ca/dataset/{energy.DATASET_ID}", ONTARIO_LICENCE,
           energy.fetch_ontario_municipal, "peer benchmarks for facility energy"),
    Source("ontario_places", "Canadian Geographical Names Database (Ontario city names in the energy file)",
           "Natural Resources Canada", places.API, CANADA_LICENCE, places.fetch, "weather for each city's facilities"),
    Source("ontario_climate_monthly", "Monthly climate summaries, every Ontario station (2020 onward)",
           "Environment and Climate Change Canada", "https://api.weather.gc.ca/collections/climate-monthly",
           ECCC_LICENCE, weather.fetch_monthly_ontario, "testing the weather adjustment across cities"),
    Source("facility_energy_2011_2020", "Energy use and GHG emissions for the Broader Public Sector (normalized 2011-2020)",
           "Government of Ontario", f"https://data.ontario.ca/dataset/{energy.DATASET_ID}", ONTARIO_LICENCE,
           energy.fetch_normalized, "facility energy trends"),
    Source("weather_daily", "Daily climate, Kitchener-Waterloo airport (stitched 1970 onward)",
           "Environment and Climate Change Canada", "https://api.weather.gc.ca/collections/climate-daily",
           ECCC_LICENCE, weather.fetch_daily, "all modules"),
    Source("weather_hourly", "Hourly climate, Kitchener-Waterloo airport (2010 onward)",
           "Environment and Climate Change Canada", "https://api.weather.gc.ca/collections/climate-hourly",
           ECCC_LICENCE, weather.fetch_hourly, "demand forecasting"),
]}
