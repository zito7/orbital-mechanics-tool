"""Interface Streamlit : streamlit run streamlit_app.py"""

from __future__ import annotations

# Charge le code du dépôt (src/) plutôt qu'une copie installée : sur Streamlit Cloud,
# le paquet n'est réinstallé que si requirements.txt change, et une copie périmée
# provoquerait une ImportError après chaque ajout de fonction.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import math
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from orbit_tool import (
    Observer,
    Satellite,
    bielliptic,
    fetch_tle_any,
    find_passes,
    hohmann,
    hohmann_with_plane_change,
    sample_tle,
)
from orbit_tool.conjunction import closest_approaches, separation
from orbit_tool.constants import R_EARTH, R_GEO
from orbit_tool.decay import (
    REENTRY_ALTITUDE_KM,
    measured_decay_km_per_day,
    project_altitude,
)
from orbit_tool.describe import compass_short, plain_language
from orbit_tool.frames import julian_date, to_datetime
from orbit_tool.ics import passes_to_ics
from orbit_tool.lambert import porkchop
from orbit_tool.perturbations import (
    CRITICAL_INCLINATION_DEG,
    argp_rate,
    per_day_deg,
    raan_rate,
    sun_synchronous_inclination,
)
from orbit_tool.tle import SATELLITES

try:  # position du navigateur ; l'application fonctionne sans
    from streamlit_js_eval import get_geolocation, streamlit_js_eval
except ImportError:  # pragma: no cover
    get_geolocation = streamlit_js_eval = None

st.set_page_config(page_title="Mécanique orbitale", layout="wide")

BLUE, ORANGE, GREEN, GRAY = "#2a6fdb", "#e8833a", "#2a9d8f", "#8a8a8a"
EMAIL = "lenz-myshael-kenley.joseph@etud.polymtl.ca"

# --- Apparence ------------------------------------------------------------------
# Quelques retouches : cartes pour les chiffres clés, encadré d'accueil, onglets plus
# lisibles. Les couleurs passent par la transparence pour rester correctes en mode sombre.
st.markdown("""
<style>
.block-container { padding-top: 2.2rem; max-width: 1200px; }
h1 { letter-spacing: -0.02em; }
div[data-testid="stMetric"] {
  border: 1px solid rgba(128,128,128,0.25); border-radius: 12px; padding: 12px 16px;
  background: rgba(42,111,219,0.04);
}
.hero {
  border-left: 4px solid #2a6fdb; padding: 14px 18px; border-radius: 10px;
  background: rgba(42,111,219,0.07); margin: 6px 0 18px; font-size: 1.05rem; line-height: 1.6;
}
.callout {
  border: 1px solid rgba(42,157,143,0.45); background: rgba(42,157,143,0.08);
  border-radius: 12px; padding: 16px 18px; margin: 8px 0 14px; line-height: 1.6;
}
.callout b.big { font-size: 1.15rem; }
button[data-baseweb="tab"] p { font-size: 1rem; font-weight: 600; }
</style>
""", unsafe_allow_html=True)

# --- Langue -----------------------------------------------------------------------

top_left, top_right = st.columns([5, 1])
LANG = "en" if top_right.segmented_control(
    "Langue", ["FR", "EN"], default="FR", key="lang", label_visibility="collapsed") == "EN" \
    else "fr"


def tr(fr: str, en: str) -> str:
    return fr if LANG == "fr" else en


DAYS = {"fr": ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."),
        "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")}
MONTHS = {"fr": ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.",
                 "oct.", "nov.", "déc."),
          "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                 "Dec")}


def num(x: float, fmt: str = ".1f") -> str:
    """Nombre avec la virgule décimale et l'espace des milliers en français."""
    s = format(x, fmt)
    if LANG == "fr":
        s = s.replace(",", " ").replace(".", ",")
    return s


def when(t: datetime, tz: ZoneInfo, seconds: bool = False) -> str:
    """Date lisible dans le fuseau de l'observateur (indépendant de la locale du serveur)."""
    t = t.astimezone(tz)
    hour = f"{t:%H:%M:%S}" if seconds else f"{t:%H:%M}"
    if LANG == "fr":
        return f"{DAYS['fr'][t.weekday()]} {t.day} {MONTHS['fr'][t.month - 1]} à {hour}"
    return f"{DAYS['en'][t.weekday()]} {MONTHS['en'][t.month - 1]} {t.day}, {hour}"


# --- Graphiques ---------------------------------------------------------------
# Retour d'une utilisatrice : le zoom de Plotly surprend, surtout sur téléphone où toucher
# un graphique le déplace au lieu de faire défiler la page. Les graphiques où le zoom
# n'apporte rien sont donc figés ; la carte et la vue 3D restent interactives, avec
# une phrase qui explique comment s'en servir.
STATIC = {"displayModeBar": False, "scrollZoom": False}
INTERACTIVE = {"displaylogo": False, "scrollZoom": True,
               "modeBarButtonsToRemove": ["select2d", "lasso2d", "toImage"]}


def frozen(fig: go.Figure) -> go.Figure:
    """Graphique non déplaçable : seul le survol (ou le toucher) affiche les valeurs."""
    fig.update_layout(dragmode=False)
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    return fig


# --- En-tête ----------------------------------------------------------------------

