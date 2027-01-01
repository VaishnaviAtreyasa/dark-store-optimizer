import math
from pathlib import Path

import networkx as nx
import osmnx as ox
import pandas as pd
from pyproj import Transformer

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ROADS_PATH = DATA_DIR / "roads.graphml"
POP_CSV_PATH = DATA_DIR / "pop.csv"
STORES_CSV_PATH = DATA_DIR / "stores.csv"
OUT_CSV_PATH = DATA_DIR / "sensitivity.csv"

SPEEDS_KMH = (15, 20, 25)
CUTOFF_S = 420
REF_LAT, REF_LON = 12.906330, 77.683898
METRIC_CRS = "EPSG:32643"


def main() -> None:
    G = ox.load_graphml(ROADS_PATH, edge_dtypes={"length": float})
    G_proj = ox.project_graph(G, to_crs=METRIC_CRS)

    pop = pd.read_csv(POP_CSV_PATH)
    total_pop = float(pop["people"].sum())

    stores = pd.read_csv(STORES_CSV_PATH)
    to_metric = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True)
    sx_m, sy_m = to_metric.transform(stores["lon"].to_numpy(), stores["lat"].to_numpy())
    store_nodes = set(ox.nearest_nodes(G_proj, sx_m, sy_m))
    ref_x, ref_y = to_metric.transform(REF_LON, REF_LAT)

    rows = []
    for speed_kmh in SPEEDS_KMH:
        speed_mps = speed_kmh / 3.6
        for _, _, d in G.edges(data=True):
            d["time"] = d["length"] / speed_mps

        travel_times = nx.multi_source_dijkstra_path_length(
            G, store_nodes, cutoff=CUTOFF_S, weight="time"
        )
        covered_mask = pop["node"].isin(travel_times)
        covered_pop = float(pop.loc[covered_mask, "people"].sum())
        pct_today = 100 * covered_pop / total_pop

        uncovered_df = pop[~covered_mask]
        uncovered_by_node = uncovered_df.groupby("node")["people"].sum().to_dict()
        candidates = sorted(uncovered_df["node"].unique())[::5]

        best_gained = 0.0
        best_node = None
        for cand in candidates:
            reached = nx.single_source_dijkstra_path_length(
                G, cand, cutoff=CUTOFF_S, weight="time"
            )
            gained = sum(uncovered_by_node.get(n, 0.0) for n in reached)
            if gained > best_gained:
                best_gained = gained
                best_node = cand

        if best_node is not None:
            best_lat = float(G.nodes[best_node]["y"])
            best_lon = float(G.nodes[best_node]["x"])
            bx, by = to_metric.transform(best_lon, best_lat)
            dist_m = math.hypot(bx - ref_x, by - ref_y)
        else:
            best_lat = best_lon = dist_m = float("nan")

        pct_after = 100 * (covered_pop + best_gained) / total_pop
        rows.append(
            {
                "speed_kmh": speed_kmh,
                "candidates": len(candidates),
                "coverage_today_pct": round(pct_today, 2),
                "best_lat": round(best_lat, 6),
                "best_lon": round(best_lon, 6),
                "people_gained": round(best_gained, 2),
                "coverage_after_pct": round(pct_after, 2),
                "dist_from_base_m": round(dist_m, 1),
            }
        )

    results = pd.DataFrame(rows)
    results.to_csv(OUT_CSV_PATH, index=False)
    print(results.to_string(index=False))


if __name__ == "__main__":
    main()
