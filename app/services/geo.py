"""Сервис геоаналитики: перепроецирование в метрическую СК и расчёт буферных зон."""

from dataclasses import dataclass

from pyproj import CRS, Transformer
from shapely import wkt
from shapely.geometry import Point
from shapely.ops import transform

from app.models import Apiary, ApplicationMethod

BASE_RADIUS_KM: dict[int, float] = {
    1: 5.0,
    2: 3.0,
    3: 1.5,
}

AERIAL_METHODS: set[ApplicationMethod] = {
    ApplicationMethod.AERIAL,
    ApplicationMethod.DRONE,
}
AERIAL_MULTIPLIER = 1.4


@dataclass(frozen=True, slots=True)
class AffectedApiary:
    """Результат попадания пасеки в буферную зону поля."""

    apiary: Apiary
    distance_km: float


def calculate_buffer_radius_km(danger_class: int, method: ApplicationMethod) -> float:
    """Рассчитывает радиус буферной зоны в километрах по классу опасности и способу обработки."""
    if danger_class not in BASE_RADIUS_KM:
        raise ValueError(f"Недопустимый класс опасности: {danger_class}")

    radius_km = BASE_RADIUS_KM[danger_class]
    if method in AERIAL_METHODS:
        radius_km *= AERIAL_MULTIPLIER
    return round(radius_km, 3)


def _build_local_metric_transformer(lon: float, lat: float) -> Transformer:
    """Создаёт трансформер из WGS-84 (EPSG:4326) в локальную азимутальную равнопромежуточную проекцию."""
    local_crs = CRS.from_proj4(
        f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +no_defs"
    )
    return Transformer.from_crs("EPSG:4326", local_crs, always_xy=True)


def find_affected_apiaries(
    polygon_wkt: str,
    apiaries: list[Apiary],
    buffer_radius_km: float,
) -> list[AffectedApiary]:
    """Находит все пасеки, попадающие в буферную зону вокруг полигона поля (в метрической проекции)."""
    field_geom_wgs84 = wkt.loads(polygon_wkt)
    centroid = field_geom_wgs84.centroid
    transformer = _build_local_metric_transformer(lon=centroid.x, lat=centroid.y)

    field_geom_m = transform(transformer.transform, field_geom_wgs84)
    buffer_geom_m = field_geom_m.buffer(buffer_radius_km * 1000.0)

    affected: list[AffectedApiary] = []
    for apiary in apiaries:
        apiary_point_wgs84 = Point(apiary.longitude, apiary.latitude)
        apiary_point_m = transform(transformer.transform, apiary_point_wgs84)

        if buffer_geom_m.intersects(apiary_point_m):
            distance_km = round(field_geom_m.distance(apiary_point_m) / 1000.0, 3)
            affected.append(AffectedApiary(apiary=apiary, distance_km=distance_km))

    affected.sort(key=lambda item: item.distance_km)
    return affected