top_left.title(tr("Outil de mécanique orbitale", "Orbital mechanics toolkit"))
st.markdown('<div class="hero">' + tr(
    "Salut toi! Un petit sourire, peut-être? Merci d'avoir cliqué. Moi, c'est Lenz. "
    "J'apprends le métier d'ingénieur à Polytechnique Montréal, et j'ai bricolé ce simulateur "
    "juste pour le plaisir "
    "de voir tourner des satellites. Choisis-en un juste en dessous, dis-moi où tu es, et "
    "découvre quand tu pourras le voir filer au-dessus de ta tête. Si tu veux voir d'autres "
    f'trucs cool, n\'hésite pas à <a href="mailto:{EMAIL}">m\'écrire</a>. À la prochaine!',
    "Hey there! Maybe a little smile? Thanks for stopping by. I'm Lenz, an engineering "
    "student at Polytechnique Montréal, and I built this simulator just for the fun of "
    "watching satellites go round. "
    "Pick one below, tell me where you are, and find out when you can watch it fly over "
    f'your head. Want to see more cool stuff? Feel free to <a href="mailto:{EMAIL}">drop me '
    "a line</a>. See you!") + "</div>", unsafe_allow_html=True)

# Villes : coordonnées et fuseau, pour afficher les heures locales
CITIES = {
    "Montréal": (45.5017, -73.5673, "America/Toronto"),
    "Québec": (46.8139, -71.2080, "America/Toronto"),
    "Sherbrooke": (45.4042, -71.8929, "America/Toronto"),
    "Ottawa": (45.4215, -75.6972, "America/Toronto"),
    "Toronto": (43.6532, -79.3832, "America/Toronto"),
    "Vancouver": (49.2827, -123.1207, "America/Vancouver"),
    "New York": (40.7128, -74.0060, "America/New_York"),
    "Port-au-Prince": (18.5944, -72.3074, "America/Port-au-Prince"),
    "Paris": (48.8566, 2.3522, "Europe/Paris"),
    "Bruxelles": (50.8503, 4.3517, "Europe/Brussels"),
    "Dakar": (14.7167, -17.4677, "Africa/Dakar"),
    "Tokyo": (35.6762, 139.6503, "Asia/Tokyo"),
}
# Identifiants fixes pour les options, traduits seulement à l'affichage : sinon, changer de
# langue changerait les valeurs et Streamlit perdrait la sélection en cours.
MY_POSITION, CUSTOM, OTHER_SAT = "__me__", "__custom__", "__other__"
LABELS = {MY_POSITION: ("Ma position", "My location"),
          CUSTOM: ("Autres coordonnées", "Other coordinates"),
          OTHER_SAT: ("Autre (numéro NORAD)", "Other (NORAD number)"),
          "equator": ("Équateur", "Equator")}


def keyed(base: str) -> str:
    """Identifiant de widget propre à chaque langue, avec la sélection reprise de l'autre.

    Streamlit garde l'affichage des options d'une liste tant que son identifiant ne change
    pas : sans ça, « Autres coordonnées » restait en français après le passage à l'anglais.
    """
    key = base if LANG == "fr" else f"{base}_en"
    other = f"{base}_en" if LANG == "fr" else base
    switched = st.session_state.get("_last_lang", LANG) != LANG
    if other in st.session_state and (switched or key not in st.session_state):
        st.session_state[key] = st.session_state[other]
    return key


def label(option: str) -> str:
    return tr(*LABELS[option]) if option in LABELS else option

c_sat, c_city = st.columns(2)
# Le choix du satellite est dans la page et non dans la barre latérale : sur téléphone,
# la barre latérale est repliée et personne ne trouvait l'option.
choice = c_sat.selectbox(tr("Quel satellite veux-tu suivre?", "Which satellite?"),
                         [*SATELLITES, OTHER_SAT], key=keyed("satellite"), format_func=label,
                         help=tr("Le numéro NORAD identifie chaque objet en orbite. On le "
                                 "trouve sur celestrak.org ou n2yo.com.",
                                 "The NORAD number identifies every object in orbit. Look it "
                                 "up on celestrak.org or n2yo.com."))
city = c_city.selectbox(tr("Où es-tu?", "Where are you?"),
                        [*CITIES, MY_POSITION, CUSTOM], key=keyed("city"), format_func=label)

catnr = (c_sat.number_input("NORAD", 1, 999_999, 25544) if choice == OTHER_SAT
         else SATELLITES[choice])


def browser_timezone() -> ZoneInfo:
    if streamlit_js_eval is not None:
        name = streamlit_js_eval(js_expressions="Intl.DateTimeFormat().resolvedOptions()"
                                                ".timeZone", key="tz")
        try:
            return ZoneInfo(name) if name else ZoneInfo("America/Toronto")
        except (KeyError, ValueError):
            pass
    return ZoneInfo("America/Toronto")


if city in CITIES:
    lat0, lon0, tzname = CITIES[city]
    place, tz = city, ZoneInfo(tzname)
elif city == MY_POSITION:
    pos = get_geolocation() if get_geolocation is not None else None
    if pos and "coords" in pos:
        lat0, lon0 = pos["coords"]["latitude"], pos["coords"]["longitude"]
        c_city.caption(tr(f"Position trouvée : {lat0:.2f}°, {lon0:.2f}°",
                          f"Location found: {lat0:.2f}°, {lon0:.2f}°"))
    else:
        lat0, lon0 = CITIES["Montréal"][:2]
        c_city.caption(tr("Autorise la localisation dans ton navigateur. En attendant, "
                          "j'utilise Montréal.",
                          "Allow location access in your browser. Meanwhile, I'm using "
                          "Montréal."))
    place, tz = label(MY_POSITION), browser_timezone()
else:
    cc = c_city.columns(2)
    lat0 = cc[0].number_input("Latitude [°]", -90.0, 90.0, 45.5017, key="lat")
    lon0 = cc[1].number_input("Longitude [°]", -180.0, 180.0, -73.5673, key="lon")
    place, tz = f"{lat0:.2f}°, {lon0:.2f}°", browser_timezone()
observer = Observer(place, lat0, lon0, 0.05)


