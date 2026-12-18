"""Loading into SQL Server - idempotent, transactional."""
import logging

import numpy as np
import pandas as pd

import config
from config import redact
from transform import COLUMNS

logger = logging.getLogger(__name__)

EXISTS_SQL = "SELECT 1 FROM dbo.WeatherData WHERE CityID = ? AND ObservationDateTime = ?"
INSERT_SQL = (
    f"INSERT INTO dbo.WeatherData ({', '.join(COLUMNS)}) "
    f"VALUES ({', '.join('?' * len(COLUMNS))})"
)


class DatabaseConnectionError(Exception):
    pass


def get_connection():
    try:
        import pyodbc
        return pyodbc.connect(config.get_connection_string(), timeout=15)
    except Exception as exc:  # noqa: BLE001 - driver missing, bad server, bad login...
        logger.error("Database connection failed: %s", redact(exc))
        raise DatabaseConnectionError("could not connect to SQL Server") from exc


def _to_sql(value):
    """Pandas NaN/NaT/NA -> None; numpy / Timestamp -> native Python."""
    if value is None or value is pd.NaT or (not isinstance(value, str) and pd.isna(value)):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if isinstance(value, np.generic):
        return value.item()
    return value


def load_data(df: pd.DataFrame, connection=None) -> dict:
    """Insert only NEW observations (key = CityID + ObservationDateTime).
    Existing rows (and their original LoadDateTime) are never touched."""
    inserted = skipped = 0
    conn = connection or get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        for row in df[COLUMNS].itertuples(index=False, name=None):
            values = [_to_sql(v) for v in row]
            city_id, obs = values[COLUMNS.index("CityID")], values[COLUMNS.index("ObservationDateTime")]
            cursor.execute(EXISTS_SQL, (city_id, obs))
            if cursor.fetchone():
                skipped += 1
                continue
            cursor.execute(INSERT_SQL, values)
            inserted += 1
        conn.commit()
        logger.info("Transaction committed")
    except Exception as exc:  # noqa: BLE001
        logger.error("Database error, rolling back: %s", redact(exc))
        try:
            conn.rollback()
        except Exception as rb_exc:  # noqa: BLE001
            logger.error("Rollback failed: %s", redact(rb_exc))
        raise
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    return {"inserted": inserted, "skipped": skipped}
