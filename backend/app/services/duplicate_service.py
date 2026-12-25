"""
ReliefNet — Cross-Report Duplicate & Similarity Detection.

During a flood, the same incident is often reported many times: one family
calls, then a neighbour, then a local volunteer posts the same coordinates.
Every duplicate is a wasted dispatch slot, and — worse — a sector can be
counted as needing far more aid than it does.

Detection works on four independent signals, combined into a single
similarity score:

  1. **Spatial** — how close two reports are on the ground.  Two reports
     within ~300 m are almost certainly the same incident.
  2. **Textual** — token overlap on the report body, after stripping
     Bangla/English stopwords.  Catches the same event described in
     different words.
  3. **Place name** — whether both reports name the same locality, union
     or upazila.  This carries the judgement when a phone report has no
     coordinates at all.
  4. **Temporal** — how close together the reports arrived.  A report from
     six hours later about the same place may be an escalation rather than a
     duplicate, so time *reduces* similarity rather than adding to it.

The combined score is deliberately conservative: a high score means "treat
these as the same incident and confirm before dispatching twice".
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy.orm import Session

from backend.app.models.enums import ReportStatus
from backend.app.models.report import CommunityReport


# Distance in metres at which two reports are considered the same place.
SAME_PLACE_METERS = 300.0

# Weights for the combined similarity score.
WEIGHT_SPATIAL = 0.42
WEIGHT_TEXT = 0.28
WEIGHT_TEMPORAL = 0.10
WEIGHT_PLACE = 0.20
# When coordinates already agree, the named place only corroborates.
WEIGHT_PLACE_WHEN_SPATIAL = 0.10

# Score at or above which two reports are flagged as duplicates.
DUPLICATE_THRESHOLD = 0.72

# Reports further apart in time than this are unlikely to be duplicates.
TEMPORAL_WINDOW_HOURS = 6.0

# Earth radius in metres, for the haversine distance.
EARTH_RADIUS_M = 6_371_000.0

STOPWORDS: Set[str] = {
    # English
    "a", "an", "the", "and", "or", "but", "is", "are", "was", "were", "be",
    "been", "being", "have", "has", "had", "do", "does", "did", "will",
    "would", "can", "could", "should", "there", "here", "it", "its", "this",
    "that", "these", "those", "they", "them", "their", "we", "us", "our",
    "i", "my", "me", "he", "she", "his", "her", "you", "your", "to", "of",
    "in", "on", "at", "for", "with", "from", "by", "about", "into", "over",
    "after", "before", "now", "not", "no", "please", "need", "needed",
    "help", "us", "water", "flood", "flooded",
    # Bangla
    "এবং", "ও", "কি", "আছে", "নেই", "আমরা", "আপনার", "দরকার", "সাহায্য",
    "পানি", "বন্যা", "এখন", "জরুরি", "বাড়ি", "পরিবার",
}

TOKEN_RE = re.compile(r"[\u0980-\u09FF]+|[A-Za-z]+")


@dataclass
class DuplicatePair:
    """Two reports judged to describe the same incident."""

    report_a_id: int
    report_b_id: int
    score: float
    is_duplicate: bool
    reason: str
    distance_meters: Optional[float] = None
    shared_terms: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "report_a_id": self.report_a_id,
            "report_b_id": self.report_b_id,
            "score": round(self.score, 3),
            "is_duplicate": self.is_duplicate,
            "reason": self.reason,
            "distance_meters": (
                round(self.distance_meters, 1)
                if self.distance_meters is not None
                else None
            ),
            "shared_terms": self.shared_terms,
        }


@dataclass
class DuplicateGroup:
    """A cluster of reports that all appear to describe one incident."""

    cluster_id: int
    report_ids: List[int]
    max_score: float
    representative_report_id: int
    reason: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "cluster_id": self.cluster_id,
            "report_ids": self.report_ids,
            "max_score": round(self.max_score, 3),
            "representative_report_id": self.representative_report_id,
            "reason": self.reason,
        }


def haversine_meters(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Great-circle distance between two coordinates, in metres."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def tokenize(text: Optional[str]) -> Set[str]:
    """Split free text into comparable tokens, dropping stopwords."""
    if not text:
        return set()
    tokens = {t.lower() for t in TOKEN_RE.findall(text)}
    return {t for t in tokens if t not in STOPWORDS and len(t) > 1}


def jaccard(a: Set[str], b: Set[str]) -> float:
    """Jaccard similarity between two token sets."""
    if not a or not b:
        return 0.0
    intersection = len(a & b)
    if intersection == 0:
        return 0.0
    union = len(a | b)
    return intersection / union


def spatial_similarity(
    a: CommunityReport, b: CommunityReport
) -> Tuple[float, Optional[float]]:
    """
    Score how close two reports are in space.

    Returns (score, distance_in_metres).  When either report lacks
    coordinates the spatial signal is unknown, and the score is 0.0 with a
    None distance — the caller treats that as "no spatial evidence" rather
    than "these are far apart".
    """
    coords_a = (a.latitude, a.longitude)
    coords_b = (b.latitude, b.longitude)
    if None in coords_a or None in coords_b:
        return 0.0, None

    distance = haversine_meters(
        coords_a[0], coords_a[1], coords_b[0], coords_b[1]
    )
    if distance >= SAME_PLACE_METERS:
        return 0.0, distance
    # Linear falloff: identical location scores 1.0, the 300 m edge scores 0.
    return 1.0 - (distance / SAME_PLACE_METERS), distance


def location_name_similarity(
    a: CommunityReport, b: CommunityReport
) -> Tuple[float, List[str]]:
    """
    Compare the named places two reports talk about.

    Coordinates are not always available — a phone report may only name a
    locality.  When two reports name the same upazila and union, that is
    meaningful evidence they describe one incident, so it contributes on its
    own rather than only as a tiebreaker.
    """
    def _norm(value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        cleaned = value.strip().lower()
        return cleaned or None

    loc_a, loc_b = _norm(a.locality_details), _norm(b.locality_details)
    union_a, union_b = _norm(a.union), _norm(b.union)
    upazila_a, upazila_b = _norm(a.upazila), _norm(b.upazila)

    shared: List[str] = []
    specific_match = False

    if loc_a and loc_b and loc_a == loc_b:
        specific_match = True
        shared.append(loc_a)
    if union_a and union_b and union_a == union_b:
        specific_match = True
        if union_a not in shared:
            shared.append(union_a)
    if upazila_a and upazila_b and upazila_a == upazila_b:
        if upazila_a not in shared:
            shared.append(upazila_a)

    if not shared:
        return 0.0, []
    # A shared union or locality is a strong signal; a shared upazila is
    # weaker because an upazila can hold many separate incidents.
    return (1.0 if specific_match else 0.4), sorted(shared)


def temporal_similarity(
    a: CommunityReport, b: CommunityReport
) -> float:
    """
    Score how close two reports are in time.

    A report that arrived hours later about the same place is more likely an
    escalation than a duplicate, so similarity falls off with elapsed time.
    """
    ts_a = a.created_at
    ts_b = b.created_at
    if ts_a is None or ts_b is None:
        return 0.0
    if ts_a.tzinfo is None:
        ts_a = ts_a.replace(tzinfo=timezone.utc)
    if ts_b.tzinfo is None:
        ts_b = ts_b.replace(tzinfo=timezone.utc)
    hours = abs((ts_a - ts_b).total_seconds()) / 3600.0
    if hours >= TEMPORAL_WINDOW_HOURS:
        return 0.0
    return 1.0 - (hours / TEMPORAL_WINDOW_HOURS)


def text_similarity(a: CommunityReport, b: CommunityReport) -> Tuple[float, List[str]]:
    """Token-overlap similarity between two report descriptions."""
    tokens_a = tokenize(a.raw_message)
    tokens_b = tokenize(b.raw_message)
    shared = sorted(tokens_a & tokens_b)
    return jaccard(tokens_a, tokens_b), shared


def compare_reports(
    a: CommunityReport, b: CommunityReport
) -> DuplicatePair:
    """Combine the signals into a single similarity judgement."""
    spatial, distance = spatial_similarity(a, b)
    textual, shared = text_similarity(a, b)
    temporal = temporal_similarity(a, b)
    place, place_terms = location_name_similarity(a, b)

    # Spatial evidence is the strongest, but when coordinates are missing
    # evaluate over the observable text, temporal and named-place signals.
    if spatial > 0:
        score = (
            WEIGHT_SPATIAL * spatial
            + WEIGHT_TEXT * textual
            + WEIGHT_TEMPORAL * temporal
            + WEIGHT_PLACE_WHEN_SPATIAL * place
        )
    elif distance is None and place > 0 and temporal > 0 and textual > 0:
        observed_weight = WEIGHT_TEXT + WEIGHT_TEMPORAL + WEIGHT_PLACE
        score = (
            WEIGHT_TEXT * textual
            + WEIGHT_TEMPORAL * temporal
            + WEIGHT_PLACE * place
        ) / observed_weight
    else:
        score = (
            WEIGHT_SPATIAL * spatial
            + WEIGHT_TEXT * textual
            + WEIGHT_TEMPORAL * temporal
            + WEIGHT_PLACE * place
        )

    # Time acts as a gate, not just a discount.  A report that arrived well
    # outside the duplicate window is an escalation of the same place, not a
    # second sighting of it — even when the coordinates and wording match
    # exactly, which is what a re-sent identical SMS looks like.
    stale = temporal == 0.0
    is_duplicate = score >= DUPLICATE_THRESHOLD and not stale

    reasons = []
    if spatial > 0:
        reasons.append(
            f"{distance:.0f} m apart" if distance is not None else "same area"
        )
    if place_terms:
        reasons.append(f"same named place: {', '.join(place_terms)}")
    if shared:
        reasons.append(f"shared terms: {', '.join(shared[:4])}")
    if temporal > 0:
        reasons.append("arrived within the duplicate window")
    elif stale:
        reasons.append("arrived outside the duplicate window")

    if is_duplicate:
        reason = "Likely the same incident — " + "; ".join(reasons)
    else:
        reason = "Not a duplicate — " + (
            "; ".join(reasons) if reasons else "no shared signals"
        )

    return DuplicatePair(
        report_a_id=a.id,
        report_b_id=b.id,
        score=score,
        is_duplicate=is_duplicate,
        reason=reason,
        distance_meters=distance,
        shared_terms=shared,
    )


def find_duplicates(
    db: Session,
    upazila: Optional[str] = None,
    limit: int = 200,
    threshold: float = DUPLICATE_THRESHOLD,
) -> List[DuplicatePair]:
    """
    Scan open reports for duplicate pairs.

    Only reports that are not yet assigned and not resolved are compared:
    a duplicate of a closed report is a historical note, not something an
    operator needs to act on now.
    """
    query = db.query(CommunityReport).filter(
        CommunityReport.assignment_id.is_(None),
        CommunityReport.status.in_(
            [
                ReportStatus.UNVERIFIED,
                ReportStatus.PENDING_VERIFICATION,
                ReportStatus.VERIFIED,
                ReportStatus.PARTIALLY_VERIFIED,
            ]
        ),
    )
    if upazila:
        query = query.filter(CommunityReport.upazila.ilike(upazila))
    reports = query.order_by(CommunityReport.created_at.desc()).limit(limit).all()

    pairs: List[DuplicatePair] = []
    for i in range(len(reports)):
        for j in range(i + 1, len(reports)):
            pair = compare_reports(reports[i], reports[j])
            is_match = (
                pair.is_duplicate
                if threshold >= DUPLICATE_THRESHOLD
                else (
                    pair.score >= threshold
                    and "outside the duplicate window" not in pair.reason
                )
            )
            if is_match:
                pairs.append(pair)

    pairs.sort(key=lambda p: p.score, reverse=True)
    return pairs


def cluster_duplicates(
    db: Session,
    upazila: Optional[str] = None,
    threshold: float = DUPLICATE_THRESHOLD,
) -> List[DuplicateGroup]:
    """
    Group duplicate pairs into incident clusters.

    Uses single-linkage clustering: if A duplicates B and B duplicates C,
    then A, B and C are one incident.  The earliest report becomes the
    cluster representative, since it is the one a dispatcher would naturally
    keep as the primary record.
    """
    pairs = find_duplicates(db, upazila=upazila, threshold=threshold)
    if not pairs:
        return []

    query = db.query(CommunityReport).filter(
        CommunityReport.assignment_id.is_(None),
        CommunityReport.status.in_(
            [
                ReportStatus.UNVERIFIED,
                ReportStatus.PENDING_VERIFICATION,
                ReportStatus.VERIFIED,
                ReportStatus.PARTIALLY_VERIFIED,
            ]
        ),
    )
    if upazila:
        query = query.filter(CommunityReport.upazila.ilike(upazila))
    reports = {r.id: r for r in query.all()}

    # Union-find over report ids.
    parent: Dict[int, int] = {rid: rid for rid in reports}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    pair_lookup: Dict[Tuple[int, int], DuplicatePair] = {}
    for pair in pairs:
        union(pair.report_a_id, pair.report_b_id)
        key = tuple(sorted((pair.report_a_id, pair.report_b_id)))
        pair_lookup[key] = pair

    clusters: Dict[int, List[int]] = {}
    for rid in reports:
        clusters.setdefault(find(rid), []).append(rid)

    groups: List[DuplicateGroup] = []
    for index, (root, members) in enumerate(sorted(clusters.items()), start=1):
        if len(members) < 2:
            continue
        members_sorted = sorted(
            members,
            key=lambda rid: reports[rid].created_at or datetime.now(timezone.utc),
        )
        representative = members_sorted[0]

        best_pair = None
        for a in members_sorted:
            for b in members_sorted:
                if a >= b:
                    continue
                pair = pair_lookup.get(tuple(sorted((a, b))))
                if pair is None:
                    pair = compare_reports(reports[a], reports[b])
                if best_pair is None or pair.score > best_pair.score:
                    best_pair = pair

        groups.append(
            DuplicateGroup(
                cluster_id=index,
                report_ids=members_sorted,
                max_score=best_pair.score if best_pair else 0.0,
                representative_report_id=representative,
                reason=(
                    best_pair.reason
                    if best_pair
                    else "Grouped as a single incident"
                ),
            )
        )

    groups.sort(key=lambda g: g.max_score, reverse=True)
    return groups