@st.cache_data(ttl=1800, show_spinner=False)
def load_tle(catnr: int):
    """(TLE, source, None) ou (None, None, erreur). L'échec est aussi mis en cache, pour ne
    pas refaire attendre chaque interaction pendant que les serveurs ne répondent pas."""
    try:
        tle, source = fetch_tle_any(catnr)
        return tle, source, None
    except Exception as exc:
        return None, None, str(exc)


now = datetime.now(UTC)
tle, source, error = load_tle(int(catnr))
if tle is not None:
    reference_time, live = now, True
else:  # réseau indisponible, satellite inconnu...
    tle, source = sample_tle(), "TLE embarqué (2018)"
    reference_time, live = tle.epoch, False
    st.warning(tr("Impossible de télécharger un TLE récent. Affichage d'un TLE historique de "
                  f"l'ISS à sa date d'époque ({tle.epoch:%Y-%m-%d %H:%M} UTC).",
                  "Couldn't download a recent TLE. Showing a historical ISS TLE at its epoch "
                  f"({tle.epoch:%Y-%m-%d %H:%M} UTC)."))
    with st.expander(tr("Détail de l'erreur", "Error details")):
        st.code(error)

sat = Satellite(tle)
age_days = (reference_time - tle.epoch).total_seconds() / 86_400
with st.expander(tr(f"Fiche de {tle.name}", f"About {tle.name}")):
    st.markdown(tr(
        f"Numéro NORAD : {tle.catalog_number}  \nInclinaison : {tle.inclination_deg:.2f}°, un "
        f"tour de la Terre en {tle.period_minutes:.1f} min  \nExcentricité : "
        f"{tle.eccentricity:.5f}  \nOrbite mesurée le {tle.epoch:%Y-%m-%d à %H:%M} UTC "
        f"({age_days:.1f} j), source : {source}",
        f"NORAD number: {tle.catalog_number}  \nInclination: {tle.inclination_deg:.2f}°, one "
        f"lap around Earth every {tle.period_minutes:.1f} min  \nEccentricity: "
        f"{tle.eccentricity:.5f}  \nOrbit measured on {tle.epoch:%Y-%m-%d at %H:%M} UTC "
        f"({age_days:.1f} d), source: {source}"))
if live and age_days > 7:
    st.warning(tr("L'orbite de ce satellite date de plus d'une semaine : sa position peut être "
                  "décalée de quelques dizaines de kilomètres.",
                  "This satellite's orbit is more than a week old: its position may be off "
                  "by a few tens of kilometres."))

st.session_state["_last_lang"] = LANG
tabs = st.tabs([tr("En direct", "Live"), tr("Passages", "Passes"),
                tr("Rapprochements", "Close approaches"), tr("Vers Mars", "To Mars"),
                tr("Orbite qui baisse", "Orbital decay"), tr("Manœuvres et J2", "Maneuvers & J2")])

# --- En direct ----------------------------------------------------------------------


def live_view() -> None:
    t_now = datetime.now(UTC) if live else reference_time
    period = tle.period_minutes
    jd, lat, lon, _ = sat.ground_track(t_now - timedelta(minutes=period / 2), 1.5 * period,
                                       step_s=20)
    jd_now = julian_date(t_now)
    la, lo, al = (float(x[0]) for x in sat.subpoint(jd_now))
    speed = float(np.linalg.norm(sat.teme(jd_now)[1]))
    c = st.columns(4)
    c[0].metric("Latitude", num(la, ".2f") + "°")
    c[1].metric("Longitude", num(lo, ".2f") + "°")
    c[2].metric("Altitude", num(al, ",.0f") + " km")
    c[3].metric(tr("Vitesse", "Speed"), num(speed, ".2f") + " km/s",
                help=tr(f"Soit {num(speed * 3600, ',.0f')} km/h : Montréal-Paris en "
                        "12 minutes.",
                        f"That's {num(speed * 3600, ',.0f')} km/h: Montréal to Paris in 12 "
                        "minutes."))

    past = jd <= jd_now
    lon_plot = lon.copy()
    lon_plot[1:][np.abs(np.diff(lon)) > 180] = np.nan  # coupe la trace à l'antiméridien
    fig = go.Figure()
    fig.add_trace(go.Scattergeo(lon=np.where(past, lon_plot, np.nan), lat=lat, mode="lines",
                                line=dict(color=GRAY, width=2), name=tr("déjà passé", "past")))
    fig.add_trace(go.Scattergeo(lon=np.where(~past, lon_plot, np.nan), lat=lat, mode="lines",
                                line=dict(color=BLUE, width=2.5),
                                name=tr("à venir", "coming up")))
    fig.add_trace(go.Scattergeo(lon=[lo], lat=[la], mode="markers+text", text=[tle.name],
                                textposition="top center", name=tle.name,
                                marker=dict(size=14, color=ORANGE)))
    fig.add_trace(go.Scattergeo(lon=[observer.lon_deg], lat=[observer.lat_deg],
                                mode="markers", name=tr("toi", "you"),
                                marker=dict(size=9, color="black", symbol="diamond")))
    fig.update_geos(projection_type="natural earth", showcountries=True, showland=True,
                    landcolor="#eef1f5", countrycolor="#c4cad3", showocean=True,
                    oceancolor="#dfe9f5")
    fig.update_layout(height=500, margin=dict(l=0, r=0, t=10, b=0), dragmode="pan",
                      legend=dict(orientation="h", y=-0.05))
    st.plotly_chart(fig, width="stretch", config=INTERACTIVE)
    st.caption(tr(f"Position calculée pour le {when(t_now, tz, seconds=True)}. "
                  + ("Elle se met à jour toute seule toutes les 10 secondes. " if live else "")
                  + "Pour zoomer, pince avec deux doigts (ou la molette), glisse pour te "
                  "déplacer, touche deux fois pour revenir.",
                  f"Position as of {when(t_now, tz, seconds=True)}. "
                  + ("It refreshes by itself every 10 seconds. " if live else "")
                  + "Pinch (or scroll) to zoom, drag to move, double-tap to reset."))


