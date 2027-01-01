# Blinkit dark store optimizer

Where should Blinkit open its next dark store in a 4 km area around Sarjapur Road, Bengaluru `(12.91, 77.685)` to cover the most unserved people within a 10-minute delivery window?

**Live app:** https://dark-store-optimizer-9dasuogzbd6brjrpch6rlz.streamlit.app/

![Best new dark store site map](data/best.png)

## Result (estimates at 20 km/h)

For the 4 km radius circle around Sarjapur Road (`294,044.50` estimated people across `5,557` populated cells, with `10` existing stores from `data/stores.csv`):

- **Coverage before:** `67.49%` (`198,462.75` people covered, `95,581.75` uncovered)
- **Proposed site:** Junnasandra Road `(12.906330, 77.683898)`
- **People gained:** `43,715.28`
- **Coverage after:** `82.36%` (`+14.87` percentage points)

## Method

1. **Roads:** Downloaded the OpenStreetMap drive network within 6 km of `(12.91, 77.685)` using OSMnx (`16,122` nodes, `37,901` edges) and cached it in `data/roads.graphml`.
2. **Population:** Clipped the WorldPop 2026 R2025A population raster (`data/ind_pop.tif`) to a 4 km circle drawn in `EPSG:32643`, kept cells with population above 0, and snapped each cell to its nearest road node (`data/pop.csv`).
3. **Travel time:** Modeled a 10-minute promise as 3 minutes picking plus a 7-minute ride (`420` s cutoff) at `20 km/h`.
4. **Current coverage:** Ran multi-source Dijkstra (`nx.multi_source_dijkstra_path_length`) outward from the 10 snapped store nodes with `cutoff=420` s.
5. **Candidate search:** Tested every 5th sorted unique uncovered road node (`149` candidates at 20 km/h) with single-source Dijkstra (`cutoff=420` s) and picked the node reaching the most uncovered people (`data/best.csv`).

## Speed sensitivity (`data/sensitivity.csv`)

Same 420 s cutoff and every-5th-uncovered-node method, varying assumed road speed:

| Speed (km/h) | Candidates | Coverage today (%) | Best lat | Best lon | People gained | Coverage after (%) | Distance from 20 km/h site (m) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 15 | 223 | 50.27 | 12.911269 | 77.682878 | 33,384.53 | 61.62 | 557.9 |
| 20 | 149 | 67.49 | 12.906330 | 77.683898 | 43,715.28 | 82.36 | 0.0 |
| 25 | 100 | 78.11 | 12.908319 | 77.691552 | 41,938.73 | 92.37 | 859.8 |

## Limitations

- The existing store list (`10` stores) comes from Google Maps listings and may be incomplete.
- Population counts are a modelled alpha estimate (WorldPop 2026 R2025A), not census counts.
- Travel time assumes one constant speed across all roads (no traffic, signals, or road-class speed differences).
- `527` of `5,557` populated cells are more than `300` m from the nearest drive road node.
- Rent, order demand, store capacity, and competitors are not considered.

## Run locally

1. Create a Python 3.13 virtual environment and install dependencies:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

2. (Needed only to re-run `src/analysis.py`) Download the WorldPop India 2026 constrained 100 m raster from https://hub.worldpop.org/geodata/listing?id=135 and save it as `data/ind_pop.tif`.

3. Run the scripts or app:

```powershell
.venv\Scripts\python.exe src\analysis.py
.venv\Scripts\python.exe src\sensitivity.py
.venv\Scripts\python.exe -m streamlit run app.py
```
