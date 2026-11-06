# Outil de mécanique orbitale

[![CI](https://github.com/zito7/orbital-mechanics-tool/actions/workflows/ci.yml/badge.svg)](https://github.com/zito7/orbital-mechanics-tool/actions/workflows/ci.yml)
[![Démo Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://orbital-mechanics-tool-5thqh2q8wqzzz3ajuciaem.streamlit.app/)

Mécanique orbitale en Python : suivi de satellites en temps réel à partir des TLE de CelesTrak, prédiction des passages au-dessus de Montréal, et calcul de transferts orbitaux (Hohmann, bi-elliptique, changement de plan). Une interface Streamlit regroupe le tout.

> *EN — Python orbital mechanics toolkit: real-time satellite tracking from CelesTrak TLEs (SGP4), pass predictions over Montréal, and orbital transfers (Hohmann, bi-elliptic, plane change), cross-validated against Skyfield, with an interactive Streamlit app.*

C'est la suite de mon [simulateur de trajectoire de fusée](https://github.com/zito7/rocket-trajectory-sim) : après la trajectoire, l'orbite.

**▶️ [Essayer la démo en ligne](https://orbital-mechanics-tool-5thqh2q8wqzzz3ajuciaem.streamlit.app/)**

[![Passages de l'ISS au-dessus de Montréal](docs/passes.png)](https://orbital-mechanics-tool-5thqh2q8wqzzz3ajuciaem.streamlit.app/)

## Démarrage rapide

```bash
git clone https://github.com/zito7/orbital-mechanics-tool
cd orbital-mechanics-tool
pip install -e ".[dev]"

streamlit run streamlit_app.py
pytest
```

Utilisation comme bibliothèque :

```python
from datetime import UTC, datetime
from orbit_tool import MONTREAL, Satellite, fetch_tle, find_passes, hohmann
from orbit_tool.constants import R_EARTH, R_GEO

iss = Satellite(fetch_tle(25544))                      # TLE le plus récent (CelesTrak)
lat, lon, alt = iss.subpoint(2_460_000.5)              # point sous le satellite
for p in find_passes(iss, MONTREAL, datetime.now(UTC), hours=24):
    print(p.rise, f"{p.max_elevation:.0f}°")

t = hohmann(R_EARTH + 300, R_GEO)                      # orbite basse → géostationnaire
print(f"{t.total_dv:.3f} km/s en {t.time_of_flight / 3600:.2f} h")   # 3.893 km/s en 5.28 h
```

## Fonctionnalités

| Onglet | Ce qu'il fait |
|---|---|
| 🌍 **Suivi en direct** | Télécharge le TLE le plus récent (ISS, Hubble, Tiangong ou n'importe quel numéro NORAD), calcule la position actuelle, trace 1,5 orbite au sol et affiche l'orbite en **3D**. |
| 📍 **Passages** | Liste les passages au-dessus d'un observateur (Montréal par défaut) : lever, élévation maximale, durée, azimuts, **visibilité à l'œil nu**, et trajectoire du meilleur passage dans le ciel. |
| 🚀 **Transferts orbitaux** | Compare Hohmann, bi-elliptique et Hohmann avec changement de plan. Montre le coût en Δv selon le pas de tir : équateur, Kourou, Cap Canaveral, Montréal, Baïkonour. |
| 🌐 **Perturbation J2** | Calcule la précession du nœud et la rotation du périgée dues à l'aplatissement de la Terre, et l'inclinaison héliosynchrone pour une altitude donnée. |

![Transferts orbitaux](docs/transfers.png)

![Perturbation J2 et orbites héliosynchrones](docs/j2.png)

## Comment ça marche

### Ce qui est écrit à la main, et ce qui ne l'est pas

La propagation des TLE utilise [`sgp4`](https://pypi.org/project/sgp4/), l'implémentation de référence de Vallado. Un TLE n'est précis qu'avec le modèle SGP4 qui a servi à le produire, donc le réécrire n'aurait aucun intérêt. **Tout le reste est écrit dans ce projet** et validé par des tests : éléments orbitaux, équation de Kepler, manœuvres, changements de repère, géodésie et recherche des passages.

### Éléments orbitaux et propagation (`elements.py`)

- Conversion des vecteurs d'état $(\vec r, \vec v)$ vers les six éléments classiques $(a, e, i, \Omega, \omega, \nu)$ et l'inverse, en traitant les cas circulaire et équatorial.
- Équation de Kepler $M = E - e\sin E$ résolue par Newton. La propagation à deux corps se fait par $M(t) = M_0 + n\,\Delta t$, avec $n = \sqrt{\mu / a^3}$.

### Manœuvres (`maneuvers.py`)

- **Hohmann** : ellipse de transfert $a_t = (r_1 + r_2)/2$, impulsions obtenues par la vis-viva $v^2 = \mu\,(2/r - 1/a)$.
- **Bi-elliptique** : trois impulsions en passant par un rayon intermédiaire $r_b$.
- **Changement de plan** : $\Delta v = 2v\sin(\Delta i/2)$, ou combiné avec la circularisation par la loi des cosinus, $\Delta v = \sqrt{v_1^2 + v_2^2 - 2v_1v_2\cos\Delta i}$.

Un tir plein est depuis une latitude $\varphi$ donne une orbite inclinée de $\varphi$. Pour rejoindre l'orbite géostationnaire, il faut ensuite retirer cette inclinaison. Le faire à l'apogée du transfert, là où la vitesse est la plus faible, coûte depuis Montréal **0,79 km/s de plus** que depuis l'équateur, contre 0,01 km/s depuis Kourou. C'est pourquoi les lancements vers l'orbite géostationnaire partent de bases proches de l'équateur.

### Repères et passages (`frames.py`, `tracking.py`)

1. SGP4 donne la position dans le repère **TEME** (inertiel).
2. Une rotation du temps sidéral de Greenwich (GMST, IAU-82) donne le repère terrestre **ECEF**.
3. On en tire la **latitude, longitude et altitude** sur l'ellipsoïde WGS-84 (itération à point fixe), ou l'**azimut et l'élévation** vus par l'observateur (repère est-nord-zénith).
4. Les passages sont détectés par échantillonnage toutes les 20 s. Le lever et le coucher sont affinés par la méthode de Brent, à 0,1 s près, et la culmination par une minimisation bornée.

### Passages visibles à l'œil nu (`sun.py`)

Un satellite ne brille que parce qu'il réfléchit la lumière du Soleil. Un passage est donc **visible** s'il réunit deux conditions au même moment :

1. **Le satellite est éclairé.** La position du Soleil vient de l'algorithme basse précision de l'*Astronomical Almanac*, précis à environ 0,01°. L'ombre de la Terre est modélisée par un cylindre : le satellite est dans l'ombre s'il se trouve du côté nuit et à moins d'un rayon terrestre de l'axe Terre-Soleil.
2. **L'observateur est dans la nuit.** Le Soleil doit être à plus de 6° sous son horizon, c'est-à-dire après la fin du crépuscule civil.

L'application indique la portion visible de chaque passage (✨) et peut n'afficher que ceux-là.

### Perturbation J2 (`perturbations.py`)

La Terre n'est pas une sphère : son renflement équatorial (coefficient $J_2 = 1{,}0826 \times 10^{-3}$) perturbe les orbites. Au premier ordre, les effets moyens sont, avec $p = a(1 - e^2)$ :

$$
\dot\Omega = -\frac{3}{2}\, n J_2 \left(\frac{R_\oplus}{p}\right)^2 \cos i, \qquad
\dot\omega = \frac{3}{4}\, n J_2 \left(\frac{R_\oplus}{p}\right)^2 (5\cos^2 i - 1)
$$

- Le **nœud** recule vers l'ouest pour une orbite directe ($i < 90°$). Pour l'ISS, c'est environ 5° par jour.
- Une orbite **héliosynchrone** choisit son inclinaison pour que $\dot\Omega$ fasse un tour par an : le plan de l'orbite suit alors le Soleil, et le satellite repasse au-dessus de chaque lieu à la même heure solaire. C'est l'orbite des satellites d'observation de la Terre.
- À l'**inclinaison critique** de 63,43°, le périgée ne tourne plus. Les orbites russes Molniya en tirent parti.

## Validation

Les tests (`pytest`, exécutés à chaque push sur Python 3.11 à 3.13) s'appuient sur des solutions indépendantes :

- **Kepler vs intégration numérique** : la propagation analytique est comparée à l'intégration de $\ddot{\vec r} = -\mu\vec r/r^3$ avec `solve_ivp`, pour trois orbites dont une Molniya ($e = 0{,}74$). L'écart est inférieur à 1 m.
- **Aller-retour** : état → éléments → état, à 10⁻⁹ près.
- **Manœuvres** : Hohmann de l'orbite basse vers l'orbite géostationnaire (3,89 km/s, 5,3 h), symétrie aller/retour, et le résultat classique selon lequel le bi-elliptique ne bat Hohmann qu'au-delà d'un rapport de rayons de 11,94.
- **Validation croisée avec [Skyfield](https://rhodesmill.org/skyfield/)**, une bibliothèque de référence indépendante, sur un vrai TLE de l'ISS (15 mai 2018) :
  - la position au sol concorde à **0,02°** près et l'altitude à **100 m** près sur 24 h ;
  - les levers et couchers au-dessus de Montréal concordent à **5 s** près et l'élévation maximale à **0,05°** près sur 48 h.
- **J2 vs SGP4** : la dérive du nœud de l'ISS, mesurée sur 10 jours de propagation SGP4 (qui modélise J2 indépendamment), est de −4,987°/jour, contre −4,985°/jour prédits par la formule, soit **0,04 %** d'écart.
- **Orbites héliosynchrones réelles** : on retrouve à 0,03° près l'inclinaison de Landsat 8 (705 km, 98,2°) et de Sentinel-2 (786 km, 98,57°).
- **Soleil** : déclinaison et ascension droite à l'équinoxe et au solstice de 2024 (à 0,02° près), distance au périhélie et à l'aphélie.
- **TLE** : somme de contrôle, date d'époque, rejet des lignes corrompues, repli d'une source à l'autre (réseau simulé).
- **Interface** : l'application est exécutée sans navigateur, avec une panne réseau simulée.

En écrivant ces tests, j'ai trouvé un vrai bug. La recherche de culmination travaillait en date julienne (environ 2,46 millions de jours). La tolérance relative de l'optimiseur, $\sqrt{\varepsilon}\,|x| \approx 0{,}04$ jour, dépassait alors la durée d'un passage, et l'élévation maximale était fausse de 24°. La comparaison avec Skyfield l'a révélé. La correction consiste à optimiser en secondes depuis le lever.

## Limites

- **Précision des TLE** : SGP4 donne environ 1 km d'erreur près de l'époque du TLE, et cette erreur augmente de quelques kilomètres par jour. L'application avertit quand le TLE a plus de 7 jours.
- **Repères simplifiés** : UT1 ≈ UTC et mouvement du pôle ignoré. L'erreur qui en résulte, quelques centaines de mètres au sol, est bien plus faible que celle de SGP4.
- **Visibilité** : l'ombre est cylindrique (pas de pénombre), la réfraction atmosphérique est ignorée, et la magnitude du satellite n'est pas calculée. Contrairement au reste, la visibilité n'est pas validée contre Skyfield : celui-ci a besoin d'un fichier d'éphémérides (DE421) qui n'était pas disponible hors ligne.
- **J2 séculaire seulement** : les oscillations à courte période, J3, J4, la traînée et les autres corps célestes ne sont pas modélisés dans `perturbations.py`. SGP4 les prend en partie en compte pour le suivi des TLE.
- **Manœuvres impulsionnelles** : les poussées sont supposées instantanées, entre orbites circulaires.
- **Sources de TLE** : CelesTrak, puis deux sources de secours (TLE API d'ivanstanojevic.me, puis wheretheiss.at pour l'ISS). La source utilisée est affichée dans l'application.
- **Mode hors ligne** : si aucune source ne répond, l'application affiche le TLE historique de 2018 à sa date d'époque, avec un avertissement. Les captures ci-dessus ont été faites dans ce mode.

## Feuille de route

- [x] Passages visibles à l'œil nu (position du Soleil, ombre de la Terre)
- [x] Vue 3D de l'orbite
- [x] Perturbation J2 : précession du nœud, orbites héliosynchrones
- [ ] Validation de la visibilité contre Skyfield (avec les éphémérides DE421)
- [ ] Problème de Lambert et diagrammes de fenêtres de lancement (*porkchop plots*)
- [x] [Démo en ligne](https://orbital-mechanics-tool-5thqh2q8wqzzz3ajuciaem.streamlit.app/) sur Streamlit Community Cloud

## Structure

```
src/orbit_tool/
├── constants.py    # constantes WGS-84
├── elements.py     # éléments orbitaux, Kepler, propagation à deux corps
├── maneuvers.py    # Hohmann, bi-elliptique, changement de plan
├── tle.py          # lecture des TLE, téléchargement CelesTrak
├── frames.py       # GMST, TEME → ECEF → géodésique, azimut/élévation
├── tracking.py     # propagation SGP4, trace au sol, passages et visibilité
├── sun.py          # position du Soleil, ombre de la Terre
├── perturbations.py # J2 : précession du nœud, orbites héliosynchrones
└── data/           # TLE réel de l'ISS (2018) pour les tests hors ligne
streamlit_app.py    # interface interactive
tests/              # tests pytest (dont validation croisée avec Skyfield)
```

## Licence

MIT