with tabs[0]:
    st.fragment(live_view, run_every=10 if live else None)()

    st.subheader(tr("Son orbite en 3D", "Its orbit in 3D"))
    jd_now = julian_date(reference_time)
    r_orbit = sat.teme(jd_now + np.linspace(0, tle.period_minutes, 241) / 1440.0)[0]
    u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 60), np.linspace(0, np.pi, 30))
    view = go.Figure([
        go.Surface(x=R_EARTH * np.cos(u) * np.sin(v), y=R_EARTH * np.sin(u) * np.sin(v),
                   z=R_EARTH * np.cos(v), colorscale=[[0, "#9db4d3"], [1, "#dfe9f5"]],
                   showscale=False, opacity=0.9, hoverinfo="skip", name="Terre"),
        go.Scatter3d(x=r_orbit[:, 0], y=r_orbit[:, 1], z=r_orbit[:, 2], mode="lines",
                     line=dict(color=BLUE, width=5), name=tr("orbite", "orbit")),
        go.Scatter3d(x=[r_orbit[0, 0]], y=[r_orbit[0, 1]], z=[r_orbit[0, 2]], mode="markers",
                     marker=dict(size=6, color=ORANGE), name=tle.name),
        go.Scatter3d(x=[0, 0], y=[0, 0], z=[-1.3 * R_EARTH, 1.3 * R_EARTH], mode="lines",
                     line=dict(color=GRAY, width=3, dash="dash"),
                     name=tr("axe des pôles", "polar axis")),
    ])
    span = 1.15 * float(np.abs(r_orbit).max())
    axis = dict(range=[-span, span], title="km", showbackground=False)
    view.update_layout(height=480, margin=dict(l=0, r=0, t=10, b=0),
                       scene=dict(xaxis=axis, yaxis=axis, zaxis=axis, aspectmode="cube"),
                       legend=dict(orientation="h", y=0))
    st.plotly_chart(view, width="stretch", config=INTERACTIVE)
    st.caption(tr("Fais glisser pour tourner autour de la Terre, pince ou utilise la molette "
                  "pour zoomer.", "Drag to spin around Earth, pinch or scroll to zoom."))

# --- Passages -----------------------------------------------------------------------

with tabs[1]:
    with st.expander(tr("Réglages", "Settings")):
        c = st.columns(3)
        hours = c[0].select_slider(tr("Sur combien d'heures?", "Over how many hours?"),
                                   (24, 48, 72, 120), value=72)
        min_el = c[1].slider(tr("Hauteur minimale dans le ciel [°]", "Minimum height [°]"),
                             0, 45, 10, key="min_el",
                             help=tr("10° : environ un poing au-dessus de l'horizon.",
                                     "10°: about one fist above the horizon."))
        only_visible = c[2].toggle(tr("Seulement ceux visibles à l'œil nu",
                                      "Only naked-eye passes"), key="only_visible")

    all_passes = find_passes(sat, observer, reference_time, hours=hours, min_elevation=min_el)
    passes = [p for p in all_passes if p.visible] if only_visible else all_passes

    def look_azimuth(p) -> float:
        az, _, _ = observer.look_angles(sat.ecef(julian_date(p.culmination)))
        return float(az[0])

    if not passes:
        st.info(tr("Aucun passage dans cette fenêtre. Essaie plus d'heures ou une hauteur "
                   "minimale plus basse.", "No pass in this window. Try more hours or a lower "
                   "minimum height."))
    else:
        nxt = next((p for p in passes if p.visible), None)
        if nxt is not None:
            st.markdown('<div class="callout"><b class="big">' + tr(
                "Ta prochaine chance de le voir", "Your next chance to see it") + "</b><br>"
                + plain_language(nxt, look_azimuth(nxt), when(nxt.rise, tz), LANG)
                + "</div>", unsafe_allow_html=True)
        else:
            st.info(tr("Aucun passage visible à l'œil nu dans cette fenêtre : il fait jour, ou "
                       "le satellite est dans l'ombre de la Terre. Les passages ci-dessous "
                       "restent utiles pour les radioamateurs et les antennes.",
                       "No naked-eye pass in this window: it's daytime or the satellite is "
                       "in Earth's shadow. The passes below still matter for radio and "
                       "antennas."))

        descriptions = [plain_language(p, look_azimuth(p), when(p.rise, tz), LANG)
                        for p in passes]
        left, right = st.columns([3, 2])
        df = pd.DataFrame([{
            tr("quand", "when"): when(p.rise, tz),
            tr("hauteur max", "max height"): f"{p.max_elevation:.0f}°",
            tr("durée", "duration"): f"{int(p.duration_s // 60)} min {int(p.duration_s % 60):02d}",
            tr("de -> vers", "from -> to"): f"{compass_short(p.rise_azimuth, LANG)} -> "
                                            f"{compass_short(p.set_azimuth, LANG)}",
            tr("à l'œil nu", "naked eye"): tr("oui", "yes") if p.visible else "-",
        } for p in passes])
        left.dataframe(df, hide_index=True, width="stretch")
        ics = passes_to_ics(passes, tle.name, descriptions, place)
        left.download_button(tr("Ajouter ces passages à mon calendrier",
                                "Add these passes to my calendar"), ics,
                             file_name=f"passages-{tle.name.split()[0].lower()}.ics",
                             mime="text/calendar", type="primary",
                             help=tr("Fichier .ics avec un rappel 5 minutes avant chaque "
                                     "passage. Il s'ouvre dans Google Agenda, Outlook ou le "
                                     "calendrier de ton téléphone.",
                                     ".ics file with a reminder 5 minutes before each pass. "
                                     "Opens in Google Calendar, Outlook or your phone."))

        best = nxt or max(passes, key=lambda p: p.max_elevation)
        jd_p = np.linspace(julian_date(best.rise), julian_date(best.set), 120)
        az, el, _ = observer.look_angles(sat.ecef(jd_p))
        sky = go.Figure(go.Scatterpolar(r=90 - el, theta=az, mode="lines",
                                        line=dict(color=BLUE, width=4)))
        sky.add_trace(go.Scatterpolar(r=[90 - el[0]], theta=[az[0]], mode="markers+text",
                                      text=[tr("apparaît ici", "appears here")],
                                      marker=dict(color=ORANGE, size=11),
                                      textposition="top right"))
        sky.update_layout(
            title=tr("Où regarder", "Where to look") + f" ({when(best.rise, tz)})",
            polar=dict(radialaxis=dict(range=[0, 90], tickvals=[0, 30, 60, 90],
                                       ticktext=["90°", "60°", "30°", "0°"]),
                       angularaxis=dict(rotation=90, direction="clockwise",
                                        tickvals=[0, 90, 180, 270],
                                        ticktext=["N", "E", "S", tr("O", "W")])),
            height=420, margin=dict(t=60, b=30, l=40, r=40), showlegend=False)
        right.plotly_chart(frozen(sky), width="stretch", config=STATIC)
        right.caption(tr("Imagine que tu es couché sur le dos, la tête vers le nord : le centre "
                         "est juste au-dessus de toi, le bord est l'horizon.",
                         "Picture yourself lying on your back, head to the north: the centre "
                         "is straight above you, the edge is the horizon."))

