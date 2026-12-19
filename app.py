import streamlit as st
import plotly.graph_objects as go
import numpy as np

# ATMOSPHERE-X: local synthetic cyclone research demo.
# No map tiles, geocoding, API keys, remote data calls, or alert delivery.

st.set_page_config(
    page_title="ATMOSPHERE-X | Cyclone Lab",
    page_icon="🌀",
    layout="wide",
)

st.title("ATMOSPHERE-X | Cyclone trajectory lab")
st.caption("LOCAL DEMONSTRATION · SYNTHETIC DATA · NO EXTERNAL MAP SERVICES")

# Simplified illustrative coastline outlines (longitude, latitude).
# These are schematic shapes, not a licensed navigational basemap.
LAND = {
    "North America": [(-168, 70), (-145, 72), (-125, 60), (-110, 55), (-95, 50), (-82, 25), (-97, 15), (-110, 25), (-125, 32), (-135, 52), (-155, 58), (-168, 70)],
    "South America": [(-81, 12), (-70, 10), (-50, 0), (-42, -20), (-55, -55), (-70, -50), (-77, -25), (-81, 12)],
    "Greenland": [(-52, 83), (-25, 78), (-35, 60), (-55, 58), (-65, 72), (-52, 83)],
    "Europe": [(-10, 72), (10, 72), (30, 60), (40, 50), (25, 36), (5, 40), (-10, 50), (-10, 72)],
    "Africa": [(-17, 35), (10, 37), (35, 30), (50, 10), (40, -15), (25, -35), (15, -34), (0, -20), (-10, 5), (-17, 35)],
    "Asia": [(30, 60), (50, 75), (100, 75), (140, 60), (160, 50), (145, 35), (120, 20), (100, 5), (75, 10), (55, 25), (40, 40), (30, 60)],
    "Australia": [(112, -11), (130, -10), (153, -25), (145, -40), (120, -35), (112, -11)],
    "Madagascar": [(49, -12), (51, -16), (49, -25), (45, -20), (49, -12)],
}

def cyclone_track():
    hours = np.arange(0, 73, 3, dtype=int)
    t = hours / 72.0
    lat = 18.0 + 12.0 * t + 1.5 * np.sin(np.pi * t)
    lon = -55.0 + 18.0 * t
    wind = 110.0 + 45.0 * np.sin(np.pi * t) + 10.0 * np.cos(2 * np.pi * t)
    return hours, lat, lon, wind

def geodesic_approx_circle(lat, lon, radius_km, points=120):
    angle = np.linspace(0.0, 2.0 * np.pi, points)
    dlat = radius_km / 111.0
    cos_lat = max(abs(np.cos(np.radians(lat))), 0.15)
    dlon = radius_km / (111.0 * cos_lat)
    return lon + dlon * np.cos(angle), lat + dlat * np.sin(angle)

hours, track_lat, track_lon, wind = cyclone_track()

with st.sidebar:
    st.header("Simulation controls")
    forecast_hour = st.slider("Forecast time (hours)", 0, 72, 36, 3)
    show_track = st.checkbox("Show trajectory", True)
    show_zones = st.checkbox("Show illustrative risk zones", True)
    show_land = st.checkbox("Show land outlines", True)
    st.caption("All values are synthetic. Zone radii are visualization parameters, not calibrated hazard thresholds.")

