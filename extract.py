"""Extraction: API calls with retry / exception handling."""
import json
import logging
import time

import requests

import config
from config import redact

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class AuthenticationError(Exception):
    """401/403 - the whole pipeline must stop."""


def _retry_after_seconds(response, default):
    value = response.headers.get("Retry-After")
    if value is None:
        return default
    try:
        return min(max(int(value), 0), config.MAX_RETRY_AFTER)
    except ValueError:
        return default


def request_with_retry(city: dict, api_key: str):
    """Return the JSON dict for one city, or None if it must be skipped.
    Raises AuthenticationError on 401/403."""
    params = {"lat": city["lat"], "lon": city["lon"], "appid": api_key, "units": "metric"}
    total_attempts = config.MAX_RETRIES + 1
    name = city["name"]

    for attempt in range(1, total_attempts + 1):
        delay = config.RETRY_DELAYS[min(attempt - 1, len(config.RETRY_DELAYS) - 1)]
        try:
            response = requests.get(config.API_URL, params=params, timeout=config.REQUEST_TIMEOUT)
        except (requests.Timeout, requests.ConnectionError) as exc:
            logger.warning("%s: attempt %d/%d failed (%s)", name, attempt, total_attempts, type(exc).__name__)
        except requests.RequestException as exc:
            logger.error("%s: unexpected request error: %s", name, redact(exc))
            return None
        else:
            status = response.status_code
            if status == 200:
                try:
                    data = response.json()
                except ValueError:
                    logger.error("%s: HTTP 200 but invalid JSON body - skipped", name)
                    return None
                if not isinstance(data, dict):
                    logger.error("%s: unexpected JSON structure - skipped", name)
                    return None
                logger.info("%s: request succeeded (HTTP 200, attempt %d)", name, attempt)
                return data
            if status in (401, 403):
                logger.critical("%s: HTTP %d authentication/access error - stopping pipeline", name, status)
                raise AuthenticationError(f"HTTP {status}")
            if status in (400, 404):
                logger.error("%s: HTTP %d permanent error - skipping city", name, status)
                return None
            if status in RETRYABLE_STATUS:
                if status == 429:
                    delay = _retry_after_seconds(response, delay)
                logger.warning("%s: HTTP %d on attempt %d/%d", name, status, attempt, total_attempts)
            else:
                logger.error("%s: unexpected HTTP %d - skipping city", name, status)
                return None

        if attempt == total_attempts:
            logger.error("%s: failed after %d attempts - skipping city", name, total_attempts)
            return None
        logger.info("%s: retry %d in %ds", name, attempt, delay)
        time.sleep(delay)
    return None


def extract_weather_data() -> list:
    """Extract all configured cities; save successful responses to raw JSON."""
    api_key = config.get_api_key()
    results, failed = [], []
    for city in config.CITIES:
        data = request_with_retry(city, api_key)   # AuthenticationError propagates
        if data is None:
            failed.append(city["name"])
        else:
            results.append(data)
    if failed:
        logger.warning("Failed cities: %s", ", ".join(failed))
    if results:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(config.RAW_FILE, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        logger.info("Saved %d observations to %s", len(results), config.RAW_FILE.name)
    return results


def load_raw_data() -> list:
    """Read the saved raw JSON (used to replay the same dataset for idempotency tests)."""
    with open(config.RAW_FILE, encoding="utf-8") as f:
        return json.load(f)