# --- Rapprochements ----------------------------------------------------------------

with tabs[2]:
    st.markdown(tr(
        "Il y a plus de 10 000 satellites actifs et des dizaines de milliers de débris. Les "
        "opérateurs surveillent en permanence les rapprochements dangereux. Choisis un "
        "deuxième objet, et je cherche les moments où il passera le plus près de "
        f"{tle.name}.",
        "There are over 10,000 active satellites and tens of thousands of debris pieces. "
        "Operators watch for dangerous close approaches all the time. Pick a second object: "
        f"I'll find when it comes closest to {tle.name}."))
    c = st.columns([2, 1, 1])
    others = [s for s in SATELLITES if SATELLITES[s] != tle.catalog_number] + [OTHER_SAT]
    other = c[0].selectbox(tr("Deuxième objet", "Second object"), others, key=keyed("other_sat"),
                           format_func=label)
    other_nr = (c[1].number_input("NORAD", 1, 999_999, 20580, key="other_nr")
                if other == OTHER_SAT else SATELLITES[other])
    days = c[2].select_slider(tr("Sur combien de jours?", "Over how many days?"),
                              (1, 3, 7), value=3)
    tle_b, _, err_b = load_tle(int(other_nr))
    if tle_b is None:
        st.warning(tr("Je n'arrive pas à télécharger l'orbite du deuxième objet.",
                      "I can't download the second object's orbit.") + f" ({err_b})")
    else:
        sat_b = Satellite(tle_b)
        approaches = closest_approaches(sat, sat_b, reference_time, days=days)
        if approaches:
            a0 = approaches[0]
            m = st.columns(3)
            m[0].metric(tr("Distance minimale", "Closest distance"),
                        num(a0.distance_km, ",.0f") + " km")
            m[1].metric(tr("Quand", "When"), when(a0.time, tz))
            m[2].metric(tr("Vitesse relative", "Relative speed"),
                        num(a0.relative_speed_km_s) + " km/s")
            jd = julian_date(reference_time) + np.arange(0, days * 86_400, 60) / 86_400
            d = separation(sat, sat_b, jd)
            fig = go.Figure(go.Scatter(x=[to_datetime(x).astimezone(tz) for x in jd], y=d,
                                       line=dict(color=BLUE, width=1.5)))
            fig.add_trace(go.Scatter(x=[a.time.astimezone(tz) for a in approaches],
                                     y=[a.distance_km for a in approaches], mode="markers",
                                     marker=dict(color=ORANGE, size=9)))
            fig.update_layout(title=tr(f"Distance entre {tle.name} et {tle_b.name}",
                                       f"Distance between {tle.name} and {tle_b.name}"),
                              yaxis_title="km", height=380, showlegend=False,
                              margin=dict(t=50, b=30))
            st.plotly_chart(frozen(fig), width="stretch", config=STATIC)
            st.caption(tr(
                "Sous quelques kilomètres, un opérateur calculerait la probabilité de "
                "collision, puis déciderait s'il faut déplacer son satellite. L'ISS le fait "
                "quelques fois par année. Les orbites des TLE ont environ 1 km d'erreur : "
                "ce calcul sert à repérer les rapprochements, pas à les trancher.",
                "Under a few kilometres, an operator would compute the collision probability "
                "and decide whether to move the satellite. The ISS does this a few times a "
                "year. TLE orbits are off by about 1 km: this flags approaches, it doesn't "
                "settle them."))

# --- Vers Mars ----------------------------------------------------------------------

WINDOWS = {"2026": datetime(2026, 9, 1, tzinfo=UTC), "2028-2029": datetime(2028, 10, 1, tzinfo=UTC),
           "2031": datetime(2030, 12, 15, tzinfo=UTC),
           "2020 (Perseverance)": datetime(2020, 5, 1, tzinfo=UTC)}


@st.cache_data(show_spinner=False)
def mars_grid(start: datetime):
    dep = julian_date(start) + np.arange(0, 180, 3.0)
    tof = np.arange(110, 450, 8.0)
    c3, vinf = porkchop(dep, tof)
    return dep, tof, c3, vinf


