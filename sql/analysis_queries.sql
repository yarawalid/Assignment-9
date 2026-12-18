USE WeatherDB;
GO

-- 1) Latest observation for each city
WITH Ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY CityID ORDER BY ObservationDateTime DESC) AS rn
    FROM dbo.WeatherData
)
SELECT * FROM Ranked WHERE rn = 1;

-- 2) City with the highest temperature (based on each city's latest observation)
WITH Ranked AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY CityID ORDER BY ObservationDateTime DESC) AS rn
    FROM dbo.WeatherData
)
SELECT TOP (1) CityName, Temperature, ObservationDateTime
FROM Ranked WHERE rn = 1
ORDER BY Temperature DESC;

-- 3) Average / min / max temperature per city
SELECT CityName,
       AVG(Temperature) AS AvgTemperature,
       MIN(Temperature) AS MinTemperature,
       MAX(Temperature) AS MaxTemperature
FROM dbo.WeatherData
GROUP BY CityID, CityName;

-- 4) Total observations per city
SELECT CityName, COUNT(*) AS TotalObservations
FROM dbo.WeatherData
GROUP BY CityID, CityName;

-- 5) Duplicate business keys (expected: zero rows)
SELECT CityID, ObservationDateTime, COUNT(*) AS Cnt
FROM dbo.WeatherData
GROUP BY CityID, ObservationDateTime
HAVING COUNT(*) > 1;

-- Extra: total row count (use for idempotency evidence)
SELECT COUNT(*) AS TotalRows FROM dbo.WeatherData;
