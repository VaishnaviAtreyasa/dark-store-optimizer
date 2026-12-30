from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import networkx as nx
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
STORES_CSV_PATH = DATA_DIR / "stores.csv"
COVERAGE_PNG_PATH = DATA_DIR / "coverage.png"
BEST_CSV_PATH = DATA_DIR / "best.csv"
BEST_PNG_PATH = DATA_DIR / "best.png"

CENTER = (12.91, 77.685)  # (lat, lon)
DIST_M = 6000
POP_RADIUS_M = 4000
SPEED_MPS = 20 / 3.6
CUTOFF_S = 420
METRIC_CRS = "EPSG:32643"


def load_or_fetch_roads():
    if ROADS_PATH.exists():
        G = ox.load_graphml(ROADS_PATH, edge_dtypes={"time": float})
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


def extract_population(G_proj) -> pd.DataFrame:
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


def save_coverage_map(df: pd.DataFrame, stores: pd.DataFrame, pct_covered: float) -> None:
    fig, ax = plt.subplots(figsize=(8, 8))
    uncovered = df[~df["covered"]]
    covered = df[df["covered"]]

    ax.scatter(
        uncovered["lon"], uncovered["lat"],
        c="#d62728", s=10, alpha=0.8, linewidths=0, label="Uncovered",
    )
    ax.scatter(
        covered["lon"], covered["lat"],
        c="#2ca02c", s=10, alpha=0.8, linewidths=0, label="Covered",
    )
    ax.scatter(
        stores["lon"], stores["lat"],
        c="black", edgecolors="white", marker="^", s=90, linewidths=0.8,
        zorder=5, label="Stores",
    )

    ax.set_aspect(1 / np.cos(np.radians(CENTER[0])))
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title(f"Store Coverage within {CUTOFF_S}s ({pct_covered:.2f}% covered)")
    ax.legend(loc="best")
    fig.savefig(COVERAGE_PNG_PATH, dpi=150, bbox_inches="tight")
    plt.close(fig)


def find_best_site(G, df: pd.DataFrame):
    uncovered_df = df[~df["covered"]]
    uncovered_by_node = uncovered_df.groupby("node")["people"].sum().to_dict()
    candidates = sorted(uncovered_df["node"].unique())[::5]

    scores = []
    for cand in candidates:
        reached = nx.single_source_dijkstra_path_length(
            G, cand, cutoff=CUTOFF_S, weight="time"
        )
        gained = sum(uncovered_by_node.get(n, 0.0) for n in reached)
        scores.append((gained, cand))

    scores.sort(key=lambda item: item[0], reverse=True)
    print(f"Candidates evaluated: {len(candidates)}")
    print("Top 5 candidate sites:")
    for rank, (gained, node) in enumerate(scores[:5], start=1):
        lat, lon = G.nodes[node]["y"], G.nodes[node]["x"]
        print(f"  {rank}. ({lat:.6f}, {lon:.6f}) -> +{gained:.2f} people")

    best_gained, best_node = scores[0]
    best_reached = nx.single_source_dijkstra_path_length(
        G, best_node, cutoff=CUTOFF_S, weight="time"
    )
    return best_node, best_gained, best_reached


def save_best_map(
    df: pd.DataFrame,
    stores: pd.DataFrame,
    best_lat: float,
    best_lon: float,
    pct_before: float,
    pct_after: float,
) -> None:
    fig, ax = plt.subplots(figsize=(8, 8))
    still_uncovered = df[~df["covered"] & ~df["new"]]
    covered = df[df["covered"]]
    newly_covered = df[df["new"]]

    ax.scatter(
        still_uncovered["lon"], still_uncovered["lat"],
        c="#d62728", s=10, alpha=0.8, linewidths=0, label="Uncovered",
    )
    ax.scatter(
        covered["lon"], covered["lat"],
        c="#2ca02c", s=10, alpha=0.8, linewidths=0, label="Covered",
    )
    ax.scatter(
        newly_covered["lon"], newly_covered["lat"],
        c="#ff7f0e", s=12, alpha=0.9, linewidths=0, label="Newly covered",
    )
    ax.scatter(
        stores["lon"], stores["lat"],
        c="black", edgecolors="white", marker="^", s=90, linewidths=0.8,
        zorder=5, label="Stores",
    )
    ax.scatter(
        [best_lon], [best_lat],
        c="#1f77b4", edgecolors="white", marker="*", s=260, linewidths=0.9,
        zorder=6, label="Best new site",
    )

    ax.set_aspect(1 / np.cos(np.radians(CENTER[0])))
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title(f"Best New Store Site ({pct_before:.2f}% -> {pct_after:.2f}% covered)")
    ax.legend(loc="best")
    fig.savefig(BEST_PNG_PATH, dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    G = load_or_fetch_roads()
    G_proj = ox.project_graph(G, to_crs=METRIC_CRS)

    df = extract_population(G_proj)

    stores = pd.read_csv(STORES_CSV_PATH)
    to_metric = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True)
    sx_m, sy_m = to_metric.transform(stores["lon"].to_numpy(), stores["lat"].to_numpy())
    store_nodes = ox.nearest_nodes(G_proj, sx_m, sy_m)

    travel_times = nx.multi_source_dijkstra_path_length(
        G, set(store_nodes), cutoff=CUTOFF_S, weight="time"
    )
    df["covered"] = df["node"].isin(travel_times)

    total_pop = df["people"].sum()
    covered_pop = df.loc[df["covered"], "people"].sum()
    uncovered_pop = total_pop - covered_pop
    pct_before = 100 * covered_pop / total_pop

    print(f"Total population: {total_pop:.2f}")
    print(f"Cells: {len(df)}")
    print(f"Cells > 300 m from road: {(df['snap_m'] > 300).sum()}")
    print(f"People covered: {covered_pop:.2f}")
    print(f"People uncovered: {uncovered_pop:.2f}")
    print(f"Population covered: {pct_before:.2f}%")

    save_coverage_map(df, stores, pct_before)

    best_node, best_gained, best_reached = find_best_site(G, df)
    df["new"] = (~df["covered"]) & df["node"].isin(best_reached)
    df.to_csv(POP_CSV_PATH, index=False)

    best_lat, best_lon = G.nodes[best_node]["y"], G.nodes[best_node]["x"]
    pd.DataFrame(
        [{"lat": best_lat, "lon": best_lon, "people_gained": best_gained}]
    ).to_csv(BEST_CSV_PATH, index=False)

    pct_after = 100 * (covered_pop + best_gained) / total_pop
    print(f"Best site: ({best_lat:.6f}, {best_lon:.6f})")
    print(f"People gained: {best_gained:.2f}")
    print(f"Coverage before: {pct_before:.2f}%")
    print(f"Coverage after: {pct_after:.2f}%")

    save_best_map(df, stores, best_lat, best_lon, pct_before, pct_after)


if __name__ == "__main__":
    main()