with tabs[3]:
    st.markdown(tr(
        "On ne part pas pour Mars quand on veut : la Terre et Mars ne sont bien placées "
        "qu'une fois tous les 26 mois environ. Chaque point du graphique est un voyage "
        "possible, avec la date de départ en bas et la durée du trajet à gauche. Pour chacun, "
        "je calcule la trajectoire qui relie la Terre au départ et Mars à l'arrivée (c'est le "
        "problème de Lambert). Plus la couleur est foncée, moins le voyage demande d'énergie, "
        "et le X orange marque le meilleur choix.",
        "You can't leave for Mars whenever you like: Earth and Mars only line up well about "
        "once every 26 months. Each point on the chart is a possible trip, with the launch "
        "date along the bottom and the trip length on the side. For each one, I work out the "
        "path linking Earth at launch to Mars at arrival (that's Lambert's problem). The "
        "darker the colour, the less energy the trip takes, and the orange X marks the best "
        "pick."))
    win = st.segmented_control(tr("Fenêtre", "Window"), list(WINDOWS), default="2026",
                               key="mars_window") or "2026"
    with st.spinner(tr("Calcul de quelques milliers de trajectoires...",
                       "Computing a few thousand trajectories...")):
        dep, tof, c3, vinf = mars_grid(WINDOWS[win])
    i, j = np.unravel_index(np.nanargmin(c3), c3.shape)
    best_dep = to_datetime(dep[j])
    m = st.columns(4)
    m[0].metric(tr("Meilleur départ", "Best departure"),
                f"{best_dep.day} {MONTHS[LANG][best_dep.month - 1]} {best_dep.year}")
    m[1].metric(tr("Durée du voyage", "Trip duration"),
                f"{tof[i]:.0f} " + tr("jours", "days"))
    m[2].metric(tr("Énergie de départ (C3)", "Launch energy (C3)"), num(c3[i, j]) + " km²/s²",
                help=tr("L'énergie que la fusée doit donner à la sonde, en plus de ce qu'il "
                        "faut pour échapper à la Terre. Plus c'est bas, plus la fusée peut être "
                        "petite.",
                        "The energy the rocket must give the probe on top of escaping Earth. "
                        "The lower it is, the smaller the rocket can be."))
    m[3].metric(tr("Vitesse en arrivant à Mars", "Arrival speed at Mars"),
                num(vinf[i, j]) + " km/s")
    dates = [to_datetime(x).date() for x in dep]
    fig = go.Figure(go.Contour(
        x=dates, y=tof, z=np.clip(c3, 0, 60), colorscale="Blues_r",
        contours=dict(start=8, end=60, size=4, showlabels=True),
        colorbar=dict(title="C3")))
    fig.add_trace(go.Scatter(x=[best_dep.date()], y=[tof[i]], mode="markers",
                             marker=dict(color=ORANGE, size=13, symbol="x")))
    fig.update_layout(title=tr("Diagramme « porkchop » Terre -> Mars",
                               "Earth -> Mars porkchop plot"),
                      xaxis_title=tr("Date de départ", "Launch date"),
                      yaxis_title=tr("Durée du voyage [jours]", "Trip duration [days]"),
                      height=520, showlegend=False, margin=dict(t=50, b=40))
    st.plotly_chart(frozen(fig), width="stretch", config=STATIC)
    st.caption(tr(
        "Comment savoir si ce calcul tient la route? Choisis 2020. Le graphique indique que le "
        "meilleur moment pour partir était à la mi-juillet. C'est justement ce qu'ont fait les "
        "trois missions lancées vers Mars cette année-là : Hope, des Émirats arabes unis, le "
        "19 juillet 2020, Tianwen-1, de la Chine, le 23 juillet, et Perseverance, de la NASA, "
        "le 30 juillet.",
        "How do you know these numbers hold up? Pick 2020. The chart says the best time to "
        "leave was mid-July. That's exactly when the three missions to Mars launched that "
        "year: the UAE's Hope on July 19, 2020, China's Tianwen-1 on July 23, and NASA's "
        "Perseverance on July 30."))

# --- Orbite qui baisse -------------------------------------------------------------

with tabs[4]:
    rate = measured_decay_km_per_day(tle) * 1000  # m/jour
    st.markdown(tr(
        f"Même à {tle.semi_major_axis_km - R_EARTH:.0f} km d'altitude, il reste un soupçon "
        "d'air. À plus de 7 km/s, ce frottement suffit à faire descendre un satellite, jour "
        "après jour. La mesure vient du TLE lui-même : il contient la vitesse à laquelle "
        "l'orbite raccourcit.",
        f"Even at {tle.semi_major_axis_km - R_EARTH:.0f} km up, there's a whiff of air left. "
        "At over 7 km/s, that drag is enough to pull a satellite down, day after day. The "
        "measurement comes from the TLE itself: it records how fast the orbit shrinks."))
    m = st.columns(3)
    m[0].metric(tr("Perte d'altitude", "Altitude loss"),
                f"{-rate:.0f} m/" + tr("jour", "day") if rate < 0 else tr("stable", "steady"))
    m[1].metric(tr("Par mois", "Per month"),
                num(-rate * 30 / 1000) + " km" if rate < 0 else "-")
    t_days, alt = project_altitude(tle, days=15 * 365)
    if rate < 0 and alt[-1] <= REENTRY_ALTITUDE_KM:
        years = t_days[-1] / 365.25
        m[2].metric(tr("Retour dans l'atmosphère", "Back into the atmosphere"),
                    tr(f"dans environ {num(years, '.0f')} an{'s' if years >= 1.5 else ''}",
                       f"in about {years:.0f} year{'s' if years >= 1.5 else ''}"))
    else:
        m[2].metric(tr("Retour dans l'atmosphère", "Back into the atmosphere"),
                    tr("pas avant 15 ans", "not within 15 years"))
    fig = go.Figure(go.Scatter(x=[reference_time + timedelta(days=float(d)) for d in t_days],
                               y=alt, line=dict(color=BLUE, width=3)))
    fig.add_hline(y=REENTRY_ALTITUDE_KM, line=dict(color=ORANGE, dash="dot"),
                  annotation_text=tr("rentrée dans l'atmosphère", "atmospheric re-entry"))
    fig.update_layout(title=tr(f"{tle.name} si personne ne remontait son orbite",
                               f"{tle.name} if nobody boosted its orbit"),
                      yaxis_title="Altitude [km]", height=420, margin=dict(t=50, b=30))
    st.plotly_chart(frozen(fig), width="stretch", config=STATIC)
    is_iss = tle.catalog_number == 25544
    st.caption(tr(
        "Attention, c'est une estimation. La densité de l'air à cette altitude change beaucoup "
        "avec l'activité du Soleil, parfois d'un facteur 5 à 10. J'ai donc réglé le modèle pour "
        "qu'il reproduise la chute mesurée aujourd'hui, puis je l'ai prolongé dans le temps : "
        "ça donne un ordre de grandeur, pas une date."
        + (" L'ISS, elle, rallume ses moteurs plusieurs fois par année pour remonter."
           if is_iss else ""),
        "Keep in mind this is an estimate. Air density at this height swings a lot with the "
        "Sun's activity, sometimes 5 to 10 fold. So I tuned the model to match today's "
        "measured drop, then extended it: it gives a ballpark, not a date."
        + (" The ISS fires its engines several times a year to climb back up." if is_iss
           else "")))

