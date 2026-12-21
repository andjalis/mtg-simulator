"""Removal and fight templates: destroy/exile with a restriction (enchantment, noncreature artifact,
Vehicle, power 4 or greater, flying), "fights", "deals damage equal to its power" and "untap target
creature". Joined to the templates in mtgsim.cards; the engine hands KINDS to resolve() here.

A fight or bite is two effects: ``fight_mark`` picks the creature you control, the next effect picks the
opponent's creature, and resolve() reads the first target from the stack item.
"""
from __future__ import annotations

import re
from . import wordings

KINDS = {"fight_mark", "fight", "bite", "untap_target", "bounce_own"}
_KW = "flying|first strike|double strike|deathtouch|lifelink|vigilance|trample|haste|hexproof|indestructible|menace|reach"
_THEIRS = r"(?:an opponent controls|you don't control)"


def _up_to(group):
    """"up to one target ...": the target is optional (Effect data read by Game.legal_target)."""
    return {"optional_target": True} if group else {}


def _destroy(target, flt):
    def build(m):
        from .cards import Effect  # at match time: this module loads before cards
        return Effect("destroy", target=target, filter=flt(m) if callable(flt) else flt)
    return build


EFFECT_PATTERNS = wordings.patterns("removal") + [
    # "Put target creature you control on top of its owner's library" (Civic Guildmage):
    # the tuck_perm kind with an own-permanent target.
    # "Target creature's owner puts it on their choice of the top or bottom of their
    # library." (Dire Downdraft) — always the top here.
    # "That creature can't be regenerated." — the rider after a destroy that already
    # parsed (cards/parse.py attaches no_regen to the destroy for the "it/they" wordings
    # in the same run; these leftovers only stop the card parsing). The destroyed
    # permanent may still be regenerated: recorded simplification.
    (r"(?:it|they|that creature|that permanent|the creature|the creatures|those creatures|"
     r"a creature destroyed this way|creatures destroyed this way|creatures dealt damage "
     r"this way|artifacts destroyed this way) can't be regenerated(?: this turn| this way)?"
     r"(?:, of course)?", lambda m: None),
    # "Target creature can't be regenerated this turn." — a standalone anti-regeneration
    # lock (Gravebind, Hurr Jackal, Furnace Brood): the target's regeneration is blocked
    # until end of turn.
    (r"destroy (up to one )?target (nonbasic )?land(?: (an opponent controls|you don't control))?",
     lambda m: _effect("destroy", "land", filter="land:" + ("nonbasic:" if m[2] else "") + ("opp" if m[3] else ""),
                       data=_up_to(m[1]))),
    (r"target creature you control deals damage equal to its power to each of two other target creatures",
     lambda m: _pair("bite") + [_distinct(_pair("bite")[1])]),
    (r"put a \+1/\+1 counter on each of up to two target creatures",
     lambda m: [_up_to_one(_distinct(_counter())), _up_to_one(_distinct(_counter()))]),     # 0..2 targets (#845)
    (r"destroy (up to one )?target artifact, enchantment, or creature with flying",
     lambda m: _effect("destroy", "nonland_perm", filter="art_ench_fly", data=_up_to(m[1]))),
    (r"return up to one other target permanent you control to its owner's hand",
     lambda m: _effect_bounce_own()),
    (r"(?:destroy|exile) target enchantment(?: an opponent controls| you don't control)?",
     _destroy("artifact_enchantment", "enchantment")),
    (r"(?:destroy|exile) target noncreature artifact", _destroy("artifact_enchantment", "noncreature_artifact")),
    (r"(?:destroy|exile) target Vehicle", _destroy("artifact", "subtype:Vehicle")),
    (r"exile target artifact", _destroy("artifact", "")),
    (r"(?:destroy|exile) target creature with power (\d+) or greater",
     _destroy("creature", lambda m: f"min_power:{m[1]}")),
    (r"(?:destroy|exile) target creature with (flying|reach)", _destroy("creature", lambda m: f"kw:{m[1].lower()}")),
    (r"(destroy|exile) (up to one )?target ((?:artifact|enchantment|creature|planeswalker|nonland permanent)"
     r"(?:(?:,| or|, or) (?:artifact|enchantment|creature|planeswalker))*)(?: (an opponent controls|you don't control))?"
     r"(?: with (mana value|power|toughness) (\d+) or (less|greater))?", lambda m: _removal_pattern(m)),
    (r"(?:for each opponent, )?exile (?:up to one )?(?:other )?target (?:non-(\w+) )?((?:artifact|enchantment|creature|planeswalker|nonland permanent)"
     r"(?:(?:,| or|, or) (?:artifact|enchantment|creature|planeswalker))*)(?: other than enchanted creature)?(?: (an opponent controls|you control))?"
     r"(?: with (mana value) (\d+) or (less|greater))? until ~ leaves the battlefield", lambda m: _oring(m)),
    (r"target creature you control fights target creature " + _THEIRS, lambda m: _pair("fight")),
    (r"target creature you control deals damage equal to its power to target creature " + _THEIRS,
     lambda m: _pair("bite")),
    (r"target creature you control deals damage equal to its power to target creature or planeswalker( " + _THEIRS + ")?",
     lambda m: _pair("bite", "creature_pw", "opp" if m[1] else "")),
    # "Destroy target creature that player controls" (Blind Zealot): the trigger's
    # damaged player, not a normally chosen target.
]


