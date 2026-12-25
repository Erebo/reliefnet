"""
ReliefNet NLP — Canonical Location Gazetteer.

Builds the ground-truth location inventory for the Banglish/Bangla SMS NLU
dataset from ReliefNet's own project assets:

  * data/boundaries/bangladesh_admin.json   (8 divisions / 8 districts / 10 upazilas / 6 unions)
  * data/institutions/bangladesh_institutions.json (43 BANBEIS / OSM anchors)

Every surface form (alias) recorded here is traceable to one of those two
source files, or is a documented romanisation variant of a name that appears
in them.  The generator in scripts/nlp/build_dataset.py draws exclusively
from this module so that every label in the dataset resolves back to a
canonical administrative record.

Alias provenance is tracked per-alias so the dataset card can report how
much of the vocabulary is canonical vs. synthesised.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
ADMIN_FILE = REPO_ROOT / "data" / "boundaries" / "bangladesh_admin.json"
INSTITUTION_FILE = REPO_ROOT / "data" / "institutions" / "bangladesh_institutions.json"

# ---------------------------------------------------------------------------
# Romanisation helpers
# ---------------------------------------------------------------------------

# Common Bangla->Roman transliteration irregularities observed in real SMS
# traffic.  Applied to the canonical Latin name to produce extra surface forms.
_TRANSLIT_VARIANTS: Dict[str, List[str]] = {
    "a": ["a"],
    "b": ["b"],
    "c": ["c"],
    "d": ["d"],
    "e": ["e"],
    "f": ["f"],
    "g": ["g"],
    "h": ["h"],
    "i": ["i"],
    "j": ["j"],
    "k": ["k"],
    "l": ["l"],
    "m": ["m"],
    "n": ["n"],
    "o": ["o"],
    "p": ["p"],
    "q": ["q"],
    "r": ["r"],
    "s": ["s"],
    "t": ["t"],
    "u": ["u"],
    "v": ["v", "b"],   # v <-> b is the classic Banglish orthographic swap
    "w": ["w"],
    "x": ["x"],
    "y": ["y"],
    "z": ["z"],
}

# Names where the "official" Latin spelling is rare in SMS traffic and a
# distinct colloquial form dominates.  These are added on top of the
# mechanically generated variants.
_HANDBOOK_ALIASES: Dict[str, List[str]] = {
    "Sonagazi": ["sonagazi", "sonagaji", "sunagazi", "sonagaj", "sona gazi", "sonagazi upazila"],
    "Feni Sadar": ["feni sadar", "feni sdar", "feni town", "feni city", "feni upazila", "feni"],
    "Chhagalnaiya": ["chhagalnaiya", "chagalnaiya", "chagal naiya", "chhagal naiya", "chagalnaya"],
    "Parshuram": ["parshuram", "parashuram", "parshuraam", "parshuram upazila"],
    "Fulgazi": ["fulgazi", "phulgazi", "fulgaji", "phul gazi"],
    "Daganbhuiyan": ["daganbhuiyan", "daganbhuiya", "dagan bhuian", "daganbhuiyan upazila"],
    "Companiganj": ["companiganj", "companiganj", "companyganj", "komaniganj", "companiganj upazila"],
    "Senbagh": ["senbagh", "senbag", "senbag h", "senbagh upazila"],
    "Begumganj": ["begumganj", "begum ganj", "begumganj upazila"],
    "Chauddagram": ["chauddagram", "chaudogram", "chaud dagram", "chowdagram"],
    "Sonagazi Sadar": ["sonagazi sadar", "sonagazi sdar", "sonagazi sdor"],
    "Char Chandia": ["char chandia", "char chandia", "chor chandia", "char chandiya"],
    "Char Majlishpur": ["char majlishpur", "char mollishpur", "chor majlishpur"],
    "Char Dorbesh": ["char dorbesh", "char dorbes", "chor dorbesh", "char darbesh"],
    "Motobi": ["motobi", "moytobi", "motobi union"],
    "Mangalkandi": ["mangalkandi", "mangal kandi", "mongalkandi", "mangalkandi union"],
    "Feni": ["feni", "feni town", "feni district"],
    "Noakhali": ["noakhali", "noakhali town", "nokhal"],
    "Comilla": ["comilla", "cumilla", "comilla district"],
    "Chittagong": ["chittagong", "ctg", "chattogram", "chittagong city"],
    "Sylhet": ["sylhet", "sylhet town", "sylhet city"],
    "Sunamganj": ["sunamganj", "sunamgong", "sunamganj district"],
    "Dhaka": ["dhaka", "dhaka city", "dhaaka"],
    "Kurigram": ["kurigram", "kuri gram", "kurigram district"],
    "Basurhat Pourashava": ["basurhat", "bosurhat"],
}

# Bangla-script aliases that cannot be derived from the Latin name.
# Each must correspond to a name present in the source JSON (bangla_name)
# or a common transliteration of it.
_BANJA_ALIASES: Dict[str, List[str]] = {
    "Sonagazi": ["সোনাগাজী", "সোনাগাজি", "সোনাগাজী উপজেলা"],
    "Feni Sadar": ["ফেনী সদর", "ফেনী", "ফেনি", "ফেনী উপজেলা"],
    "Chhagalnaiya": ["ছাগলনাইয়া", "ছাগলনাইয়া", "ছাগলনাইয়া উপজেলা"],
    "Parshuram": ["পরশুরাম", "পরশুরাম উপজেলা"],
    "Fulgazi": ["ফুলগাজী", "ফুলগাজি", "ফুলগাজী উপজেলা"],
    "Daganbhuiyan": ["দাগনভূঞা", "দাগনভুঁইয়া", "দাগনভূঞা উপজেলা"],
    "Companiganj": ["কোম্পানীগঞ্জ", "কোম্পানিগঞ্জ", "কোম্পানীগঞ্জ উপজেলা"],
    "Senbagh": ["সেনবাগ", "সেনবাগ উপজেলা"],
    "Begumganj": ["বেগমগঞ্জ", "বেগমগঞ্জ উপজেলা"],
    "Chauddagram": ["চৌদ্দগ্রাম", "চৌদ্দগ্রাম উপজেলা"],
    "Sonagazi Sadar": ["সোনাগাজী সদর"],
    "Char Chandia": ["চর চান্দিয়া", "চর চান্দিয়া"],
    "Char Majlishpur": ["চর মজলিশপুর"],
    "Char Dorbesh": ["চর দরবেশ", "চর দরবেশ"],
    "Motobi": ["মতিবী", "মতিবি"],
    "Mangalkandi": ["মঙ্গলকান্দি", "মঙ্গলকান্দি"],
    "Feni": ["ফেনী"],
    "Noakhali": ["নোয়াখালী", "নোয়াখালি"],
    "Comilla": ["কুমিল্লা", "কুমিলা"],
    "Chittagong": ["চট্টগ্রাম", "চট্টগ্রাম"],
    "Sylhet": ["সিলেট"],
    "Sunamganj": ["সুনামগঞ্জ"],
    "Dhaka": ["ঢাকা"],
    "Kurigram": ["কুড়িগ্রাম"],
    "Musapur": ["মুছাপুর", "মুসাপুর"],
    "Basurhat Pourashava": ["বসুরহাট", "বসুরহাট পৌরসভা"],
    "Munshirhat": ["মুন্সীরহাট", "মুন্সিরহাট"],
    "Char Elahi": ["চর এলাহী", "চর এলাহি"],
    "Bholaganj": ["ভোলাগঞ্জ"],
    "Nijpat": ["নিজপাট"],
}

# Geo suffixes used when a citizen names their area.
_GEO_SUFFIXES_EN = [
    "upazila", "upazila", "thana", "police station", "ps", "union",
    "pourashava", "municipality", "district", "bazar", "market",
    "school", "college", "hat", "bus stand", "railway station", "ghat",
]

_GEO_SUFFIXES_BN = [
    "উপজেলা", "থানা", "ইউনিয়ন", "পৌরসভা", "জেলা", "বাজার", "হাট", "স্কুল", "কলেজ",
]


def _strip_suffix(word: str, suffixes: List[str]) -> str:
    """Remove a trailing geo-suffix from a word if present."""
    low = word.lower()
    for suf in sorted(suffixes, key=len, reverse=True):
        if low.endswith(" " + suf) and len(word) > len(suf) + 2:
            return word[: -(len(suf) + 1)].strip()
    return word


@dataclass
class LocationRecord:
    """A canonical administrative location with its surface forms."""

    canonical: str                  # canonical Latin name, e.g. "Sonagazi"
    level: str                      # division | district | upazila | union | landmark
    division: Optional[str] = None
    district: Optional[str] = None
    upazila: Optional[str] = None
    union: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    pcode: Optional[str] = None
    population_est: Optional[int] = None
    aliases: List[str] = field(default_factory=list)
    alias_provenance: Dict[str, str] = field(default_factory=dict)
    # For landmark records: the institution they refer to.
    institution_name: Optional[str] = None
    institution_type: Optional[str] = None

    @property
    def context_label(self) -> str:
        """Human-readable label used in dataset annotations."""
        if self.level == "union":
            return f"{self.union}, {self.upazila}"
        if self.level == "upazila":
            return f"{self.upazila}, {self.district}"
        if self.level == "district":
            return f"{self.district}, {self.division}"
        if self.level == "division":
            return str(self.division)
        if self.level == "landmark":
            return f"{self.institution_name}, {self.union or self.upazila}"
        return self.canonical

    def add_alias(self, alias: str, provenance: str) -> None:
        alias = alias.strip()
        if len(alias) < 3:
            return
        if alias.lower() in {a.lower() for a in self.aliases}:
            return
        self.aliases.append(alias)
        self.alias_provenance[alias] = provenance


def _normalise(text: str) -> str:
    """Unicode NFKD-fold and collapse whitespace; keeps Bangla intact."""
    text = unicodedata.normalize("NFKC", text)
    text = re_sub_ws(text)
    return text


def re_sub_ws(text: str) -> str:
    return " ".join(text.split())


def _variants_from_latin(name: str) -> List[str]:
    """
    Mechanically derive romanisation variants from a canonical Latin name.

    Handles the phonetic substitutions that dominate real Banglish typing:
    v/b, ph/f, sh/s, ch/c, jh/j and vowel-length drift.
    """
    out: List[str] = []
    lowered = name.lower()

    def swap(ch: str) -> str:
        if ch == "v":
            return "b"
        if ch == "b":
            return "v"
        if ch == "f":
            return "ph"
        if ch == "p":
            return "f"
        if ch == "s":
            return "sh"
        if ch == "j":
            return "jh"
        return ch

    out.append(lowered)
    out.append(lowered.replace("v", "b").replace("b", "v"))
    out.append(lowered.replace("ch", "c"))
    out.append(lowered.replace("kh", "k").replace("gh", "g"))
    out.append(lowered.replace("y", "i"))

    # Space-separated variants: "sonagazi" -> "sona gazi"
    parts = lowered.split()
    if len(parts) > 1:
        out.append(" ".join(parts))
        out.append("".join(parts))

    # Collapse internal double letters: "chhagalnaiya" -> "chagalnaiya"
    collapsed = []
    for ch in lowered:
        if collapsed and collapsed[-1] == ch:
            continue
        collapsed.append(ch)
    out.append("".join(collapsed))

    # Drop the trailing "ee" / "i" elongation: "chhagalnaiya" -> "chhagalnaiy"
    if lowered.endswith("ee"):
        out.append(lowered[:-2])
    if lowered.endswith("i") and len(lowered) > 5:
        out.append(lowered[:-1])

    # "Sadar" -> "Sdar" (very common SMS typo)
    if lowered.endswith("sadar"):
        out.append(lowered[: -len("sadar")] + "sdar")
        out.append(lowered[: -len("sadar")] + "sdor")

    seen: List[str] = []
    for item in out:
        item = item.strip()
        if item and item not in seen:
            seen.append(item)
    return seen


def _load_admin() -> Tuple[List[dict], List[dict], List[dict], List[dict]]:
    with open(ADMIN_FILE, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return (
        data.get("divisions", []),
        data.get("districts", []),
        data.get("upazilas", []),
        data.get("unions", []),
    )


def _load_institutions() -> List[dict]:
    with open(INSTITUTION_FILE, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data if isinstance(data, list) else data.get("institutions", [])


def build_gazetteer() -> List[LocationRecord]:
    """
    Build the full location gazetteer.

    Order matters: the result is later indexed by level so the resolver can
    prefer the most specific match (union > upazila > district > division).
    """
    divisions, districts, upazilas, unions = _load_admin()
    records: List[LocationRecord] = []

    # --- Administrative areas -------------------------------------------------
    for div in divisions:
        rec = LocationRecord(
            canonical=div["name"],
            level="division",
            division=div["name"],
            lat=div.get("center_lat"),
            lon=div.get("center_lon"),
            pcode=div.get("pcode"),
            population_est=div.get("population_est"),
        )
        rec.add_alias(div["name"], "canonical:data/boundaries")
        rec.add_alias(div.get("bangla_name", ""), "canonical:data/boundaries")
        for v in _variants_from_latin(div["name"]):
            rec.add_alias(v, "mechanical:variant")
        for a in _HANDBOOK_ALIASES.get(div["name"], []):
            rec.add_alias(a, "handbook:colloquial")
        for a in _BANJA_ALIASES.get(div["name"], []):
            rec.add_alias(a, "handbook:bangla")
        records.append(rec)

    for dist in districts:
        rec = LocationRecord(
            canonical=dist["name"],
            level="district",
            division=dist.get("division"),
            district=dist["name"],
            lat=dist.get("center_lat"),
            lon=dist.get("center_lon"),
            pcode=dist.get("pcode"),
            population_est=dist.get("population_est"),
        )
        rec.add_alias(dist["name"], "canonical:data/boundaries")
        rec.add_alias(dist.get("bangla_name", ""), "canonical:data/boundaries")
        for v in _variants_from_latin(dist["name"]):
            rec.add_alias(v, "mechanical:variant")
        for a in _HANDBOOK_ALIASES.get(dist["name"], []):
            rec.add_alias(a, "handbook:colloquial")
        for a in _BANJA_ALIASES.get(dist["name"], []):
            rec.add_alias(a, "handbook:bangla")
        records.append(rec)

    for upz in upazilas:
        rec = LocationRecord(
            canonical=upz["name"],
            level="upazila",
            division=upz.get("division"),
            district=upz.get("district"),
            upazila=upz["name"],
            lat=upz.get("center_lat"),
            lon=upz.get("center_lon"),
            pcode=upz.get("pcode"),
            population_est=upz.get("population_est"),
        )
        rec.add_alias(upz["name"], "canonical:data/boundaries")
        rec.add_alias(upz.get("bangla_name", ""), "canonical:data/boundaries")
        for v in _variants_from_latin(upz["name"]):
            rec.add_alias(v, "mechanical:variant")
        for a in _HANDBOOK_ALIASES.get(upz["name"], []):
            rec.add_alias(a, "handbook:colloquial")
        for a in _BANJA_ALIASES.get(upz["name"], []):
            rec.add_alias(a, "handbook:bangla")
        records.append(rec)

    for uni in unions:
        rec = LocationRecord(
            canonical=uni["name"],
            level="union",
            division=None,
            district=uni.get("district"),
            upazila=uni.get("upazila"),
            union=uni["name"],
            lat=uni.get("center_lat"),
            lon=uni.get("center_lon"),
        )
        rec.add_alias(uni["name"], "canonical:data/boundaries")
        rec.add_alias(uni.get("bangla_name", ""), "canonical:data/boundaries")
        for v in _variants_from_latin(uni["name"]):
            rec.add_alias(v, "mechanical:variant")
        for a in _HANDBOOK_ALIASES.get(uni["name"], []):
            rec.add_alias(a, "handbook:colloquial")
        for a in _BANJA_ALIASES.get(uni["name"], []):
            rec.add_alias(a, "handbook:bangla")
        records.append(rec)

    # --- Landmarks (institutions) --------------------------------------------
    # These enable relative references like "school er front", "college er
    # pase" to be resolved back to an administrative area.
    for inst in _load_institutions():
        name = (inst.get("name") or "").strip()
        if not name:
            continue
        rec = LocationRecord(
            canonical=name,
            level="landmark",
            district=inst.get("district"),
            upazila=inst.get("upazila"),
            union=inst.get("union"),
            lat=inst.get("latitude"),
            lon=inst.get("longitude"),
            institution_name=name,
            institution_type=inst.get("type"),
        )
        rec.add_alias(name, "canonical:data/institutions")
        if inst.get("bangla_name"):
            rec.add_alias(inst["bangla_name"], "canonical:data/institutions")
        records.append(rec)

    return records


def enrich_with_institution_derived_areas(records: List[LocationRecord]) -> List[LocationRecord]:
    """
    Institutions reference upazilas/unions that are absent from
    bangladesh_admin.json (e.g. Subarnachar, Gowainghat, Jaintapur, Musapur,
    Char Elahi, Basurhat, Alirgaon, Bholaganj, Nijpat, Kabirhat, Munshirhat,
    Feni Pourashava, and several * Sadar unions).

    These are legitimate ground truth — they come from the BANBEIS/OSM
    institution file — so we promote them into first-class upazila/union
    records rather than losing that coverage.
    """
    existing_upz = {r.canonical for r in records if r.level == "upazila"}
    existing_union = {r.canonical for r in records if r.level == "union"}

    insts = _load_institutions()
    for inst in insts:
        upz = (inst.get("upazila") or "").strip()
        uni = (inst.get("union") or "").strip()
        dist = (inst.get("district") or "").strip()

        if upz and upz not in existing_upz:
            existing_upz.add(upz)
            rec = LocationRecord(
                canonical=upz,
                level="upazila",
                district=dist or None,
                upazila=upz,
                lat=inst.get("latitude"),
                lon=inst.get("longitude"),
            )
            rec.add_alias(upz, "derived:data/institutions")
            for v in _variants_from_latin(upz):
                rec.add_alias(v, "mechanical:variant")
            for a in _HANDBOOK_ALIASES.get(upz, []):
                rec.add_alias(a, "handbook:colloquial")
            for a in _BANJA_ALIASES.get(upz, []):
                rec.add_alias(a, "handbook:bangla")
            records.append(rec)

        if uni and uni not in existing_union:
            existing_union.add(uni)
            rec = LocationRecord(
                canonical=uni,
                level="union",
                district=dist or None,
                upazila=upz or None,
                union=uni,
                lat=inst.get("latitude"),
                lon=inst.get("longitude"),
            )
            rec.add_alias(uni, "derived:data/institutions")
            for v in _variants_from_latin(uni):
                rec.add_alias(v, "mechanical:variant")
            for a in _HANDBOOK_ALIASES.get(uni, []):
                rec.add_alias(a, "handbook:colloquial")
            for a in _BANJA_ALIASES.get(uni, []):
                rec.add_alias(a, "handbook:bangla")
            records.append(rec)

    return records


def get_gazetteer() -> List[LocationRecord]:
    """Public entry point: the full, enriched gazetteer."""
    records = build_gazetteer()
    records = enrich_with_institution_derived_areas(records)
    return records


if __name__ == "__main__":
    gaz = get_gazetteer()
    by_level: Dict[str, int] = {}
    for r in gaz:
        by_level[r.level] = by_level.get(r.level, 0) + 1
    print(f"total records: {len(gaz)}")
    for level, count in sorted(by_level.items()):
        print(f"  {level:<10} {count}")
    total_aliases = sum(len(r.aliases) for r in gaz)
    print(f"total aliases: {total_aliases}")
