# Weather ETL – OpenWeather API → Pandas → SQL Server

## Setup
1. `pip install -r requirements.txt` (also install *ODBC Driver 17/18 for SQL Server*).
2. Copy `.env.example` to `.env` and fill in `OPENWEATHER_API_KEY` and the DB settings. `.env` is git-ignored – never commit it.
3. Run `sql/create_database.sql` in SSMS (creates `WeatherDB` + `dbo.WeatherData`).

## Run
```
python main.py              # live API -> data/raw_weather_data.json -> transform -> load
python main.py --from-raw   # replay the SAVED raw JSON (use this to test idempotency)
```
Exit codes: 0 ok, 1 no data / unexpected error, 2 API auth failure, 3 DB connection failure.

## Design notes
- **Retry:** 1 initial + 3 retries, waits 2/4/8 s; 429 honours `Retry-After` (capped at 60 s); 400/404 skip the city; 401/403 stop the pipeline; timeout = 10 s.
- **Cleaning:** missing numerics stay NULL (zero would be a fake measurement).
- **Idempotency (2 layers):** loader checks `(CityID, ObservationDateTime)` before each insert, and the DB has a `UNIQUE` constraint on the same key. `LoadDateTime` is never used for duplicate detection and existing rows are never updated/deleted.
- **Security:** API key / DB password only from `.env`; log messages are redacted.

## Tests (`pytest -q`) – covers TC01–TC10 with mocked responses
## Evidence to collect for submission
1. Run `python main.py` once, then `python main.py --from-raw` three times → `logs/etl.log` should show `Inserted records: 0 / Skipped duplicates: N` on replays.
2. In SSMS: `SELECT COUNT(*) FROM dbo.WeatherData;` after run 1 and after replays (same number), plus query #5 in `sql/analysis_queries.sql` (zero rows).
3. Run `python main.py` again later (new observations insert; old rows keep their original `LoadDateTime`).
4. Take SQL Server screenshots and a `pytest -q` screenshot.
