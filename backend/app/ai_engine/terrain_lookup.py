"""
GeoShield Terrain Lookup Service
Provides nearest-neighbor lookup against real terrain datasets to enrich
predictions with location-specific slope, elevation, NDVI, and soil moisture.
Uses:
- NER Training Data (12,000 samples with real terrain features)
- Real elevation, slope, NDVI, soil moisture data from actual NER coordinates

Performance: distances are computed with vectorized NumPy operations (not
pandas ``apply`` row-by-row), and a batch API is provided so a whole risk grid
can be enriched in a few array operations.
"""
import os
import logging
import numpy as np
import pandas as pd
from typing import Dict, List, Sequence, Tuple

logger = logging.getLogger("northstar.terrain_lookup")

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "datasets", "processed")

# Feature columns pulled from the terrain dataset.
_FEATURE_COLS = {
    "slope": "slope",
    "elevation": "elevation",
    "ndvi": "ndvi",
    "soil_moisture": "soil_moisture",
    "distance_to_road": "distance_to_road",
    "aspect": "aspect",
}

_DEFAULTS = {
    "slope": 25.0,
    "elevation": 800.0,
    "ndvi": 0.55,
    "soil_moisture": 0.35,
    "distance_to_road": 1500.0,
    "aspect": 180.0,
    "source": "defaults",
}


