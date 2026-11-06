"""Interface Streamlit : streamlit run streamlit_app.py"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from orbit_tool import (
    MONTREAL,
    Observer,
    Satellite,
    bielliptic,
    fetch_tle_any,
    find_passes,
    hohmann,
    hohmann_with_plane_change,
    sample_tle,
)
from orbit_tool.constants import R_EARTH, R_GEO
from orbit_tool.frames import julian_date
from orbit_tool.tle import SATELLITES

st.set_page_config(page_title="Mécanique orbitale", page_icon="🛰️", layout="wide")
BLUE, ORANGE, GRAY = "#2a6fdb", "#e8833a", "#8a8a8a"
LOCAL_TZ = ZoneInfo("America/Toronto")  # fuseau de Montréal
JOURS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
MOIS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.",
        "nov.", "déc.")


def local(t: datetime, seconds: bool = True) -> str:
    """Date en français, à l'heure de Montréal (indépendant de la locale du serveur)."""
    t = t.astimezone(LOCAL_TZ)
    hour = f"{t:%H:%M:%S}" if seconds else f"{t:%H:%M}"
    return f"{JOURS[t.weekday()]} {t.day} {MOIS[t.month - 1]} {hour}"


@st.cache_data(ttl=1800, show_spinner="Téléchargement du TLE le plus récent…")
def load_tle(catnr: int):
    """(TLE, source, None) ou (None, None, erreur). L'échec est aussi mis en cache, pour ne
    pas refaire attendre chaque interaction pendant que les serveurs ne répondent pas."""
    try:
        tle, source = fetch_tle_any(catnr)
        return tle, source, None
    except Exception as exc:
        return None, None, str(exc)


st.title("Outil de mécanique orbitale")
st.caption("Suivi de satellites à partir des TLE de CelesTrak (SGP4) · passages au-dessus de "
           "Montréal · transferts orbitaux — [code source]"
           "(https://github.com/zito7/orbital-mechanics-tool)")

# --- Satellite ----------------------------------------------------------------

st.sidebar.header("🛰️ Satellite")
choice = st.sidebar.selectbox("Satellite", [*SATELLITES, "Autre (numéro NORAD)"])
catnr = (st.sidebar.number_input("Numéro NORAD", 1, 999_999, 25544) if choice.startswith("Autre")
         else SATELLITES[choice])

now = datetime.now(UTC)
tle, source, error = load_tle(int(catnr))
if tle is not None:
    reference_time, live = now, True
else:  # réseau indisponible, satellite inconnu…
    tle, source = sample_tle(), "TLE embarqué (2018)"
    reference_time, live = tle.epoch, False
    st.warning(f"Impossible de télécharger un TLE récent. Affichage d'un TLE historique de "
               f"l'ISS à sa date d'époque ({tle.epoch:%Y-%m-%d %H:%M} UTC).")
    with st.expander("Détail de l'erreur"):
        st.code(error)

sat = Satellite(tle)
age_days = (reference_time - tle.epoch).total_seconds() / 86_400
st.sidebar.markdown(
    f"**{tle.name}** · NORAD {tle.catalog_number}  \n"
    f"Époque du TLE : {tle.epoch:%Y-%m-%d %H:%M} UTC ({age_days:.1f} j)  \n"
    f"Inclinaison : {tle.inclination_deg:.2f}° · Période : {tle.period_minutes:.1f} min  \n"
    f"Excentricité : {tle.eccentricity:.5f}  \n"
    f"Source : {source}"
)
if live and age_days > 7:
    st.sidebar.warning("TLE de plus de 7 jours : la précision de SGP4 se dégrade.")

track_tab, pass_tab, transfer_tab = st.tabs(
    ["🌍 Suivi en direct", "📍 Passages", "🚀 Transferts orbitaux"])

# --- Suivi --------------------------------------------------------------------