idx = int(forecast_hour // 3)
center_lat = float(track_lat[idx])
center_lon = float(track_lon[idx])
current_wind = float(wind[idx])

fig = go.Figure()

# Land outlines are embedded in this file and drawn locally by Plotly.
if show_land:
    for name, points in LAND.items():
        x, y = zip(*points)
        fig.add_trace(go.Scatter(
            x=x, y=y, mode="lines", fill="toself",
            fillcolor="#29445D",
            line=dict(color="#7893AD", width=1.2),
            name=name, hovertemplate=f"{name} · schematic outline<extra></extra>",
        ))

# Graticule.
for longitude in range(-180, 181, 30):
    fig.add_trace(go.Scatter(
        x=[longitude, longitude], y=[-85, 85], mode="lines",
        line=dict(color="rgba(130,170,205,0.17)", width=1),
        hoverinfo="skip", showlegend=False,
    ))
for latitude in range(-60, 91, 30):
    fig.add_trace(go.Scatter(
        x=[-180, 180], y=[latitude, latitude], mode="lines",
        line=dict(color="rgba(130,170,205,0.17)", width=1),
        hoverinfo="skip", showlegend=False,
    ))

if show_zones:
    zones = [
        (150, "Outer illustrative zone", "rgba(255,209,102,0.13)", "#FFD166"),
        (100, "Middle illustrative zone", "rgba(255,159,67,0.20)", "#FF9F43"),
        (50, "Inner illustrative zone", "rgba(255,80,80,0.28)", "#FF5050"),
    ]
    for radius, label, fill, line_color in zones:
        zone_lon, zone_lat = geodesic_approx_circle(center_lat, center_lon, radius)
        fig.add_trace(go.Scatter(
            x=zone_lon, y=zone_lat, mode="lines", fill="toself",
            fillcolor=fill, line=dict(color=line_color, width=1.5),
            name=f"{label} · {radius} km", hoverinfo="skip",
        ))

if show_track:
    fig.add_trace(go.Scatter(
        x=track_lon, y=track_lat, mode="lines+markers",
        line=dict(color="#00C8FF", width=3),
        marker=dict(size=6, color="#00C8FF"),
        name="Synthetic cyclone trajectory",
        customdata=np.column_stack((hours, wind)),
        hovertemplate="Forecast: %{customdata[0]} h<br>Wind: %{customdata[1]:.0f} km/h<extra></extra>",
    ))

fig.add_trace(go.Scatter(
    x=[center_lon], y=[center_lat], mode="markers+text",
    marker=dict(size=15, color="#FF3030", line=dict(color="#FFFFFF", width=2)),
    text=["CYCLONE"], textposition="top center", name="Selected position",
    hovertemplate=f"Hour: {forecast_hour} h<br>Latitude: {center_lat:.2f}°<br>Longitude: {center_lon:.2f}°<extra></extra>",
))

fig.update_layout(
    height=650,
    paper_bgcolor="#101827",
    plot_bgcolor="#101D30",
    font=dict(color="#EAF2FA"),
    margin=dict(l=12, r=12, t=15, b=12),
    legend=dict(orientation="h", yanchor="bottom", y=0.01, xanchor="left", x=0.01,
                bgcolor="rgba(10,20,35,0.75)"),
    xaxis=dict(title="Longitude", range=[-180, 180], dtick=30, color="#B9C9D9",
               gridcolor="rgba(130,170,205,0.12)", zeroline=False),
    yaxis=dict(title="Latitude", range=[-85, 85], dtick=15, color="#B9C9D9",
               gridcolor="rgba(130,170,205,0.12)", zeroline=False,
               scaleanchor="x", scaleratio=1),
    dragmode="pan",
)
st.plotly_chart(fig, use_container_width=True, config={"scrollZoom": True, "displayModeBar": True})

c1, c2, c3, c4 = st.columns(4)
c1.metric("Forecast hour", f"{forecast_hour} h")
c2.metric("Latitude", f"{center_lat:.2f}°")
c3.metric("Longitude", f"{center_lon:.2f}°")
c4.metric("Synthetic wind", f"{current_wind:.0f} km/h")

st.info(
    "**Research and education only.** This local simulator uses synthetic data "
    "and schematic geographic outlines. It is not affiliated with official "
    "meteorological, emergency-management, or rescue services. It is not an "
    "operational forecast and must not be used for evacuation or safety decisions."
)
st.caption("Map geometry is schematic and embedded locally. No OpenStreetMap tiles, external map APIs, geocoding, or network data sources are used.")