class TerrainLookup:
    """Nearest-neighbor terrain data enrichment for NER region."""

    def __init__(self):
        self.ner_terrain = None
        self._loaded = False
        # Precomputed NumPy views for vectorized distance math.
        self._lat_rad = None
        self._lon_rad = None
        self._feature_arrays: Dict[str, np.ndarray] = {}

    def _ensure_loaded(self):
        """Lazy-load datasets on first use and precompute arrays."""
        if self._loaded:
            return

        ner_path = os.path.join(DATA_DIR, "real_ner_training_data.csv")
        if os.path.exists(ner_path):
            try:
                self.ner_terrain = pd.read_csv(ner_path)
                logger.info(f"Loaded NER terrain data: {len(self.ner_terrain)} points")
            except Exception as e:
                logger.error(f"Failed to load NER terrain: {e}")

        if self.ner_terrain is None:
            demo_path = os.path.join(DATA_DIR, "demo_ner_data.csv")
            if os.path.exists(demo_path):
                try:
                    self.ner_terrain = pd.read_csv(demo_path)
                    logger.info(f"Loaded demo NER data: {len(self.ner_terrain)} points")
                except Exception as e:
                    logger.error(f"Failed to load demo data: {e}")

        if self.ner_terrain is not None and len(self.ner_terrain) > 0:
            self._precompute()

        self._loaded = True

    def _precompute(self):
        """Precompute radians and feature arrays once, for fast lookups."""
        ner = self.ner_terrain
        if "latitude" not in ner.columns or "longitude" not in ner.columns:
            self.ner_terrain = None
            logger.error("Terrain dataset missing latitude/longitude columns")
            return
        self._lat_rad = np.radians(ner["latitude"].to_numpy(dtype=float))
        self._lon_rad = np.radians(ner["longitude"].to_numpy(dtype=float))
        for feature, col in _FEATURE_COLS.items():
            if col in ner.columns:
                self._feature_arrays[feature] = ner[col].to_numpy(dtype=float)
            else:
                self._feature_arrays[feature] = None

    def _distances_km(self, lat: float, lng: float) -> np.ndarray:
        """Vectorized haversine distances (km) from one point to all terrain rows."""
        lat1 = np.radians(lat)
        dlat = self._lat_rad - lat1
        dlon = self._lon_rad - np.radians(lng)
        a = (
            np.sin(dlat / 2.0) ** 2
            + np.cos(lat1) * np.cos(self._lat_rad) * np.sin(dlon / 2.0) ** 2
        )
        return 6371.0 * 2.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))

    def _distances_matrix(self, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
        """Vectorized haversine distance matrix (n_points x n_terrain)."""
        lat1 = np.radians(lats)[:, None]
        dlat = self._lat_rad[None, :] - lat1
        dlon = self._lon_rad[None, :] - np.radians(lons)[:, None]
        a = (
            np.sin(dlat / 2.0) ** 2
            + np.cos(lat1) * np.cos(self._lat_rad)[None, :] * np.sin(dlon / 2.0) ** 2
        )
        return 6371.0 * 2.0 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))

    def _weighted_features(self, nearest_idx: np.ndarray, nearest_dists: np.ndarray) -> Dict:
        """Weighted-average the feature values of the selected nearest rows."""
        weights = 1.0 / (nearest_dists + 0.01)
        weights = weights / weights.sum()

        result = {}
        for feature, col in _FEATURE_COLS.items():
            arr = self._feature_arrays.get(feature)
            if arr is None:
                result[feature] = _DEFAULTS[feature]
                continue
            subset = arr[nearest_idx]
            if np.isnan(subset).any():
                median = np.nanmedian(subset)
                if np.isnan(median):
                    median = 0.0
                subset = np.where(np.isnan(subset), median, subset)
            result[feature] = float(np.average(subset, weights=weights))

        result["source"] = "terrain_lookup"
        result["nearest_distance_km"] = float(nearest_dists.min())
        result["nearest_points"] = int(len(nearest_idx))

        # Clamp values to reasonable ranges
        result["slope"] = max(0, min(90, result["slope"]))
        result["ndvi"] = max(0, min(1, result["ndvi"]))
        result["soil_moisture"] = max(0, min(1, result["soil_moisture"]))
        result["elevation"] = max(0, min(8000, result["elevation"]))
        return result

    @staticmethod
    def _select_k(distances: np.ndarray, k: int) -> np.ndarray:
        """Return indices of the k smallest distances (ascending)."""
        if k >= len(distances):
            return np.argsort(distances)
        idx = np.argpartition(distances, k)[:k]
        return idx[np.argsort(distances[idx])]

    def get_nearest_terrain(self, lat: float, lng: float, k: int = 5) -> Dict:
        """Find the k nearest terrain points and return weighted-average features.

        Returns dict with: slope, elevation, ndvi, soil_moisture, distance_to_road, aspect
        """
        self._ensure_loaded()

        if self.ner_terrain is None or len(self.ner_terrain) == 0 or self._lat_rad is None:
            return dict(_DEFAULTS)

        distances = self._distances_km(lat, lng)
        idx = self._select_k(distances, k)
        return self._weighted_features(idx, distances[idx])

    def get_nearest_terrain_batch(self, points: Sequence[Tuple[float, float]], k: int = 5) -> List[Dict]:
        """Batch version of :meth:`get_nearest_terrain`.

        Computes the distance matrix in chunks to bound memory use, then
        weighted-averages the k nearest rows for every point.
        """
        self._ensure_loaded()

        if self.ner_terrain is None or len(self.ner_terrain) == 0 or self._lat_rad is None:
            return [dict(_DEFAULTS) for _ in points]

        results: List[Dict] = []
        chunk_size = 256
        for start in range(0, len(points), chunk_size):
            chunk = points[start:start + chunk_size]
            lats = np.array([p[0] for p in chunk], dtype=float)
            lons = np.array([p[1] for p in chunk], dtype=float)
            dist_matrix = self._distances_matrix(lats, lons)
            for row in dist_matrix:
                idx = self._select_k(row, k)
                results.append(self._weighted_features(idx, row[idx]))
        return results

    def enrich_features(self, lat: float, lng: float, provided_features: Dict = None) -> Dict:
        """Enrich a single prediction request with real terrain data."""
        terrain = self.get_nearest_terrain(lat, lng)
        return self._merge_features(lat, lng, provided_features, terrain)

    def enrich_features_batch(self, points: Sequence[Tuple[float, float]],
                              provided_features: List[Dict] = None) -> List[Dict]:
        """Enrich many prediction requests at once."""
        terrains = self.get_nearest_terrain_batch(points)
        provided_list = provided_features or [None] * len(points)
        return [
            self._merge_features(pt[0], pt[1], provided_list[i] if i < len(provided_list) else None, terrains[i])
            for i, pt in enumerate(points)
        ]

    @staticmethod
    def _merge_features(lat: float, lng: float, provided_features: Dict, terrain: Dict) -> Dict:
        """Merge user-provided features with terrain lookups (shared by single/batch)."""
        provided = provided_features or {}

        def pick(key, sentinel):
            value = provided.get(key)
            if value is not None and value != sentinel:
                return value
            return terrain[key]

        enriched = {
            "latitude": lat,
            "longitude": lng,
            "slope": pick("slope", 25),
            "aspect": pick("aspect", 180),
            "elevation": pick("elevation", 500),
            "rainfall_current": provided.get("rainfall_current", 0),
            "rainfall_24hr": provided.get("rainfall_24hr", 0),
            "rainfall_7days": provided.get("rainfall_7days", provided.get("rainfall_24hr", 0)),
            "ndvi": pick("ndvi", 0.5),
            "soil_moisture": pick("soil_moisture", 0.3),
            "distance_to_road": pick("distance_to_road", 1000),
        }
        enriched["_terrain_source"] = terrain["source"]
        enriched["_nearest_distance_km"] = terrain.get("nearest_distance_km", 0)
        return enriched


# Singleton
terrain_lookup = TerrainLookup()
