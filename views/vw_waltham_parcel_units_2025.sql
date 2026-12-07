-- One row per land parcel with its total dwelling units and per-parcel density
-- (du_per_acre), the input to the du_density() function in functions/.
--
-- A single LOC_ID can have several assessor rows (e.g. one land parcel under a
-- condo complex with a row per unit), so UNITS is summed per LOC_ID. Parcels with
-- no assessor rows, or only NULL UNITS, get 0 rather than being dropped, so their
-- land still counts toward net area.
--
-- Uses FY25 because Waltham's FY26 assessor table (M308Assess_CY26_FY26) has UNITS
-- NULL on every row. Parcels and assessor rows come from the same vintage so their
-- LOC_IDs line up. Bump both table names together when a newer year has UNITS.
--
-- Only true land parcels (POLY_TYPE = 'FEE') are included: streets, rail and
-- water polygons are excluded, which is what makes du_density() a *net* density.

CREATE OR REPLACE VIEW public.vw_waltham_parcel_units_2025 AS
SELECT
    p."LOC_ID",
    p."MAP_PAR_ID",
    COALESCE(u."UNITS", 0) AS "UNITS",
    p.geom,
    public.du_per_acre(COALESCE(u."UNITS", 0), p.geom) AS du_per_acre
FROM
    public."M308TaxPar_CY25_FY25" AS p
LEFT JOIN (
    SELECT "LOC_ID", SUM("UNITS") AS "UNITS"
    FROM public."M308Assess_CY25_FY25"
    GROUP BY "LOC_ID"
) AS u ON u."LOC_ID" = p."LOC_ID"
WHERE
    p."POLY_TYPE" = 'FEE';
