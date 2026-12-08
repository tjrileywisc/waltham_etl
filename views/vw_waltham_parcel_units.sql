-- One row per land parcel with its total dwelling units and per-parcel density
-- (du_per_acre), the input to the du_density() function in functions/.
--
-- The view name has no year, so scripts and QGIS projects don't need updating when
-- the source tables change. Which data each row came from is recorded in the
-- PARCEL_VINTAGE and UNITS_VINTAGE columns instead.
--
-- Unit counts: MassGIS's Waltham assessor data changed in FY24. From FY24 on, large
-- apartment and mixed-use parcels show far fewer units than in FY23 and earlier
-- (e.g. The Merc, 1 Moody St: 269 -> 87; 1449 Main St: 327 -> 8), and FY26 has
-- UNITS NULL on every row. So for each parcel UNITS is the larger of its FY23 and
-- FY25 counts: FY23 for the complexes FY24+ undercounts, FY25 for anything built
-- since. UNITS_VINTAGE says which year was used ('FY25' on a tie).
--
-- Only dwellings count: mixed use (USE_CODE 0xx), residential (1xx) and housing
-- authority (908). UNITS is also filled in for hotels (300), nursing homes (304),
-- offices etc., where it means rooms or suites, not homes.
--
-- A single LOC_ID can have several assessor rows (e.g. a condo complex with a row
-- per unit), so units are summed per LOC_ID. Parcels with no dwellings get 0 rather
-- than being dropped, so their land still counts toward net area.
--
-- Only true land parcels (POLY_TYPE = 'FEE') are included: streets, rail and water
-- polygons are excluded, which is what makes du_density() a *net* density.
--
-- To move to newer data, change the table names and vintage labels below.

DROP VIEW IF EXISTS public.vw_waltham_parcel_units_2025;  -- old name

CREATE OR REPLACE VIEW public.vw_waltham_parcel_units AS
WITH
fy23 AS (
    SELECT "LOC_ID", SUM("UNITS") AS units
    FROM public."M308Assess_CY23_FY23"
    WHERE "USE_CODE" ~ '^[01]' OR "USE_CODE" = '908'
    GROUP BY "LOC_ID"
),
fy25 AS (
    SELECT "LOC_ID", SUM("UNITS") AS units
    FROM public."M308Assess_CY25_FY25"
    WHERE "USE_CODE" ~ '^[01]' OR "USE_CODE" = '908'
    GROUP BY "LOC_ID"
),
parcel_units AS (
    SELECT
        p."LOC_ID",
        p."MAP_PAR_ID",
        COALESCE(fy25.units, 0) AS units_fy25,
        COALESCE(fy23.units, 0) AS units_fy23,
        p.geom
    FROM public."M308TaxPar_CY25_FY25" AS p
    LEFT JOIN fy25 ON fy25."LOC_ID" = p."LOC_ID"
    LEFT JOIN fy23 ON fy23."LOC_ID" = p."LOC_ID"
    WHERE p."POLY_TYPE" = 'FEE'
)
SELECT
    "LOC_ID",
    "MAP_PAR_ID",
    GREATEST(units_fy23, units_fy25) AS "UNITS",
    CASE WHEN units_fy23 > units_fy25 THEN 'FY23' ELSE 'FY25' END AS "UNITS_VINTAGE",
    'FY25'::text AS "PARCEL_VINTAGE",
    public.du_per_acre(GREATEST(units_fy23, units_fy25), geom) AS du_per_acre,
    geom
FROM parcel_units;
