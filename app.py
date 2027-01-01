from pathlib import Path

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

DATA_DIR = Path(__file__).resolve().parent / "data"

st.set_page_config(page_title="Blinkit dark store optimizer", layout="wide")
st.title("Blinkit dark store optimizer")


@st.cache_data
def load_data():
    pop = pd.read_csv(DATA_DIR / "pop.csv")
    stores = pd.read_csv(DATA_DIR / "stores.csv")
    best = pd.read_csv(DATA_DIR / "best.csv").iloc[0]
    return pop, stores, best


pop, stores, best = load_data()

total_pop = pop["people"].sum()
covered_pop = pop.loc[pop["covered"], "people"].sum()
gained_pop = float(best["people_gained"])
pct_today = 100 * covered_pop / total_pop
pct_after = 100 * (covered_pop + gained_pop) / total_pop

c1, c2, c3 = st.columns(3)
c1.metric("Coverage today", f"{pct_today:.2f}%")
c2.metric("Coverage with new store", f"{pct_after:.2f}%", f"+{pct_after - pct_today:.2f}%")
c3.metric("People gained", f"{gained_pop:,.0f}")

center_lat = float(pop["lat"].mean())
center_lon = float(pop["lon"].mean())
m = folium.Map(location=[center_lat, center_lon], zoom_start=13, prefer_canvas=True)

for row in pop.itertuples(index=False):
    if row.covered:
        color = "#2ca02c"
    elif row.new:
        color = "#ff7f0e"
    else:
        color = "#d62728"
    folium.CircleMarker(
        location=[row.lat, row.lon],
        radius=3,
        color=color,
        fill=True,
        fill_color=color,
        fill_opacity=0.65,
        stroke=False,
    ).add_to(m)

m.fit_bounds(
    [
        [float(pop["lat"].min()), float(pop["lon"].min())],
        [float(pop["lat"].max()), float(pop["lon"].max())],
    ]
)

for row in stores.itertuples(index=False):
    folium.CircleMarker(
        location=[row.lat, row.lon],
        radius=7,
        color="black",
        fill=True,
        fill_color="black",
        fill_opacity=1.0,
        tooltip=row.name,
        popup=row.name,
    ).add_to(m)

best_lat, best_lon = float(best["lat"]), float(best["lon"])
folium.CircleMarker(
    location=[best_lat, best_lon],
    radius=12,
    color="white",
    weight=2,
    fill=True,
    fill_color="#1f77b4",
    fill_opacity=1.0,
    tooltip="Proposed: Junnasandra Road",
    popup=f"Proposed: Junnasandra Road (+{gained_pop:,.0f} people)",
).add_to(m)

st_folium(m, returned_objects=[], height=600, use_container_width=True)

st.caption(
    "Colours: green = covered, orange = newly covered, red = uncovered, "
    "black = existing stores, blue = proposed site."
)
st.caption(
    "Note: Existing store locations come from Google Maps listings, delivery travel "
    "assumes a constant 20 km/h road speed (7-minute cutoff), and all results are estimates."
)