def _effect(kind, target, data=None, filter=""):
    from .cards import Effect
    return Effect(kind, target=target, data=data or {}, filter=filter)


def _distinct(eff):
    eff.data = dict(eff.data, distinct=True)
    return eff


def _up_to_one(eff):
    """One of "each of up to N target ..." (#845): each slot may stay empty, so 0..N targets are legal."""
    eff.data = dict(eff.data, optional_target=True)
    return eff


def _counter():
    from .cards import Effect
    return Effect("add_counter", 1, target="creature_mine", data={"counter": "+1/+1"})


def _pair(kind, target="creature", flt="opp"):
    from .cards import Effect
    return [Effect("fight_mark", target="creature_mine"), Effect(kind, target=target, filter=flt)]


def _effect_bounce_own():
    """'Return up to one other target permanent you control': any permanent of yours (lands too), optional,
    and never the source itself (#435)."""
    from .cards import Effect
    return Effect("bounce_own", target="permanent", filter="mine", data={"other": True, "optional_target": True})


_ORD = ("artifact", "enchantment", "creature", "planeswalker")


def _removal_pattern(m):
    """destroy/exile target <types> [an opponent controls] [with mana value / power / toughness N or less / greater]."""
    from .cards import Effect, NO_MATCH
    types = [t for t in re.split(r",? or |, ", m[3]) if t]
    if not (m[4] or m[5]) and len(types) == 1 and types[0] in ("creature", "artifact", "enchantment"):
        return NO_MATCH            # the plain templates in cards/patterns.py handle these
    kind = types[0] if len(types) == 1 and types[0] in ("creature", "artifact") else "nonland_perm"
    stat = {"mana value": "cmc", "power": "power", "toughness": "toughness"}.get(m[5], "")
    cond = f"{stat}{'<=' if m[7] == 'less' else '>='}{m[6]}" if stat else ""
    flt = f"x:{','.join(types)}|{cond}|{'opp' if m[4] else ''}"
    return Effect("destroy", target=kind, filter=flt, data=_up_to(m[2]))


def _oring(m):
    from .cards import Effect
    types = [t for t in re.split(r",? or |, ", m[2]) if t]
    cond = f"cmc{'<=' if m[6] == 'less' else '>='}{m[5]}" if m[4] else ""
    who = "mine" if m[3] == "you control" else "opp" if m[3] else ""
    flt = f"x:{','.join(types)}|{cond}|{who}|{m[1] or ''}"
    return Effect("oring", target="nonland_perm", filter=flt)


def x_passes(flt: str, perm, by) -> bool:
    parts = flt[2:].split("|")
    types, cond, opp = parts[:3]
    nonsub = parts[3] if len(parts) > 3 else ""
    if nonsub and nonsub.capitalize() in perm.card.subtypes:
        return False
    if opp == "mine":
        if perm.controller is not by:
            return False
    elif opp and perm.controller is by:
        return False
    ok = False
    for t in types.split(","):
        ok |= (perm.is_creature if t == "creature" else perm.card.is_artifact if t == "artifact" else
               "Enchantment" in perm.card.types if t == "enchantment" else perm.is_planeswalker if t == "planeswalker"
               else not perm.card.is_land)
    if cond:
        stat, op, n = re.fullmatch(r"(cmc|power|toughness)(<=|>=)(\d+)", cond).groups()
        val = {"cmc": perm.card.cmc, "power": perm.power, "toughness": perm.toughness}[stat]
        ok &= val <= int(n) if op == "<=" else val >= int(n)
    return ok


def passes(flt: str, perm):
    """True/False for the restrictions defined here, None for any other filter."""
    if flt == "noncreature":
        return not perm.is_creature
    if flt == "creature_or_ench":
        return perm.is_creature or "Enchantment" in perm.card.types
    if flt == "art_ench_fly":
        return perm.card.is_artifact or "Enchantment" in perm.card.types or (perm.is_creature and perm.has("flying"))
    if flt == "enchantment":
        return "Enchantment" in perm.card.types
    if flt == "noncreature_artifact":
        return perm.card.is_artifact and not perm.is_creature
    if flt.startswith("subtype:"):
        return flt[8:] in perm.card.subtypes
    if flt.startswith("min_power:"):
        return perm.power >= int(flt[10:])
    if flt.startswith("kw:"):
        return perm.has(flt[3:])
    return None


