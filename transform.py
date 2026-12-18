"""Transformation, cleaning and data-quality validation."""
import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

COLUMNS = [
    "CityID", "CityName", "CountryCode", "Latitude", "Longitude", "Temperature",
    "FeelsLike", "MinTemperature", "MaxTemperature", "Humidity", "Pressure",
    "WindSpeed", "Cloudiness", "WeatherCondition", "WeatherDescription",
    "ObservationDateTime", "TemperatureDifference", "LoadDateTime",
]
INT_COLS = ["CityID", "Humidity", "Pressure", "Cloudiness"]
FLOAT_COLS = ["Latitude", "Longitude", "Temperature", "FeelsLike",
              "MinTemperature", "MaxTemperature", "WindSpeed"]
STR_COLS = ["CityName", "CountryCode", "WeatherCondition", "WeatherDescription"]
KEYS = ["CityID", "ObservationDateTime"]


def _get(d, *path):
    """Safe nested access: returns None if any level is missing."""
    cur = d
    for p in path:
        try:
            cur = cur[p]
        except (KeyError, IndexError, TypeError):
            return None
    return cur


def _flatten(item: dict) -> dict:
    return {
        "CityID": _get(item, "id"),
        "CityName": _get(item, "name"),
        "CountryCode": _get(item, "sys", "country"),
        "Latitude": _get(item, "coord", "lat"),
        "Longitude": _get(item, "coord", "lon"),
        "Temperature": _get(item, "main", "temp"),
        "FeelsLike": _get(item, "main", "feels_like"),
        "MinTemperature": _get(item, "main", "temp_min"),
        "MaxTemperature": _get(item, "main", "temp_max"),
        "Humidity": _get(item, "main", "humidity"),
        "Pressure": _get(item, "main", "pressure"),
        "WindSpeed": _get(item, "wind", "speed"),
        "Cloudiness": _get(item, "clouds", "all"),
        "WeatherCondition": _get(item, "weather", 0, "main"),
        "WeatherDescription": _get(item, "weather", 0, "description"),
        "ObservationDateTime": _get(item, "dt"),
    }


def transform_data(raw: list) -> pd.DataFrame:
    """Flatten, clean and enrich raw JSON into the 18-column DataFrame."""
    df = pd.DataFrame([_flatten(i) for i in raw if isinstance(i, dict)],
                      columns=COLUMNS[:16])

    # Cleaning: trim text; missing text stays null (not invented)
    for c in STR_COLS:
        df[c] = df[c].where(df[c].isna(), df[c].astype(str).str.strip())
    # Types: bad / missing numerics become NaN (NOT zero - zero would be a false measurement)
    for c in FLOAT_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    for c in INT_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce").round().astype("Int64")

    # Unix timestamp -> UTC datetime (naive, matches DATETIME2)
    ts = pd.to_numeric(df["ObservationDateTime"], errors="coerce")
    df["ObservationDateTime"] = pd.to_datetime(ts, unit="s", utc=True, errors="coerce").dt.tz_localize(None)

    df["TemperatureDifference"] = (df["Temperature"] - df["FeelsLike"]).round(2)
    df["LoadDateTime"] = pd.Timestamp.now(tz="UTC").tz_localize(None)

    # Remove duplicates on the business key (rows with null keys are kept for validation to reject)
    dup = df.duplicated(subset=KEYS, keep="first") & df[KEYS].notna().all(axis=1)
    df = df[~dup].reset_index(drop=True)
    return df[COLUMNS]


def validate_data(df: pd.DataFrame):
    """Apply data-quality rules. Returns (valid_df, rejected_df)."""
    def ok(mask):
        return mask.fillna(False).astype(bool)

    rules = {
        "CityID is null": ok(df["CityID"].notna()),
        "CityName null/empty": ok(df["CityName"].notna() & (df["CityName"].fillna("") != "")),
        "CountryCode must be EG": ok(df["CountryCode"].eq("EG")),
        "Temperature null/non-numeric": ok(df["Temperature"].notna()),
        "Humidity not in 0-100": ok(df["Humidity"].between(0, 100)),
        "Cloudiness not in 0-100": ok(df["Cloudiness"].between(0, 100)),
        "WindSpeed must be >= 0": ok(df["WindSpeed"] >= 0),
        "Latitude not in -90..90": ok(df["Latitude"].between(-90, 90)),
        "Longitude not in -180..180": ok(df["Longitude"].between(-180, 180)),
        "ObservationDateTime invalid": ok(df["ObservationDateTime"].notna()),
    }
    reasons = pd.Series("", index=df.index)
    for msg, passed in rules.items():
        reasons[~passed] = reasons[~passed] + msg + "; "
    bad = reasons != ""
    rejected = df[bad].copy()
    rejected["RejectionReason"] = reasons[bad].str.rstrip("; ")
    return df[~bad].reset_index(drop=True), rejected.reset_index(drop=True)
