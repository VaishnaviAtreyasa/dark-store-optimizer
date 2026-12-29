from pathlib import Path

import osmnx as ox

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CENTER = (12.91, 77.685)
DIST_M = 6000
SPEED_MPS = 20 / 3.6


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)

    G = ox.graph_from_point(CENTER, dist=DIST_M, network_type="drive")

    for _, _, d in G.edges(data=True):
        d["time"] = d["length"] / SPEED_MPS

    ox.save_graphml(G, filepath=DATA_DIR / "roads.graphml")
    ox.plot_graph(
        G,
        show=False,
        close=True,
        save=True,
        filepath=DATA_DIR / "roads.png",
    )

    print(f"Nodes: {G.number_of_nodes()}")
    print(f"Edges: {G.number_of_edges()}")


if __name__ == "__main__":
    main()
