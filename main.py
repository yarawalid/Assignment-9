"""Weather ETL: OpenWeather API -> Pandas -> SQL Server.
Run:  python main.py            (live API)
      python main.py --from-raw (replay saved data/raw_weather_data.json - idempotency tests)
"""
import argparse
import logging
import sys

import config
from extract import AuthenticationError, extract_weather_data, load_raw_data
from load import DatabaseConnectionError, load_data
from transform import transform_data, validate_data

logger = logging.getLogger("etl")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Weather ETL pipeline")
    parser.add_argument("--from-raw", action="store_true", help="use saved raw JSON instead of the API")
    args = parser.parse_args(argv)

    config.setup_logging()
    logger.info("ETL Pipeline Started")
    try:
        # ---- Extract
        logger.info("Extraction stage started")
        raw = load_raw_data() if args.from_raw else extract_weather_data()
        logger.info("Extracted records: %d", len(raw))
        logger.info("Extraction stage finished")
        if not raw:
            logger.error("No data extracted - pipeline stopped, nothing loaded")
            logger.error("Pipeline failed")
            return 1

        # ---- Transform + validate
        logger.info("Transformation stage started")
        df = transform_data(raw)
        valid, rejected = validate_data(df)
        valid.to_csv(config.TRANSFORMED_FILE, index=False)
        rejected.to_csv(config.REJECTED_FILE, index=False)
        logger.info("Transformed records: %d", len(df))
        logger.info("Valid records: %d", len(valid))
        logger.info("Rejected records: %d", len(rejected))
        logger.info("Transformation stage finished")
        if valid.empty:
            logger.error("No valid records - loading skipped")
            logger.error("Pipeline failed")
            return 1

        # ---- Load
        logger.info("Loading stage started")
        result = load_data(valid)
        logger.info("Inserted records: %d", result["inserted"])
        logger.info("Skipped duplicates: %d", result["skipped"])
        logger.info("Loading stage finished")

    except AuthenticationError:
        logger.critical("Pipeline stopped: API authentication failure")
        return 2
    except DatabaseConnectionError:
        logger.critical("Pipeline failed: database connection error")
        return 3
    except Exception as exc:  # noqa: BLE001
        logger.critical("Pipeline failed: %s", config.redact(exc))
        return 1

    logger.info("Pipeline completed successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
