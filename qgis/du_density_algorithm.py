"""QGIS Processing Toolbox algorithm: Waltham > Dwelling units per acre (net).

A thin wrapper around the public.du_density() database function (functions/du_density.sql),
so the density math lives only in the database and QGIS and Python analysis agree.

For each input polygon it adds units, net_acres and du_per_acre: the dwelling units on
Waltham land parcels whose point-on-surface falls in the polygon, divided by those
parcels' land area (streets, rail and water excluded).

Install: Settings > Options > Processing > Scripts > Scripts folder(s), add this
qgis/ directory. The tool appears under Scripts > Waltham in the Processing Toolbox.
Respects "Selected features only" on the input, and works in batch mode, models and
processing.run("script:waltham_du_density", {...}).
"""

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterProviderConnection,
    QgsProcessingUtils,
    QgsProviderRegistry,
)
from qgis.PyQt.QtCore import QCoreApplication, QMetaType

# Geometries sent per SQL statement. Each is inlined as hex WKB, so this bounds
# statement size for layers with many or very detailed polygons.
CHUNK_SIZE = 200

OUTPUT_FIELDS = ("units", "net_acres", "du_per_acre")


class DuDensityAlgorithm(QgsProcessingAlgorithm):
    INPUT = "INPUT"
    CONNECTION = "CONNECTION"
    OUTPUT = "OUTPUT"

    def tr(self, s):
        return QCoreApplication.translate("DuDensityAlgorithm", s)

    def createInstance(self):
        return DuDensityAlgorithm()

    def name(self):
        return "waltham_du_density"

    def displayName(self):
        return self.tr("Dwelling units per acre (net)")

    def group(self):
        return self.tr("Waltham")

    def groupId(self):
        return "waltham"

    def shortHelpString(self):
        return self.tr(
            "Adds units, net_acres and du_per_acre to each input polygon by calling the "
            "du_density() function in the walthamdata PostGIS database.\n\n"
            "A parcel counts toward a polygon if its point-on-surface falls inside it, so "
            "non-overlapping polygons (wards, zones) never double-count. Density is net: "
            "units / land area of those parcels, excluding streets, rail and water.\n\n"
            "Unit counts come from the assessor table referenced by "
            "vw_waltham_parcel_units_YYYY in the database. du_per_acre is NULL where a "
            "polygon contains no parcels."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT,
                self.tr("Input polygons"),
                [QgsProcessing.SourceType.TypeVectorPolygon],
            )
        )
        self.addParameter(
            QgsProcessingParameterProviderConnection(
                self.CONNECTION,
                self.tr("Database connection"),
                "postgres",
                defaultValue="walthamdata",
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT,
                self.tr("Dwelling unit density"),
                QgsProcessing.SourceType.TypeVectorPolygon,
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, self.INPUT))

        connection_name = self.parameterAsConnectionName(parameters, self.CONNECTION, context)
        connection = QgsProviderRegistry.instance().providerMetadata("postgres").findConnection(
            connection_name
        )
        if connection is None:
            raise QgsProcessingException(
                self.tr("No PostgreSQL connection named '{}'").format(connection_name)
            )

        new_fields = QgsFields()
        for name in OUTPUT_FIELDS:
            new_fields.append(QgsField(name, QMetaType.Type.Double))
        fields = QgsProcessingUtils.combineFields(source.fields(), new_fields)

        sink, dest_id = self.parameterAsSink(
            parameters, self.OUTPUT, context, fields, source.wkbType(), source.sourceCrs()
        )
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, self.OUTPUT))

        to_26986 = QgsCoordinateTransform(
            source.sourceCrs(), QgsCoordinateReferenceSystem("EPSG:26986"), context.transformContext()
        )

        # parameterAsSource already honours "Selected features only".
        features = list(source.getFeatures())
        total = len(features) or 1

        for start in range(0, len(features), CHUNK_SIZE):
            if feedback.isCanceled():
                break
            chunk = features[start : start + CHUNK_SIZE]
            results = self._query_chunk(connection, chunk, to_26986, feedback)

            for i, feature in enumerate(chunk):
                out = QgsFeature(fields)
                out.setGeometry(feature.geometry())
                out.setAttributes(feature.attributes() + list(results.get(i, (None, None, None))))
                sink.addFeature(out, QgsFeatureSink.Flag.FastInsert)
            feedback.setProgress(100 * (start + len(chunk)) / total)

        return {self.OUTPUT: dest_id}

    def _query_chunk(self, connection, chunk, transform, feedback):
        """Return {index in chunk: (units, net_acres, du_per_acre)} for features with geometry."""
        rows = []
        for i, feature in enumerate(chunk):
            geom = feature.geometry()
            if geom.isNull() or geom.isEmpty():
                continue
            geom.transform(transform)
            # Hex WKB contains only [0-9A-F], so inlining it is injection-safe.
            rows.append(f"({i}, '{bytes(geom.asWkb().toHex()).decode()}')")
        if not rows:
            return {}

        sql = (
            "SELECT g.i, d.units, d.net_acres, d.du_per_acre "
            f"FROM (VALUES {', '.join(rows)}) AS g(i, wkb), "
            "LATERAL public.du_density(ST_GeomFromWKB(decode(g.wkb, 'hex'), 26986)) AS d"
        )
        try:
            result = connection.executeSql(sql, feedback)
        except Exception as e:
            raise QgsProcessingException(
                self.tr("du_density() query failed - has apply_views.py been run? {}").format(e)
            )
        return {int(r[0]): tuple(None if v is None else float(v) for v in r[1:]) for r in result}
