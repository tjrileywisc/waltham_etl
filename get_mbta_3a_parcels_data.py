import geopandas as gpd

from massgis_api import MassGISAPI
from connect_db import get_db
import constants

TABLE_NAME = "waltham_mbta_3a_parcels"

con = get_db()

api = MassGISAPI(service="MBTA_Communities_3A_District_Atlas", layer=1)
features = api.query(where="MUNIID=308")

gdf = gpd.GeoDataFrame.from_features(features)
gdf.set_crs(epsg=constants.DEFAULT_CRS, inplace=True)

gdf.to_postgis(TABLE_NAME, con, if_exists="replace")
print(f"Wrote {len(gdf)} rows to '{TABLE_NAME}'")
