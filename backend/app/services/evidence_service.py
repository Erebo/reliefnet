"""
ReliefNet — Which saved details have something behind them.

A report's saved record can hold details its message never states: samples,
web-form entries, parser mistakes. A detail counts as backed when the message
states it or a staff member entered or confirmed it. Only backed details may
influence the ranking; the rest are shown as unconfirmed.
"""

from types import SimpleNamespace
from typing import Any, Dict, Iterable, List, Set

from backend.app.models.enums import SeverityLevel
from backend.app.models.report import CommunityReport
from backend.app.sms.parser import PEOPLE_PER_HOUSEHOLD, parse_sms_report

# Which report columns each confirmable detail covers.
DETAIL_FIELDS = {
    "location": ("upazila", "district"),
    "needs": ("need_type",),
    "severity": ("severity",),
    "people": ("households_affected", "people_affected"),
    "trapped": ("is_trapped",),
}
_NEED_ALIASES = {
    "drinking water": "water", "clean water": "water", "rescue boat": "boat rescue", "boat": "boat rescue",
    "medical": "medicine",
}


def confirmed(report: CommunityReport) -> Set[str]:
    return set(filter(None, (report.confirmed_fields or "").split(",")))


def confirm(report: CommunityReport, fields: Iterable[str]) -> None:
    """Mark the details covering these columns as confirmed; a cleared detail is unmarked."""
    fields, marks = set(fields), confirmed(report)
    for detail, columns in DETAIL_FIELDS.items():
        if fields & set(columns):
            if any(getattr(report, c) for c in columns):
                marks.add(detail)
            else:
                marks.discard(detail)
    report.confirmed_fields = ",".join(sorted(marks)) or None


def _need(name: str) -> str:
    name = name.strip().lower()
    return _NEED_ALIASES.get(name, name)


def reading_from_rules(message: str) -> Dict[str, Any]:
    """The keyword rules' result, in the shape of a saved LLM reading."""
    parsed = parse_sms_report("", message)
    return {
        "needs": [{"need": n} for n in parsed["need_types"]],
        "severity": parsed["severity"],
        "households": parsed["households_affected"],
        "people": parsed["people_affected"],
        "trapped": parsed["is_trapped"],
    }


def _count_is_backed(report: CommunityReport, reading: Dict[str, Any]) -> bool:
    if "people" in confirmed(report):
        return True
    return bool(
        (reading["households"] and reading["households"] == report.households_affected)
        or (reading["people"] and reading["people"] == report.people_affected)
    )


def unconfirmed_details(report: CommunityReport, reading: Dict[str, Any]) -> Dict[str, str]:
    """Saved details that neither the message nor staff back up, as text to show."""
    marks, found = confirmed(report), {}
    if (report.households_affected or report.people_affected) and not _count_is_backed(report, reading):
        found["people"] = ", ".join(filter(None, [
            report.households_affected and f"{report.households_affected} households",
            report.people_affected and f"{report.people_affected} people",
        ]))
    if report.need_type and "needs" not in marks:
        stated = {_need(n["need"]) for n in reading["needs"]}
        extra = [n.strip() for n in report.need_type.split(",") if n.strip() and _need(n) not in stated]
        if extra:
            found["needs"] = "needs " + ", ".join(extra)
    if report.is_trapped and "trapped" not in marks and not reading["trapped"]:
        found["trapped"] = "people trapped"
    return found


def confirmed_record(report: CommunityReport) -> Dict[str, Any]:
    """Only the saved details staff stand behind."""
    marks, record = confirmed(report), {}
    if "location" in marks:
        record.update(upazila=report.upazila, district=report.district)
    if "needs" in marks:
        record["needs"] = report.need_type
    if "severity" in marks:
        record["severity"] = report.severity.value
    if "people" in marks:
        record.update(households=report.households_affected, people=report.people_affected)
    if "trapped" in marks:
        record["trapped"] = bool(report.is_trapped)
    return record


def backed_view(report: CommunityReport, reading: Dict[str, Any]) -> SimpleNamespace:
    """The report as the scoring formula should see it: message plus confirmed details."""
    marks = confirmed(report)
    households, people = reading["households"], reading["people"]
    needs: List[str] = [n["need"] for n in reading["needs"]]
    return SimpleNamespace(
        id=report.id,
        status=report.status,
        upazila=report.upazila,
        district=report.district,
        location_confidence=report.location_confidence,
        severity=report.severity if "severity" in marks else SeverityLevel(reading["severity"]),
        is_trapped=report.is_trapped if "trapped" in marks else reading["trapped"],
        need_type=report.need_type if "needs" in marks else ", ".join(needs),
        people_affected=report.people_affected if "people" in marks
        else people or (households or 0) * PEOPLE_PER_HOUSEHOLD,
    )


def _need_set(needs: Any) -> Set[str]:
    return {_need(n) for n in (needs or "").split(",") if n.strip()}


def compare(report: CommunityReport, analysis: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Set the saved record against what was read from the message.

    `matches` says, per detail, whether the two agree. `issues` describes the
    ones a person still has to settle: they disagree and staff have not
    confirmed the saved value.
    """
    x, missing = analysis["extracted"], analysis["missing_fields"]
    saved_needs, read_needs = _need_set(report.need_type), _need_set(x["need_type"])
    matches = {
        "location": (report.upazila, report.district) == (x["upazila"], x["district"]),
        "needs": saved_needs == read_needs,
        "severity": report.severity.value == x["severity"],
        "people": (report.households_affected, report.people_affected)
        == (x["households_affected"], x["people_affected"]),
    }
    saved = {
        "location": report.upazila or report.district,
        "needs": report.need_type,
        "severity": report.severity.value,
        "people": report.households_affected or report.people_affected,
    }
    names = {"location": "location", "needs": "needs", "people": "headcount"}
    marks, issues = confirmed(report), {}
    for detail, same in matches.items():
        if same or detail in marks:
            continue
        if detail == "severity":
            issues[detail] = f"severity saved as {report.severity.value.lower()}, reads as {x['severity'].lower()}"
        elif detail in missing:
            if saved[detail]:
                issues[detail] = f"{names[detail]} not in the message"
        elif not saved[detail]:
            issues[detail] = f"{names[detail]} in the message but not saved"
        else:
            issues[detail] = f"{names[detail]} differ{'' if detail == 'needs' else 's'} from the message"
    return {"matches": matches, "issues": issues}