with track_tab:
    period = tle.period_minutes
    jd, lat, lon, alt = sat.ground_track(reference_time - timedelta(minutes=period / 2),
                                         1.5 * period, step_s=20)
    jd_now = julian_date(reference_time)
    lat0, lon0, alt0 = (float(x[0]) for x in sat.subpoint(jd_now))
    speed = float(np.linalg.norm(sat.teme(jd_now)[1]))

    c = st.columns(4)
    c[0].metric("Latitude", f"{lat0:.2f}°")
    c[1].metric("Longitude", f"{lon0:.2f}°")
    c[2].metric("Altitude", f"{alt0:.0f} km")
    c[3].metric("Vitesse (inertielle)", f"{speed:.2f} km/s")

    past = jd <= jd_now
    # coupe la trace au passage de l'antiméridien pour éviter les traits horizontaux
    lon_plot = lon.copy()
    lon_plot[1:][np.abs(np.diff(lon)) > 180] = np.nan
    fig = go.Figure()
    fig.add_trace(go.Scattergeo(lon=np.where(past, lon_plot, np.nan), lat=lat, mode="lines",
                                line=dict(color=GRAY, width=2), name="trace passée"))
    fig.add_trace(go.Scattergeo(lon=np.where(~past, lon_plot, np.nan), lat=lat, mode="lines",
                                line=dict(color=BLUE, width=2.5), name="trace à venir"))
    fig.add_trace(go.Scattergeo(lon=[lon0], lat=[lat0], mode="markers+text", text=[tle.name],
                                textposition="top center", name="position",
                                marker=dict(size=13, color=ORANGE, symbol="circle")))
    fig.add_trace(go.Scattergeo(lon=[MONTREAL.lon_deg], lat=[MONTREAL.lat_deg],
                                mode="markers+text", text=["Montréal"], name="Montréal",
                                textposition="bottom center",
                                marker=dict(size=8, color="black", symbol="diamond")))
    fig.update_geos(projection_type="natural earth", showcountries=True, showland=True,
                    landcolor="#eef1f5", countrycolor="#c4cad3", showocean=True,
                    oceancolor="#dfe9f5")
    fig.update_layout(height=520, margin=dict(l=0, r=0, t=10, b=0),
                      legend=dict(orientation="h", y=-0.05))
    st.plotly_chart(fig, use_container_width=True)
    st.caption(f"Position le {local(reference_time)} (heure de Montréal). "
               "Trace sur 1,5 orbite. Rafraîchir la page pour mettre à jour.")

# --- Passages -----------------------------------------------------------------

with pass_tab:
    c = st.columns(4)
    obs_lat = c[0].number_input("Latitude de l'observateur [°]", -90.0, 90.0, MONTREAL.lat_deg)
    obs_lon = c[1].number_input("Longitude [°]", -180.0, 180.0, MONTREAL.lon_deg)
    hours = c[2].select_slider("Fenêtre [h]", (12, 24, 48, 72), value=48)
    min_el = c[3].slider("Élévation minimale [°]", 0, 45, 10, key="min_el")
    observer = Observer("observateur", obs_lat, obs_lon, MONTREAL.alt_km)

    passes = find_passes(sat, observer, reference_time, hours=hours, min_elevation=min_el)
    if not passes:
        st.info("Aucun passage dans cette fenêtre.")
    else:
        df = pd.DataFrame([{
            "lever (heure de Montréal)": local(p.rise),
            "élévation max [°]": round(p.max_elevation, 1),
            "durée": f"{int(p.duration_s // 60)} min {int(p.duration_s % 60):02d} s",
            "azimut lever → coucher [°]": f"{p.rise_azimuth:.0f} → {p.set_azimuth:.0f}",
        } for p in passes])
        left, right = st.columns([3, 2])
        left.dataframe(df, hide_index=True, use_container_width=True)

        best = max(passes, key=lambda p: p.max_elevation)
        jd_p = np.linspace(julian_date(best.rise), julian_date(best.set), 120)
        az, el, _ = observer.look_angles(sat.ecef(jd_p))
        sky = go.Figure(go.Scatterpolar(r=90 - el, theta=az, mode="lines",
                                        line=dict(color=BLUE, width=3), name="trajectoire"))
        sky.add_trace(go.Scatterpolar(r=[90 - el[0]], theta=[az[0]], mode="markers+text",
                                      text=["lever"], marker=dict(color=ORANGE, size=10),
                                      textposition="top center", showlegend=False))
        sky.update_layout(
            title=f"Meilleur passage : {best.max_elevation:.0f}° d'élévation, "
                  f"{local(best.rise, seconds=False)}",
            polar=dict(radialaxis=dict(range=[0, 90], tickvals=[0, 30, 60, 90],
                                       ticktext=["90°", "60°", "30°", "0°"]),
                       angularaxis=dict(rotation=90, direction="clockwise",
                                        tickvals=[0, 90, 180, 270],
                                        ticktext=["N", "E", "S", "O"])),
            height=420, margin=dict(t=60, b=30, l=40, r=40), showlegend=False)
        right.plotly_chart(sky, use_container_width=True)
        st.caption("Ciel vu par l'observateur : centre = zénith, bord = horizon. Un passage "
                   "n'est visible à l'œil nu que si le satellite est éclairé par le Soleil "
                   "pendant que l'observateur est dans l'obscurité (non calculé ici).")