def choose(game, me, eff):
    """Targets for the kinds here (used by default_choose_target), or the string "n/a"."""
    mine = [x for x in game.legal_targets(me, eff) if x.controller is me]
    theirs = [x for x in game.legal_targets(me, eff) if x.controller is not me]
    from .engine import perm_value
    if eff.kind == "bounce_own":     # only worth it to replay a "when enters" ability
        return max((x for x in mine if (x.card.etb_effects or any(t.event == "etb" for t in x.card.triggers)) and x.card.cmc <= 3), key=perm_value, default=None)
    if eff.kind in ("fight_mark", "untap_target"):
        if eff.kind == "untap_target":
            mine = [x for x in mine if x.tapped]
        return max(mine, key=lambda x: (x.power, perm_value(x)), default=None)
    fighter, bonus = _fighter(game, me)
    ours = [fighter] if fighter is not None else me.creatures
    power = max((c.power + bonus for c in ours), default=0)
    kill = [x for x in theirs if x.toughness - x.damage <= power and not x.has("indestructible")]
    if eff.kind == "fight":     # don't trade down: the creature must also survive or be worth less
        kill = [x for x in kill if x.power < max((c.toughness - c.damage + bonus for c in ours), default=0)
                or perm_value(x) >= max((perm_value(c) for c in ours), default=0)]
    return max(kill, key=perm_value, default=None)


def _fighter(game, me):
    """The creature of mine already chosen as the spell's first target (it fights or bites), and the +1/+1
    counters or pump the same spell gives it first, when its condition holds (Ancient Animus: if it's legendary)."""
    from .engine.state import Permanent
    chosen = getattr(game, "_choosing_targets", None) or []
    at = _mark_index(getattr(game, "_choosing_effects", None) or (), len(chosen))
    fighter = chosen[at] if len(chosen) > at and isinstance(chosen[at], Permanent) and chosen[at].controller is me else None
    if fighter is None:
        return None, 0
    bonus = 0
    for e, t in zip(getattr(game, "_choosing_effects", ()), chosen):
        plus = e.data.get("counter") == "+1/+1" and e.kind == "add_counter" or e.kind == "p1_counters"
        if t is fighter and plus and (not e.cond or game.check_cond(me, e, None, fighter)):
            bonus += max(1, e.amount)
    return fighter, bonus


def _mark_index(effects, n, eff=None) -> int:
    """Where the fighter's target sits: the last "target creature you control" mark before this effect (the fight
    mode of a modal spell can follow another chosen mode: Brigid's Command), else the first target."""
    effects = list(effects)
    end = next((i for i, e in enumerate(effects) if e is eff), len(effects)) if eff is not None else len(effects)
    marks = [i for i, e in enumerate(effects[:min(end, n)]) if e.kind == "fight_mark"]
    return marks[-1] if marks else 0


def resolve(game, p, eff, target, item):
    k = eff.kind
    if k == "untap_target":
        if target is not None:
            target.tapped = False
            game.log(f"untaps {target.card.name}", p)
        return
    if k == "fight_mark":
        return
    if k == "bounce_own":
        src = item.source if item is not None else None
        if target is not None and target is not src and target in target.controller.battlefield:
            game.log(f"{target.card.name} returns to hand", p)
            game.leave_battlefield(target, "hand")
        return
    at = _mark_index(item.effects, len(item.targets), eff) if item is not None and item.effects else 0
    mine = item.targets[at] if item is not None and len(item.targets) > at else None
    if mine is not None and item.effects and item.effects[0] is eff:
        mine = None     # a lone "it fights target creature": targets[0] is this effect's own target, not the fighter (#319)
    if mine is None and item is not None:
        mine = item.source          # "When ~ enters, it deals damage equal to its power to ..."
    if mine is None or target is None:
        return
    if mine not in mine.controller.battlefield or target not in target.controller.battlefield:
        return
    game.log(f"{mine.card.name} {'fights' if k == 'fight' else 'strikes'} {target.card.name}", p)
    dmg_to_target, dmg_back = mine.power, target.power
    excess = (eff.data or {}).get("excess")
    if k == "bite" and target.is_creature and (excess == "controller" or excess == "trample" and mine.has("trample")):
        from .excess_damage import split    # "excess damage is dealt to that creature's controller instead" (#560)
        dmg_to_target, spill = split(target, max(0, dmg_to_target), mine)
        owner = target.controller
        game.deal_damage(target, dmg_to_target, by=p, cause=f"{mine.card.name}: {k}", source=mine)
        game.deal_damage(owner, spill, by=p, cause=f"{mine.card.name}: {k}", source=mine)
    else:
        game.deal_damage(target, dmg_to_target, by=p, cause=f"{mine.card.name}: {k}", source=mine)
    if k == "fight":
        game.deal_damage(mine, dmg_back, by=target.controller, cause=f"{target.card.name}: fight", source=target)
