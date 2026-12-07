-- Dwelling-unit density functions. Applied by apply_views.py before views/ (the
-- parcel units view calls du_per_acre), with check_function_bodies off since
-- du_density() reads from vw_waltham_parcel_units_2025, which doesn't exist yet
-- on a fresh DB.

-- Units per acre for a units count and an area polygon. Area is measured in
-- EPSG:26986 (meters); a geometry with no SRID is assumed to already be in 26986.
CREATE OR REPLACE FUNCTION public.du_per_acre(units double precision, area geometry)
RETURNS double precision
LANGUAGE sql IMMUTABLE PARALLEL SAFE
AS $$
    SELECT units / NULLIF(
        ST_Area(CASE WHEN ST_SRID(area) = 0 THEN area ELSE ST_Transform(area, 26986) END)
            / 4046.8564224,
        0
    )
$$;

-- Net dwelling-unit density of Waltham parcels within a polygon.
--
-- A parcel belongs to the polygon if its ST_PointOnSurface falls inside it, so a
-- parcel straddling the boundary is counted whole, in exactly one of a set of
-- non-overlapping polygons (e.g. precincts sum to the city total).
--
-- Net density: units / land area of those parcels, excluding streets, rail and
-- water (see the view), not / area of the input polygon.
--
-- area may be in any SRID; one with SRID 0 is assumed to be EPSG:26986.
-- Returns one row; units = 0 and du_per_acre = NULL when no parcels fall inside.
CREATE OR REPLACE FUNCTION public.du_density(area geometry)
RETURNS TABLE (units double precision, net_acres double precision, du_per_acre double precision)
LANGUAGE sql STABLE PARALLEL SAFE
AS $$
    WITH a AS (
        SELECT CASE WHEN ST_SRID(area) = 0 THEN ST_SetSRID(area, 26986)
                    ELSE ST_Transform(area, 26986) END AS g
    ),
    hits AS (
        SELECT p."UNITS", ST_Area(p.geom) AS m2
        FROM public.vw_waltham_parcel_units_2025 AS p, a
        WHERE p.geom && a.g  -- bbox prefilter so the parcel GiST index is used
          AND ST_Intersects(a.g, ST_PointOnSurface(p.geom))
    )
    SELECT
        COALESCE(SUM("UNITS"), 0),
        COALESCE(SUM(m2), 0) / 4046.8564224,
        SUM("UNITS") / NULLIF(SUM(m2) / 4046.8564224, 0)
    FROM hits
$$;
