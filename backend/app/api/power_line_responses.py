"""Wire shapes for the shared power-line catalog, its map features and scene edits."""

from typing import Annotated, Any, Literal

from pydantic import Field
from typing_extensions import NotRequired, TypedDict

from config.routing_task import PowerLinePin


class PowerSource(TypedDict):
    id: str
    name: str
    version: str


class PowerDataset(PowerSource):
    filename: str
    source_crs: str
    records: int
    parts: int
    types: dict[str, int]
    unknown_voltage: int
    publication_order: NotRequired[int]  # Absent in previews and older catalogs.


class PowerDatasetList(TypedDict):
    items: list[PowerDataset]


class PowerCounts(TypedDict):
    line_count: int
    inside_count: int
    cable_count: int


class ScenePowerSource(PowerSource, PowerCounts):
    pass


# Clipping to the map can yield a point or a geometry collection at its boundary.
Position = tuple[float, float]


class GeoPoint(TypedDict):
    type: Literal["Point"]
    coordinates: Position


class GeoPath(TypedDict):
    type: Literal["LineString", "MultiPoint"]
    coordinates: list[Position]


class GeoPaths(TypedDict):
    type: Literal["MultiLineString", "Polygon"]
    coordinates: list[list[Position]]


class GeoMultiPolygon(TypedDict):
    type: Literal["MultiPolygon"]
    coordinates: list[list[list[Position]]]


class GeoCollection(TypedDict):
    type: Literal["GeometryCollection"]
    geometries: list["MapGeometry"]


MapGeometry = Annotated[GeoPoint | GeoPath | GeoPaths | GeoMultiPolygon | GeoCollection, Field(discriminator="type")]


class PowerFeatureProperties(PowerSource):
    record_id: int
    part: int
    power: Literal["line", "cable"]
    kind: Literal["center", "edge"]
    voltage_label: str
    attributes: dict[str, Any]  # Original Shapefile columns are source-specific.


class PowerFeature(TypedDict):
    type: Literal["Feature"]
    properties: PowerFeatureProperties
    geometry: MapGeometry


class PowerFeatures(TypedDict):
    type: Literal["FeatureCollection"]
    features: list[PowerFeature]


class PowerExclusionPreview(TypedDict):
    features: PowerFeatures


class PowerDatasetPreview(PowerExclusionPreview):
    token: str
    base: str | None
    dataset: PowerDataset
    created_at: str
    counts: PowerCounts


class ScenePowerLayer(PowerExclusionPreview):
    status: Literal["empty_catalog", "ready", "cable_only", "no_hits"]
    selected: str | None
    sources: list[ScenePowerSource]
    pin: PowerLinePin | None
    exclusion_revision: str
    active_exclusions: int
    stale_exclusions: int


class PowerExclusionChange(TypedDict):
    changed: bool