# --- Manœuvres et J2 ----------------------------------------------------------------

SITES = {"equator": 0.0, "Kourou": 5.2, "Cap Canaveral": 28.5,
         "Montréal": 45.5, "Baïkonour": 45.9}

with tabs[5]:
    st.subheader(tr("Changer d'orbite", "Changing orbits"))
    c = st.columns(3)
    h1 = c[0].number_input(tr("Altitude de départ [km]", "Start altitude [km]"), 150.0,
                           100_000.0, 300.0, step=50.0)
    h2 = c[1].number_input(tr("Altitude d'arrivée [km]", "Target altitude [km]"), 150.0,
                           500_000.0, R_GEO - R_EARTH, step=100.0,
                           help=tr("35 786 km = orbite géostationnaire",
                                   "35,786 km = geostationary orbit"))
    site = c[2].selectbox(tr("Pas de tir", "Launch site"), list(SITES), index=3, key=keyed("site"),
                          format_func=label,
                          help=tr("Un tir plein est donne une inclinaison égale à la latitude ; "
                                  "l'orbite d'arrivée est équatoriale.",
                                  "A due-east launch gives an inclination equal to the "
                                  "latitude; the target orbit is equatorial."))
    r1, r2 = R_EARTH + h1, R_EARTH + h2
    ho = hohmann(r1, r2)
    hp = hohmann_with_plane_change(r1, r2, math.radians(SITES[site]))
    rb = 2 * max(r1, r2)
    be = bielliptic(r1, r2, rb)
    st.dataframe(pd.DataFrame([{
        tr("transfert", "transfer"): t.name, tr("hypothèse", "assumption"): note,
        "Δv [km/s]": round(t.total_dv, 3),
        tr("impulsions [km/s]", "burns [km/s]"): " + ".join(f"{b:.3f}" for b in t.burns),
        tr("durée [h]", "duration [h]"): round(t.time_of_flight / 3600, 2),
    } for t, note in ((ho, tr("même plan", "same plane")),
                      (be, f"r_b = {rb:,.0f} km".replace(",", " ")),
                      (hp, f"Δi = {SITES[site]}°"))]), hide_index=True, width="stretch")

    left, right = st.columns(2)
    th = np.linspace(0, 2 * math.pi, 361)
    orb = go.Figure()
    orb.add_trace(go.Scatter(x=R_EARTH * np.cos(th), y=R_EARTH * np.sin(th), fill="toself",
                             fillcolor="#dfe9f5", line=dict(color="#9db4d3"),
                             name=tr("Terre", "Earth")))
    for r, name in ((r1, tr("départ", "start")), (r2, tr("arrivée", "target"))):
        orb.add_trace(go.Scatter(x=r * np.cos(th), y=r * np.sin(th), name=name,
                                 line=dict(color=GRAY, dash="dot")))
    a_t, e_t = ho.semi_major_axes[0], abs(r2 - r1) / (r1 + r2)
    half = np.linspace(0, math.pi, 181)
    r_t = a_t * (1 - e_t**2) / (1 + e_t * np.cos(half))
    sign = 1 if r2 >= r1 else -1
    orb.add_trace(go.Scatter(x=sign * r_t * np.cos(half), y=sign * r_t * np.sin(half),
                             name="Hohmann", line=dict(color=BLUE, width=3)))
    orb.update_layout(title=tr("Le transfert vu du pôle", "The transfer seen from the pole"),
                      height=440, xaxis=dict(scaleanchor="y", title="km"),
                      yaxis=dict(title="km"), margin=dict(t=50, b=30),
                      legend=dict(orientation="h", y=-0.15))
    left.plotly_chart(frozen(orb), width="stretch", config=STATIC)
    costs = {s: hohmann_with_plane_change(r1, r2, math.radians(lat)).total_dv
             for s, lat in SITES.items()}
    bar = go.Figure(go.Bar(x=[label(k) for k in costs], y=list(costs.values()),
                           marker_color=[ORANGE if s == site else BLUE for s in costs],
                           text=[f"{v:.2f}" for v in costs.values()], textposition="outside"))
    bar.update_layout(title=tr("Δv selon le pas de tir", "Δv by launch site"),
                      yaxis_title="Δv [km/s]", height=440, margin=dict(t=50, b=30))
    right.plotly_chart(frozen(bar), width="stretch", config=STATIC)
    extra = costs[site] - costs["equator"]
    st.caption(tr(f"Depuis {label(site)}, viser une orbite équatoriale coûte {extra:.2f} km/s "
                  "de plus qu'un départ de l'équateur. Voilà pourquoi les satellites "
                  "géostationnaires partent de bases comme Kourou.",
                  f"From {label(site)}, reaching an equatorial orbit costs {extra:.2f} km/s more "
                  "than launching from the equator. That's why geostationary satellites "
                  "launch from places like Kourou."))

    st.subheader(tr("L'aplatissement de la Terre (J2)", "Earth's flattening (J2)"))
    st.markdown(tr(
        "La Terre est renflée à l'équateur. Ce renflement fait tourner lentement le plan des "
        "orbites (Ω̇) et l'ellipse dans son plan (ω̇).",
        "Earth bulges at the equator. That bulge slowly turns the orbital plane (Ω̇) and the "
        "ellipse within it (ω̇)."))
    c = st.columns(3)
    j2_alt = c[0].number_input("Altitude [km]", 200.0, 10_000.0, 700.0, step=50.0,
                               key="j2_alt")
    j2_inc = c[1].slider(tr("Inclinaison [°]", "Inclination [°]"), 0.0, 180.0, 98.0, 0.1,
                         key="j2_inc")
    a_j2, i_j2 = R_EARTH + j2_alt, math.radians(j2_inc)
    sso_label = tr("Inclinaison héliosynchrone", "Sun-synchronous inclination")
    try:
        c[2].metric(sso_label, f"{math.degrees(sun_synchronous_inclination(a_j2)):.2f}°")
    except ValueError:
        c[2].metric(sso_label, tr("impossible", "impossible"),
                    help=tr("Orbite trop haute.", "Orbit too high."))
    m = st.columns(3)
    m[0].metric("Ω̇", f"{per_day_deg(raan_rate(a_j2, 0, i_j2)):+.3f} °/" + tr("j", "d"))
    m[1].metric("ω̇", f"{per_day_deg(argp_rate(a_j2, 0, i_j2)):+.3f} °/" + tr("j", "d"))
    m[2].metric(f"Ω̇ {tle.name}", f"{per_day_deg(raan_rate(tle.semi_major_axis_km, tle.eccentricity, math.radians(tle.inclination_deg))):+.2f} °/" + tr("j", "d"))  # noqa: E501
    incs = np.linspace(0, 180, 361)
    fig_j2 = go.Figure()
    for alt_k, dash in ((400, "solid"), (800, "dash"), (1_500, "dot")):
        fig_j2.add_trace(go.Scatter(
            x=incs, y=[per_day_deg(raan_rate(R_EARTH + alt_k, 0, math.radians(x))) for x in incs],
            name=f"{alt_k} km", line=dict(color=BLUE, dash=dash)))
    fig_j2.add_hline(y=360 / 365.2422, line=dict(color=ORANGE),
                     annotation_text=tr("héliosynchrone", "sun-synchronous"))
    fig_j2.add_trace(go.Scatter(x=[j2_inc], y=[per_day_deg(raan_rate(a_j2, 0, i_j2))],
                                mode="markers", marker=dict(size=11, color=ORANGE),
                                name=tr("ton orbite", "your orbit")))
    fig_j2.update_layout(xaxis_title=tr("Inclinaison [°]", "Inclination [°]"),
                         yaxis_title="Ω̇ [°/" + tr("jour", "day") + "]", height=400,
                         margin=dict(t=20, b=40))
    st.plotly_chart(frozen(fig_j2), width="stretch", config=STATIC)
    st.caption(tr(f"À l'inclinaison critique ({CRITICAL_INCLINATION_DEG:.2f}°), le périgée ne "
                  "bouge plus. Landsat et Sentinel-2 utilisent l'orbite héliosynchrone pour "
                  "survoler chaque lieu à la même heure solaire.",
                  f"At the critical inclination ({CRITICAL_INCLINATION_DEG:.2f}°), the perigee "
                  "stops moving. Landsat and Sentinel-2 use sun-synchronous orbits to pass "
                  "over each place at the same solar time."))

