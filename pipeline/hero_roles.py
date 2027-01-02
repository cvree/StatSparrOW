#!/usr/bin/env python3
"""
hero_roles.py — heroes whose role changed during the season.

The heroes table holds ONE role per hero: the role it has today. A rework
can move a hero between roles mid-season (Sombra went from Damage to
Support with Season 5 on 2026-10-06), so a VOD or a spreadsheet card from
before the change still shows that hero in its old role's slot.

The reference catalog (`sample_data.json`) records the old role under
`pastRoles` ([{"role": "Damage", "until": "2026-10-06"}], `until` being
the first day of the new role). This module reads it so the detector, the
comp solver and the sheet importer can accept a hero in any role it has
held, and name the role it played on a given date.
"""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "sample_data.json")

_PAST: dict[str, list[dict]] | None = None


def past_roles() -> dict[str, list[dict]]:
    """{hero_id: [{'role', 'until'}, ...]} for heroes that changed role."""
    global _PAST
    if _PAST is None:
        try:
            with open(SAMPLE, "r", encoding="utf-8") as f:
                heroes = json.load(f).get("heroes") or []
        except (OSError, ValueError):
            heroes = []
        _PAST = {h["id"]: sorted(h["pastRoles"], key=lambda r: r.get("until") or "")
                 for h in heroes if h.get("pastRoles")}
    return _PAST


def roles_held(hero_id: str | None, current: str | None) -> set[str]:
    """Every role `hero_id` has played this season, current one included."""
    out = {current} if current else set()
    out.update(r["role"] for r in past_roles().get(hero_id or "", []) if r.get("role"))
    return out


def can_play(hero_id: str | None, role: str, current: str | None) -> bool:
    """True when `hero_id` has held `role` (now or before a rework)."""
    return role in roles_held(hero_id, current)


def role_on(hero_id: str | None, date: str | None, current: str | None) -> str | None:
    """The role `hero_id` played on ISO `date` (YYYY-MM-DD). With no date,
    or a date after every change, the current role."""
    if date:
        for r in past_roles().get(hero_id or "", []):
            if r.get("until") and str(date)[:10] < r["until"]:
                return r.get("role") or current
    return current


# ---------------------------------------------------------------- subroles
# Every hero's subrole, as Blizzard's own hero statistics page lists it
# (overwatch.blizzard.com/en-us/rates/, the `subrole` field of each hero in
# the page's data table), read on 2026-12-07. Fan wikis disagree on a few
# (Hazard, Sombra); this table follows Blizzard only.
# pipeline/ranked_rates.py checks it against the live page on every run and
# fails, naming the hero, when Blizzard moves one: update it here, then run
#   python3 pipeline/hero_roles.py --write-js
# to rewrite assets/data/hero_subroles.v1.js for the site.
SUBROLE_ORDER: dict[str, list[str]] = {
    "Damage": ["Flanker", "Sharpshooter", "Specialist", "Recon"],
    "Support": ["Medic", "Tactician", "Survivor"],
    "Tank": ["Stalwart", "Initiator", "Bruiser"],
}

SUBROLES: dict[str, str] = {
    # Damage
    "anran": "Flanker", "genji": "Flanker", "reaper": "Flanker", "shion": "Flanker",
    "tracer": "Flanker", "vendetta": "Flanker", "venture": "Flanker",
    "ashe": "Sharpshooter", "cass": "Sharpshooter", "hanzo": "Sharpshooter",
    "sojourn": "Sharpshooter", "widow": "Sharpshooter",
    "bastion": "Specialist", "emre": "Specialist", "hudson": "Specialist", "junkrat": "Specialist", "mei": "Specialist",
    "soldier": "Specialist", "sym": "Specialist", "torb": "Specialist",
    "echo": "Recon", "freja": "Recon", "pharah": "Recon", "sierra": "Recon",
    # Support
    "kiriko": "Medic", "lw": "Medic", "mercy": "Medic", "moira": "Medic",
    "ana": "Tactician", "bap": "Tactician", "jetcat": "Tactician", "lucio": "Tactician",
    "sombra": "Tactician", "zen": "Tactician",
    "brig": "Survivor", "doctrine": "Survivor", "illari": "Survivor", "juno": "Survivor",
    "mizuki": "Survivor", "wuyang": "Survivor",
    # Tank
    "dmon": "Stalwart", "domina": "Stalwart", "jq": "Stalwart", "ram": "Stalwart",
    "rein": "Stalwart", "sigma": "Stalwart",
    "dva": "Initiator", "doomfist": "Initiator", "hazard": "Initiator", "winston": "Initiator",
    "ball": "Initiator",
    "mauga": "Bruiser", "orisa": "Bruiser", "hog": "Bruiser", "zarya": "Bruiser",
}


def subrole(hero_id: str | None) -> str | None:
    """Blizzard's subrole for `hero_id` ("Flanker", "Medic", ...), or None."""
    return SUBROLES.get(hero_id or "")


def role_of_subrole(name: str) -> str | None:
    """The role a subrole belongs to: "Flanker" -> "Damage"."""
    for role, subs in SUBROLE_ORDER.items():
        if name in subs:
            return role
    return None


SUBROLE_JS = os.path.join(os.path.dirname(HERE), "assets", "data", "hero_subroles.v1.js")


def render_subroles_js() -> str:
    doc = {"order": SUBROLE_ORDER, "heroes": dict(sorted(SUBROLES.items()))}
    return ("/* GENERATED by pipeline/hero_roles.py --write-js: every hero's subrole.\n"
            "   Do not hand-edit; change SUBROLES in pipeline/hero_roles.py. */\n"
            "window.OWCS_SUBROLES = %s;\n" % json.dumps(doc, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    import sys
    if "--write-js" in sys.argv[1:]:
        with open(SUBROLE_JS, "w", encoding="utf-8") as f:
            f.write(render_subroles_js())
        print("wrote", os.path.relpath(SUBROLE_JS, os.path.dirname(HERE)))
    else:
        print("usage: python3 pipeline/hero_roles.py --write-js")
