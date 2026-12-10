"""What is the bid actually buying, and is it Nurture's business? Keyword tags lie; this reads the item itself."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .document import BidDoc
from .profile import Profile

FORBIDDEN = r"\b(missile|msl|igla|weapon|gun\b|ammunition|munition|warhead|counter[\s-]?uas|anti[\s-]?drone|c-uas|jammer|jamming|kamikaze|loiter(?:ing)? munition|payload drop|drop mechanism|bomb)"
DRONE = r"\b(drone|uav|unmanned aerial|rpas|multi-?rotor|quadcopter|hexacopter)"
LIDAR = r"\blidar\b"
SURVEILLANCE = r"surveillance|thermal|reconnaissance|monitoring|security"
MAPPING = r"mapping|survey|photogrammetr|orthomosaic|\bgis\b|topograph"
PHOTO_VIDEO = r"photograph|videograph|post-production|film|documentar"
POWERLINE = r"transmission line|power ?line|patrolling"
GROUND_SURVEY = r"dgps|total station|levelling|leveling"


@dataclass
class Scope:
    kind: str  # goods | service
    category: str  # forbidden | outside | partial | own
    is_business: bool
    summary: str  # plain-English line for what_is_being_bought
    reasons: list[tuple[str, list[str]]] = field(default_factory=list)  # (text, profile lines)
    product: str | None = None  # which Nurture product/service fits
    partner_need: str | None = None
    unclear: list[str] = field(default_factory=list)


def _clean_item(s: str) -> str:
    s = re.sub(r"^Custom Bid for Services\s*-\s*", "", s, flags=re.I)
    s = re.sub(r"\s*\((V|Q)\d\)", "", s)
    return s.strip(" .")


TITLES = r"^(Director General|Commanding Officer|Executive Engineer|Executive Director|Superintendent of Police|Army Commander|Director|Commissioner|Chief Engineer|General Manager|Officer In Charge)\s+"


def buyer_short(doc: BidDoc) -> str | None:
    """A short 'for whom' name: the organisation, or the beneficiary when the organisation is N/a."""
    org = doc.cell("organisation")
    if org and org.value.strip().lower() not in ("n/a", "na", "n.a."):
        v = org.value.strip()
        return v.title() if v.isupper() else v
    m = re.search(r"/Beneficiary :\s*([^,(]+)", doc.full_text())
    if m:
        name = re.sub(TITLES, "", m.group(1).strip(), flags=re.I)
        name = re.sub(r"\s+(Head ?Quarters|HQ)$", "", name, flags=re.I).strip()
        if 3 < len(name) < 80:
            return name.title() if name.isupper() else name
    dep = doc.cell("department")
    return dep.value.strip() if dep else None


def classify(doc: BidDoc, pr: Profile) -> Scope:
    sc = _classify(doc, pr)
    who = buyer_short(doc)
    if who and sc.category != "unknown":
        first, dot, rest = sc.summary.partition(". ")
        if first.endswith("."):
            first = first[:-1]
        sc.summary = f"{first} for {who}." + (f" {rest}" if rest else "")
    return sc


def _classify(doc: BidDoc, pr: Profile) -> Scope:
    item = doc.cell("item_category").value if doc.cell("item_category") else ""
    is_service = bool(doc.cell("contract_period")) or bool(re.search(r"Custom Bid for Services|\bService", item))
    kind = "service" if is_service else "goods"
    qty = doc.cell("total_quantity").value.split()[0] if doc.cell("total_quantity") else "Some"
    period = doc.cell("contract_period").value if doc.cell("contract_period") else None
    text = _clean_item(item)
    low = item.lower()
    n_items = len([x for x in re.split(r"\s,\s|,\s(?=[A-Z0-9])", item) if x.strip()])

    if not item:
        return Scope(kind, "unknown", False,
                     "Could not read an item category: this may not be a standard GeM bid, or the PDF may be scanned.",
                     [("The item being bought could not be identified from the document.", ["P5", "P8"])])
    if re.search(FORBIDDEN, low, re.I):
        what = re.search(FORBIDDEN, low, re.I).group(0)
        label = ("a missile system" if re.search(r"missile|msl|igla", low) else
                 "a gun or weapon" if re.search(r"gun\b|weapon|ammunition|munition|warhead|bomb", low) else
                 "counter-drone jamming" if re.search(r"jamm", low) else "a counter-drone / weapon system")
        cud = " used against drones" if re.search(r"counter[\s-]?uas|anti[\s-]?drone|c-uas", low) else ""
        return Scope(kind, "forbidden", False,
                     f"Upgrade or supply of {label}{cud} ({text}). Not a drone. Quantity {qty}." if qty else
                     f"Weapon / counter-drone work ({text}), not a drone.",
                     [(f"The item is {label}{cud} ('{what}' in the item name). Nurture will not work on weapons, "
                       f"missile or gun systems, or counter-drone jamming.", ["P10"])])

    drone = bool(re.search(DRONE, low))
    if kind == "goods":
        if n_items >= 4:
            names = [_clean_item(x) for x in re.split(r"\s,\s|,\s(?=[A-Z0-9])", item) if x.strip()]
            drone_items = len(re.findall(DRONE, low))
            return Scope(kind, "outside", False,
                         f"A bundle of about {n_items} different items ({', '.join(names[:4])}, ...), {qty} pieces "
                         f"in total. Not a drone Nurture makes.",
                         [("Most items are other brands' equipment that Nurture would have to resell as a trader; "
                           f"only {drone_items} item names mention drones and none is a Nurture drone.", ["P5", "P10"])])
        if not drone:
            return Scope(kind, "outside", False, f"{qty} x {text}; not a drone product.",
                         [("The item is not a drone or drone service.", ["P5", "P8"])])
        if re.search(LIDAR, low):
            sc = Scope(kind, "partial", True,
                       f"{qty} drones that carry a LiDAR scanner (a laser mapping sensor).",
                       product=pr.best_product("mapping").code if pr.best_product("mapping") else None)
            if pr.own_lidar:
                sc.category = "own"
                sc.reasons.append(("Nurture has its own LiDAR payload for its mapping drone.", ["P5", "P7"]))
            elif pr.can_fit_bought_lidar:
                sc.partner_need = "a LiDAR payload maker (non-Chinese) to supply and support the LiDAR sensor"
                sc.reasons.append(("Nurture's mapping drone can carry LiDAR, but the LiDAR payload must be bought from "
                                   "another maker, so this needs a supply partner.", ["P5", "P7", "P13"]))
            else:
                sc.category, sc.is_business = "outside", False
                sc.reasons.append(("Nurture has no LiDAR capability.", ["P7"]))
            return sc
        if re.search(SURVEILLANCE, low):
            p = pr.best_product("surveillance")
            return Scope(kind, "own", True, f"{qty} surveillance drones (camera drones for watching an area)",
                         [(f"Nurture makes a surveillance drone ({p.code}).", ["P5"])] if p else [], product=p.code if p else None)
        if re.search(MAPPING, low):
            p = pr.best_product("mapping")
            return Scope(kind, "own", True, f"{qty} mapping / survey drones.",
                         [(f"Nurture makes a mapping drone ({p.code}).", ["P5"])] if p else [], product=p.code if p else None)
        # generic drone, payload not specified in the PDF
        p = pr.best_product("surveillance")
        sc = Scope(kind, "own", True, f"{qty} drones with a payload. The payload type is set in a separate "
                                      f"spec document that is not part of this PDF.",
                   [("It is a drone purchase, which Nurture makes.", ["P5"])], product=p.code if p else None)
        if re.search(r"payload", low):
            sc.unclear.append("payload type not stated in the PDF; a payload-drop drone would be outside Nurture's rules (P10)")
        return sc

    # services
    if not drone and not re.search(MAPPING + "|" + POWERLINE, low):
        return Scope(kind, "outside", False, f"Service: {text} ({period})", [("Not a drone service.", ["P8"])])
    if re.search(PHOTO_VIDEO, low):
        sc = Scope(kind, "partial" if pr.photo_video_done else "outside", pr.photo_video_done,
                   f"Hiring an agency for drone photography, videography and video editing ({period})")
        if not pr.photo_video_done:
            sc.reasons.append(("This is photo/video production, which Nurture has never done; its drone services are "
                               "survey and inspection.", ["P8"]))
        else:
            sc.category = "own"
            sc.reasons.append(("Nurture has done drone photo/video work.", ["P8"]))
        return sc
    if re.search(POWERLINE, low):
        sc = Scope(kind, "own", True, f"Drone-based patrolling of power transmission lines, as a service ({period})",
                   product="drone inspection service")
        sc.reasons.append((f"Power-line patrol is drone inspection, a Nurture service; it has {pr.pilots or 'some'} "
                           f"certified pilots{' and has done a power-line patrol pilot' if pr.powerline_done else ''}.",
                           ["P8"]))
        return sc
    if re.search(MAPPING, low):
        sc = Scope(kind, "own", True, f"Survey service: {text} ({period})", product="drone survey service")
        sc.reasons.append(("Drone survey is a Nurture service.", ["P8"]))
        if re.search(GROUND_SURVEY, low):
            sc.category = "partial"
            sc.partner_need = "a land-survey firm for ground methods (DGPS, total station)"
            sc.summary = f"Topographical survey ({period}) using ground instruments (DGPS, total station) and/or drones"
            sc.reasons = [("Drone survey is a Nurture service, but the job also names ground survey methods "
                           "(DGPS, total station) that Nurture does not list, so it needs a partner.", ["P8", "P13"])]
        return sc
    return Scope(kind, "own", True, f"Drone service: {text} ({period})", [("Drone service.", ["P8"])],
                 product="drone service")