st.divider()
st.caption(tr(
    "Fait par Lenz, à Polytechnique Montréal. D'où viennent les données : les orbites des "
    "satellites sont les TLE publiés par [CelesTrak](https://celestrak.org), tirés des "
    "observations de la U.S. Space Force (avec [tle.ivanstanojevic.me]"
    "(https://tle.ivanstanojevic.me) et [wheretheiss.at](https://wheretheiss.at) en secours). "
    "Je les propage avec la bibliothèque [sgp4](https://pypi.org/project/sgp4/). Les positions "
    "de la Terre et de Mars viennent des éléments orbitaux moyens du "
    "[JPL de la NASA](https://ssd.jpl.nasa.gov/planets/approx_pos.html), et la densité de "
    "l'air en altitude, des tables du manuel de David Vallado. Le reste, je l'ai codé "
    "moi-même.",
    "Made by Lenz at Polytechnique Montréal. Where the data comes from: satellite orbits are "
    "TLEs published by [CelesTrak](https://celestrak.org), based on U.S. Space Force tracking "
    "(with [tle.ivanstanojevic.me](https://tle.ivanstanojevic.me) and "
    "[wheretheiss.at](https://wheretheiss.at) as backups). I propagate them with the "
    "[sgp4](https://pypi.org/project/sgp4/) library. Earth and Mars positions come from "
    "[NASA JPL](https://ssd.jpl.nasa.gov/planets/approx_pos.html)'s mean orbital elements, "
    "and air density at altitude from the tables in David Vallado's textbook. The rest I "
    "coded myself."))
