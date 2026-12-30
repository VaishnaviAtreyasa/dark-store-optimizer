from pathlib import Path

import geopandas as gpd
import numpy as np
import osmnx as ox
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.mask import mask
from rasterio.transform import xy
from shapely.geometry import Point

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ROADS_PATH = DATA_DIR / "roads.graphml"
POP_RASTER_PATH = DATA_DIR / "ind_pop.tif"
POP_CSV_PATH = DATA_DIR / "pop.csv"

CENTER = (12.91, 77.685)  # (lat, lon)
DIST_M = 6000
POP_RADIUS_M = 4000
SPEED_MPS = 20 / 3.6
METRIC_CRS = "EPSG:32643"


def load_or_fetch_roads():
    if ROADS_PATH.exists():
        G = ox.load_graphml(ROADS_PATH)
    else:
        G = ox.graph_from_point(CENTER, dist=DIST_M, network_type="drive")
        for _, _, d in G.edges(data=True):
            d["time"] = d["length"] / SPEED_MPS
        ox.save_graphml(G, filepath=ROADS_PATH)
        ox.plot_graph(
            G,
            show=False,
            close=True,
            save=True,
            filepath=DATA_DIR / "roads.png",
        )
    print(f"Nodes: {G.number_of_nodes()}")
    print(f"Edges: {G.number_of_edges()}")
    return G


def extract_population(G) -> pd.DataFrame:
    center_gdf = gpd.GeoSeries(
        [Point(CENTER[1], CENTER[0])], crs="EPSG:4326"
    ).to_crs(METRIC_CRS)
    circle_metric = center_gdf.buffer(POP_RADIUS_M)

    with rasterio.open(POP_RASTER_PATH) as src:
        clip_geom = circle_metric.to_crs(src.crs).iloc[0]
        arr, out_transform = mask(src, [clip_geom], crop=True, filled=True)
        band = arr[0].astype(float)
        if src.nodata is not None:
            band[arr[0] == src.nodata] = np.nan

        rows, cols = np.where(np.isfinite(band) & (band > 0))
        people = band[rows, cols]
        xs, ys = xy(out_transform, rows, cols, offset="center")
        xs = np.asarray(xs)
        ys = np.asarray(ys)

        to_wgs84 = Transformer.from_crs(src.crs, "EPSG:4326", always_xy=True)
        lons, lats = to_wgs84.transform(xs, ys)

        to_metric = Transformer.from_crs(src.crs, METRIC_CRS, always_xy=True)
        xs_m, ys_m = to_metric.transform(xs, ys)

    G_proj = ox.project_graph(G, to_crs=METRIC_CRS)
    nodes, snap_m = ox.nearest_nodes(G_proj, xs_m, ys_m, return_dist=True)

    return pd.DataFrame(
        {
            "lon": lons,
            "lat": lats,
            "people": people,
            "node": nodes,
            "snap_m": snap_m,
        }
    )


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    G = load_or_fetch_roads()

    df = extract_population(G)
    df.to_csv(POP_CSV_PATH, index=False)

    print(f"Total population: {df['people'].sum():.2f}")
    print(f"Cells: {len(df)}")
    print(f"Cells > 300 m from road: {(df['snap_m'] > 300).sum()}")


if __name__ == "__main__":
    main()
