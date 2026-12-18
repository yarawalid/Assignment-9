# Test Evidence

## Exception-handling tests (pytest -v, mocked responses)
```
============================= test session starts ==============================
platform linux -- Python 3.12.3, pytest-9.2.0, pluggy-1.7.0 -- /usr/bin/python
cachedir: .pytest_cache
rootdir: /home/claude/Weather_ETL
plugins: platformdirs-4.13.0
collecting ... collected 19 items

tests/test_pipeline.py::test_tc01_success PASSED                         [  5%]
tests/test_pipeline.py::test_tc02_invalid_key_stops PASSED               [ 10%]
tests/test_pipeline.py::test_tc03_permanent_error_no_retry[400] PASSED   [ 15%]
tests/test_pipeline.py::test_tc03_permanent_error_no_retry[404] PASSED   [ 21%]
tests/test_pipeline.py::test_tc04_429_respects_retry_after PASSED        [ 26%]
tests/test_pipeline.py::test_tc04_retry_after_capped PASSED              [ 31%]
tests/test_pipeline.py::test_tc05_5xx_retry_policy[502] PASSED           [ 36%]
tests/test_pipeline.py::test_tc05_5xx_retry_policy[503] PASSED           [ 42%]
tests/test_pipeline.py::test_tc05_5xx_retry_policy[504] PASSED           [ 47%]
tests/test_pipeline.py::test_tc06_timeout_then_success PASSED            [ 52%]
tests/test_pipeline.py::test_invalid_json_skipped PASSED                 [ 57%]
tests/test_pipeline.py::test_all_cities_fail_returns_empty PASSED        [ 63%]
tests/test_pipeline.py::test_transform_shape_and_values PASSED           [ 68%]
tests/test_pipeline.py::test_duplicates_removed_in_pandas PASSED         [ 73%]
tests/test_pipeline.py::test_tc07_invalid_records_rejected PASSED        [ 78%]
tests/test_pipeline.py::test_tc08_idempotent_replay PASSED               [ 84%]
tests/test_pipeline.py::test_new_rows_still_inserted_and_old_untouched PASSED [ 89%]
tests/test_pipeline.py::test_tc09_connection_failure PASSED              [ 94%]
tests/test_pipeline.py::test_tc10_insert_error_rolls_back PASSED         [100%]

============================== 19 passed ==============================
```

| ID | Scenario | Covered by test |
|---|---|---|
| TC01 | Valid request | test_tc01_success |
| TC02 | Invalid API key stops pipeline | test_tc02_invalid_key_stops |
| TC03 | 400/404 skip city, no retry | test_tc03_permanent_error_no_retry |
| TC04 | 429 + Retry-After | test_tc04_* |
| TC05 | 502/503/504 retry 2/4/8s | test_tc05_5xx_retry_policy |
| TC06 | Timeout / connection error retry | test_tc06_timeout_then_success |
| TC07 | Invalid JSON attributes rejected | test_tc07_invalid_records_rejected |
| TC08 | Replay x3, no duplicates | test_tc08_idempotent_replay |
| TC09 | DB connection failure | test_tc09_connection_failure |
| TC10 | Insert error rolls back | test_tc10_insert_error_rolls_back |

## Idempotency evidence
**TO FILL after running against your real SQL Server** (the unit tests above prove the logic with a fake DB):
1. `python main.py` then `SELECT COUNT(*) FROM dbo.WeatherData;` -> ___
2. `python main.py --from-raw` x3, row count each time -> ___ (must not change)
3. Paste etl.log lines showing `Inserted records: 0`
4. Query #5 in analysis_queries.sql -> 0 rows
5. `python main.py` later -> new rows inserted, old LoadDateTime unchanged
