# Outil de mécanique orbitale

[![CI](https://github.com/zito7/orbital-mechanics-tool/actions/workflows/ci.yml/badge.svg)](https://github.com/zito7/orbital-mechanics-tool/actions/workflows/ci.yml)
[![Démo Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://zito7.github.io/orbital-mechanics-tool/)

**▶ Démo : [zito7.github.io/orbital-mechanics-tool](https://zito7.github.io/orbital-mechanics-tool/)**, qui tourne entièrement dans ton navigateur : Python en WebAssembly via [stlite](https://github.com/whitphx/stlite), TLE téléchargés en direct depuis CelesTrak par ton propre navigateur. Pas de serveur, donc l'ISS ne s'endort jamais (elle, en tout cas).

Tout a commencé par une question simple : quand est-ce que je peux voir passer l'ISS au-dessus de Montréal? Pour y répondre, il faut télécharger son orbite, la propager, passer d'un repère à l'autre et calculer où elle se trouve dans le ciel. Une fois tout ça en place, j'ai ajouté les transferts d'orbite et l'effet de l'aplatissement de la Terre.

C'est le grand frère de mon [jumeau numérique de fusée](https://github.com/zito7/rocket-digital-twin) : la fusée monte, ici on reste là-haut.

[Essayer la démo](https://zito7.github.io/orbital-mechanics-tool/).

*English: an orbital mechanics toolkit in Python (live satellite tracking from CelesTrak TLEs, pass predictions over Montréal, Hohmann and bi-elliptic transfers, J2 perturbation), cross-checked against Skyfield.*

[![Les passages de l'ISS au-dessus de Montréal](docs/passes.png)](https://zito7.github.io/orbital-mechanics-tool/)

## L'essayer chez soi

```bash
git clone https://github.com/zito7/orbital-mechanics-tool
cd orbital-mechanics-tool
pip install -e ".[dev]"
streamlit run streamlit_app.py
pytest
```

Ou directement en Python :

```python
from datetime import UTC, datetime
from orbit_tool import MONTREAL, Satellite, fetch_tle, find_passes, hohmann
from orbit_tool.constants import R_EARTH, R_GEO

iss = Satellite(fetch_tle(25544))
for p in find_passes(iss, MONTREAL, datetime.now(UTC), hours=24):
    print(p.rise, f"{p.max_elevation:.0f}°", "visible" if p.visible else "")

t = hohmann(R_EARTH + 300, R_GEO)
print(f"{t.total_dv:.3f} km/s en {t.time_of_flight / 3600:.2f} h")   # 3.893 km/s en 5.28 h
```

## Ce que fait l'application

On choisit un satellite (l'ISS, Hubble, Tiangong ou n'importe quel numéro NORAD) et l'endroit où on se trouve : une ville de la liste, sa position actuelle ou des coordonnées. Tout s'affiche ensuite à l'heure locale, en français ou en anglais.

- **En direct** : la position du satellite, qui se met à jour toute seule toutes les 10 secondes, sa trace au sol et son orbite en 3D.
- **Passages** : quand le satellite passera au-dessus de toi, et surtout où regarder, en mots simples. Par exemple : « Il apparaîtra vers l'ouest. Il montera à mi-hauteur dans le ciel, vers le nord, puis disparaîtra vers le nord-est. » Un bouton ajoute les passages à ton calendrier, avec un rappel 5 minutes avant.
- **Rapprochements** : à quel moment deux satellites passeront le plus près l'un de l'autre, et à quelle distance.
- **Vers Mars** : le diagramme des fenêtres de lancement Terre-Mars, pour 2026, 2028 et 2031.
- **Orbite qui baisse** : de combien le satellite descend chaque jour, et quand il retomberait si personne ne le remontait.
- **Manœuvres et J2** : les transferts d'orbite et l'effet de l'aplatissement de la Terre.

![Les transferts orbitaux](docs/transfers.png)

## Ce que j'ai écrit moi-même, et ce que j'emprunte

Pour propager les TLE, j'utilise la bibliothèque `sgp4`. Un TLE n'est précis qu'avec le modèle qui a servi à le produire, donc le réécrire n'aurait eu aucun intérêt. Tout le reste est fait à la main : les éléments orbitaux, l'équation de Kepler, les manœuvres, les changements de repère, la recherche des passages, le problème de Lambert, les rapprochements et la chute des orbites. Je m'en suis servi pour vraiment comprendre ces calculs, pas seulement pour appeler une fonction.

## Comment ça marche

### Les orbites

Le module `elements.py` passe de la position et de la vitesse d'un satellite à ses six éléments orbitaux, et inversement. J'y gère les cas pénibles, les orbites circulaires ou équatoriales, où certains angles ne sont plus définis. Pour la propagation, je résous l'équation de Kepler, $M = E - e\sin E$, par la méthode de Newton.

### Les transferts

Le transfert de Hohmann passe d'une orbite circulaire à une autre par une demi-ellipse. Les deux impulsions viennent de l'équation de la vis-viva, $v^2 = \mu\,(2/r - 1/a)$. J'ai aussi codé le transfert bi-elliptique et le changement de plan.

Un résultat m'a frappé. Un tir plein est depuis Montréal donne une orbite inclinée de 45,5°, qu'il faut ensuite ramener à l'équateur pour atteindre l'orbite géostationnaire. Même en faisant ce virage là où c'est le moins cher, au point le plus haut du transfert, ça coûte 0,79 km/s de plus qu'un départ de l'équateur. Depuis Kourou, en Guyane, le surcoût n'est que de 0,01 km/s. On comprend tout de suite pourquoi on lance les satellites géostationnaires de là-bas.

### Les passages

SGP4 donne la position du satellite dans un repère qui ne tourne pas avec la Terre. Je la fais tourner du temps sidéral de Greenwich pour passer dans le repère terrestre, puis je calcule la latitude, la longitude et l'altitude, ou bien l'azimut et l'élévation vus depuis Montréal. Pour trouver les passages, j'échantillonne toutes les 20 secondes, puis j'affine le lever et le coucher à un dixième de seconde près.

Un passage est visible à l'œil nu quand deux conditions sont réunies en même temps : le satellite est au soleil, et il fait nuit chez l'observateur. Il me fallait donc la position du Soleil (un algorithme simplifié de l'*Astronomical Almanac*) et l'ombre de la Terre, que je modélise par un cylindre.

### Dire où regarder

Un tableau d'azimuts ne parle à personne. Je traduis donc chaque passage en consignes : la direction en mots (nord-ouest plutôt que 315°), la hauteur avec un repère concret (un poing tendu à bout de bras couvre environ 10° du ciel), et ce qu'il faut chercher (un point brillant qui avance sans clignoter, alors qu'un avion clignote). Les passages s'exportent en fichier `.ics`, que tous les calendriers savent lire.

### Vers Mars

La Terre et Mars ne s'alignent bien qu'une fois tous les 26 mois. Pour chaque date de départ et chaque durée de voyage, je résous le problème de Lambert : quelle orbite autour du Soleil relie la Terre au départ et Mars à l'arrivée? J'utilise la méthode des variables universelles décrite par Curtis. Les positions des planètes viennent des éléments orbitaux moyens publiés par le JPL. Le résultat est le diagramme « porkchop », où les zones sombres demandent le moins d'énergie.

![Le diagramme des fenêtres de lancement vers Mars](docs/mars.png)

### Les rapprochements

Pour deux satellites, je calcule leur distance toutes les 30 secondes sur plusieurs jours, puis j'affine chaque minimum au centième de seconde. C'est la première étape de ce que font les opérateurs pour éviter les collisions. Ils y ajoutent ensuite l'incertitude sur les positions pour estimer une probabilité de collision.

### L'orbite qui baisse

Même à 400 km, il reste un peu d'air, et l'ISS descend de quelques dizaines de mètres par jour. La mesure vient du TLE lui-même, qui contient la vitesse à laquelle l'orbite raccourcit. Pour la projeter dans le temps, j'utilise une atmosphère exponentielle par tranches (la table de Vallado), calibrée sur cette mesure. La densité de la haute atmosphère varie beaucoup avec l'activité du Soleil, donc c'est un ordre de grandeur, pas une prévision.

![La chute de l'ISS si personne ne la remontait](docs/decay.png)

### L'aplatissement de la Terre

La Terre est renflée à l'équateur. Ce renflement fait tourner lentement le plan des orbites, de l'ordre de 5° par jour vers l'ouest pour l'ISS. Les satellites d'observation s'en servent : on choisit l'inclinaison pour que l'orbite fasse exactement un tour par an, au même rythme que le Soleil. Le satellite repasse alors au-dessus de chaque endroit à la même heure solaire. C'est l'orbite héliosynchrone.

$$
\dot\Omega = -\frac{3}{2}\, n J_2 \left(\frac{R_\oplus}{p}\right)^2 \cos i
$$

![L'onglet J2 et les orbites héliosynchrones](docs/j2.png)

## Comment je sais que c'est juste

Le plus utile a été de comparer mes calculs à [Skyfield](https://rhodesmill.org/skyfield/), une bibliothèque de référence, sur un vrai TLE de l'ISS daté du 15 mai 2018. Sur 24 heures, la position au sol concorde à 0,02° près et l'altitude à 100 m près. Sur 48 heures, les levers et les couchers au-dessus de Montréal concordent à 5 secondes près.

C'est d'ailleurs comme ça que j'ai trouvé mon pire bug. Mes élévations maximales étaient fausses de 24°. L'optimiseur qui cherche le sommet du passage travaillait en date julienne, des nombres autour de 2,46 millions. Sa tolérance relative, d'environ 0,04 jour, était plus longue que le passage lui-même : il s'arrêtait n'importe où. Je fais maintenant la recherche en secondes depuis le lever.

Les autres vérifications :

- ma propagation par Kepler colle à une intégration numérique à moins d'un mètre près, y compris pour une orbite Molniya très allongée ;
- le transfert de Hohmann vers l'orbite géostationnaire donne bien 3,89 km/s en 5,3 h, et le bi-elliptique ne devient avantageux qu'au-delà du rapport de rayons classique de 11,94 ;
- pour l'ISS, la dérive du plan de l'orbite que mesure SGP4 (-4,987° par jour) colle à ma formule (-4,985° par jour) ;
- je retrouve à 0,03° près l'inclinaison de Landsat 8 et de Sentinel-2, deux satellites héliosynchrones ;
- la position du Soleil tombe juste à l'équinoxe et au solstice de 2024 ;
- mon solveur de Lambert retrouve au dix-millième près l'exemple 5.2 du manuel de Curtis, et sa solution, propagée par Kepler, arrive bien au point visé ;
- la fenêtre vers Mars de 2020 tombe à la mi-juillet : Hope est partie le 19 juillet 2020, Tianwen-1 le 23 et Perseverance le 30 ;
- la chute de l'ISS lue dans le TLE (-15,9 m par jour) concorde à 16 % près avec celle qu'on mesure en propageant SGP4 (-18,9 m par jour), deux estimations indépendantes ;
- les rapprochements trouvés concordent au centième de kilomètre avec une recherche seconde par seconde.

## Limites

Les TLE vieillissent vite : environ un kilomètre d'erreur au départ, puis quelques kilomètres de plus chaque jour. L'application prévient quand le TLE a plus d'une semaine. Je simplifie aussi certains changements de repère, ce qui ajoute quelques centaines de mètres d'erreur, très peu à côté de celle de SGP4.

Pour la visibilité, l'ombre est un cylindre, sans pénombre ni réfraction, et je ne calcule pas la brillance du satellite. Je n'ai pas non plus pu comparer cette partie à Skyfield, qui a besoin d'un fichier d'éphémérides que je ne pouvais pas télécharger.

L'application va chercher les TLE chez CelesTrak, puis chez deux sources de secours si CelesTrak ne répond pas. Si aucune ne répond, elle affiche un TLE de 2018 et le signale. Les captures de ce README ont été faites dans ce mode.

Les rapprochements reposent sur des TLE précis à environ un kilomètre : ils servent à repérer les situations à surveiller, pas à estimer un vrai risque de collision. Pour Mars, je ne compte que l'énergie de départ et d'arrivée, sans l'attraction de la Terre et de Mars pendant le voyage.

Pour la suite, j'aimerais estimer la brillance des satellites, et ajouter les lancements Starlink, qu'on voit défiler en file indienne.

## Organisation du code

```
src/orbit_tool/
  elements.py       # éléments orbitaux, Kepler
  maneuvers.py      # Hohmann, bi-elliptique, changement de plan
  tle.py            # lecture et téléchargement des TLE
  frames.py         # repères, géodésie, azimut et élévation
  tracking.py       # SGP4, trace au sol, passages
  sun.py            # Soleil et ombre de la Terre
  perturbations.py  # effet J2
  describe.py       # passages traduits en consignes simples
  ics.py            # export vers les calendriers
  conjunction.py    # rapprochements entre deux satellites
  lambert.py        # problème de Lambert, fenêtres vers Mars
  decay.py          # chute de l'orbite par la traînée
  data/             # un vrai TLE de l'ISS pour les tests
streamlit_app.py
tests/
```

Licence MIT.
