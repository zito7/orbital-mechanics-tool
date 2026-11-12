"""Traduire un passage en consignes simples : où regarder, à quelle hauteur, quoi chercher.

Le but est qu'une personne qui n'a jamais entendu parler d'azimut puisse sortir et voir
le satellite. Les textes existent en français et en anglais.
"""

from __future__ import annotations

from .tracking import Pass

DIRECTIONS = {
    "fr": ("le nord", "le nord-est", "l'est", "le sud-est", "le sud", "le sud-ouest",
           "l'ouest", "le nord-ouest"),
    "en": ("north", "northeast", "east", "southeast", "south", "southwest", "west",
           "northwest"),
}


SHORT = {"fr": ("N", "NE", "E", "SE", "S", "SO", "O", "NO"),
         "en": ("N", "NE", "E", "SE", "S", "SW", "W", "NW")}


def _sector(azimuth_deg: float) -> int:
    return int(((azimuth_deg % 360) + 22.5) // 45) % 8


def compass(azimuth_deg: float, lang: str = "fr") -> str:
    """Azimut en degrés (0 = nord, 90 = est) -> direction en mots, sur 8 secteurs."""
    return DIRECTIONS[lang][_sector(azimuth_deg)]


def compass_short(azimuth_deg: float, lang: str = "fr") -> str:
    """Abréviation (N, NE, SO...) pour les tableaux étroits."""
    return SHORT[lang][_sector(azimuth_deg)]


def height(elevation_deg: float, lang: str = "fr") -> str:
    """Élévation -> phrase sur la hauteur. Un poing tendu à bout de bras couvre environ 10°."""
    fr = lang == "fr"
    if elevation_deg >= 75:
        return ("Il passera presque juste au-dessus de ta tête" if fr
                else "It will pass almost straight overhead")
    if elevation_deg >= 50:
        return "Il montera haut dans le ciel" if fr else "It will climb high in the sky"
    if elevation_deg >= 30:
        return ("Il montera à mi-hauteur dans le ciel" if fr
                else "It will climb halfway up the sky")
    fists = max(1, round(elevation_deg / 10))
    if fr:
        return (f"Il restera assez bas, à environ {fists} poing{'s' if fists > 1 else ''} "
                "au-dessus de l'horizon (bras tendu)")
    return (f"It will stay fairly low, about {fists} fist{'s' if fists > 1 else ''} above the "
            "horizon (arm stretched out)")


def plain_language(p: Pass, look_azimuth: float, local_time: str, lang: str = "fr") -> str:
    """Phrase complète pour un passage. look_azimuth : direction au moment de la culmination."""
    minutes = max(1, round(p.duration_s / 60))
    if lang == "fr":
        txt = (f"Le {local_time}, il apparaîtra vers {compass(p.rise_azimuth)}. "
               f"{height(p.max_elevation)}, vers {compass(look_azimuth)}, puis disparaîtra "
               f"vers {compass(p.set_azimuth)}, environ {minutes} min plus tard.")
        if p.visible:
            txt += (" Il sera éclairé par le Soleil alors qu'il fera nuit chez toi : cherche "
                    "un point brillant qui avance sans clignoter (un avion, lui, clignote).")
        else:
            txt += (" Il ne sera pas visible à l'œil nu : soit il fera jour, soit le satellite "
                    "sera dans l'ombre de la Terre.")
        return txt
    txt = (f"On {local_time}, it will appear in the {compass(p.rise_azimuth, 'en')}. "
           f"{height(p.max_elevation, 'en')}, towards the {compass(look_azimuth, 'en')}, "
           f"then vanish in the {compass(p.set_azimuth, 'en')} about {minutes} min later.")
    if p.visible:
        txt += (" It will be lit by the Sun while it's dark where you are: look for a bright "
                "dot moving steadily without blinking (planes blink).")
    else:
        txt += (" You won't see it with the naked eye: either it's daytime or the satellite "
                "is in Earth's shadow.")
    return txt