# --- Transferts ---------------------------------------------------------------

SITES = {"Équateur": 0.0, "Kourou": 5.2, "Cap Canaveral": 28.5, "Montréal": 45.5,
         "Baïkonour": 45.9}

with transfer_tab:
    c = st.columns(3)
    h1 = c[0].number_input("Altitude de départ [km]", 150.0, 100_000.0, 300.0, step=50.0)
    h2 = c[1].number_input("Altitude d'arrivée [km]", 150.0, 500_000.0, R_GEO - R_EARTH,
                           step=100.0, help="35 786 km = orbite géostationnaire")
    site = c[2].selectbox("Inclinaison de départ (latitude du pas de tir)", list(SITES),
                          index=3, key="site",
                          help="Un tir plein est donne une inclinaison égale à la latitude ; "
                               "l'orbite d'arrivée est équatoriale.")
    r1, r2 = R_EARTH + h1, R_EARTH + h2
    di = math.radians(SITES[site])
    ho = hohmann(r1, r2)
    hp = hohmann_with_plane_change(r1, r2, di)
    rb = 2 * max(r1, r2)
    be = bielliptic(r1, r2, rb)

    rows = [(ho, "coplanaire"), (be, f"coplanaire, r_b = {rb:,.0f} km"),
            (hp, f"Δi = {SITES[site]}° fait à l'apogée")]
    st.dataframe(pd.DataFrame([{
        "transfert": t.name, "hypothèse": note, "Δv total [km/s]": round(t.total_dv, 3),
        "impulsions [km/s]": " + ".join(f"{b:.3f}" for b in t.burns),
        "durée [h]": round(t.time_of_flight / 3600, 2),
    } for t, note in rows]), hide_index=True, use_container_width=True)

    left, right = st.columns(2)
    th = np.linspace(0, 2 * math.pi, 361)
    orb = go.Figure()
    orb.add_trace(go.Scatter(x=R_EARTH * np.cos(th), y=R_EARTH * np.sin(th), fill="toself",
                             fillcolor="#dfe9f5", line=dict(color="#9db4d3"), name="Terre"))
    for r, name in ((r1, "orbite de départ"), (r2, "orbite d'arrivée")):
        orb.add_trace(go.Scatter(x=r * np.cos(th), y=r * np.sin(th), name=name,
                                 line=dict(color=GRAY, dash="dot")))
    a_t, e_t = ho.semi_major_axes[0], abs(r2 - r1) / (r1 + r2)
    half = np.linspace(0, math.pi, 181)
    r_t = a_t * (1 - e_t**2) / (1 + e_t * np.cos(half))
    sign = 1 if r2 >= r1 else -1
    orb.add_trace(go.Scatter(x=sign * r_t * np.cos(half), y=sign * r_t * np.sin(half),
                             name="ellipse de Hohmann", line=dict(color=BLUE, width=3)))
    orb.update_layout(title="Transfert de Hohmann (vue du pôle)", height=460,
                      xaxis=dict(scaleanchor="y", title="km"), yaxis=dict(title="km"),
                      margin=dict(t=50, b=30), legend=dict(orientation="h", y=-0.15))
    left.plotly_chart(orb, use_container_width=True)

    costs = {s: hohmann_with_plane_change(r1, r2, math.radians(lat)).total_dv
             for s, lat in SITES.items()}
    bar = go.Figure(go.Bar(x=list(costs), y=list(costs.values()),
                           marker_color=[ORANGE if s == site else BLUE for s in costs],
                           text=[f"{v:.2f}" for v in costs.values()], textposition="outside"))
    bar.update_layout(title="Δv selon le pas de tir (orbite d'arrivée équatoriale)",
                      yaxis_title="Δv total [km/s]", height=460, margin=dict(t=50, b=30))
    right.plotly_chart(bar, use_container_width=True)
    extra = costs[site] - costs["Équateur"]
    st.caption(f"Depuis {site}, rejoindre une orbite équatoriale coûte {extra:.2f} km/s de plus "
               "qu'un tir depuis l'équateur. C'est pourquoi les lancements vers l'orbite "
               "géostationnaire partent de bases proches de l'équateur comme Kourou.")
