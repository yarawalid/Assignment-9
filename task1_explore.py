"""Task 1 - explore the Current Weather API (one city). Key is read from .env."""
import json
import requests
import config

params = {"lat": 30.0444, "lon": 31.2357, "appid": config.get_api_key(), "units": "metric"}
response = requests.get(config.API_URL, params=params, timeout=10)
print("HTTP Status Code:", response.status_code)
print(json.dumps(response.json(), indent=2, ensure_ascii=False))
