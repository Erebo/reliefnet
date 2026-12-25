"""
ReliefNet — The one definition of report severity.

Every reader works to this: the LLM is given DEFINITION, the keyword rules
and the learned model each find the facts and call `decide_severity`.
"""

from typing import Collection

DEFINITION = (
    "CRITICAL when people are trapped, ask for a boat or rescue, or lives are in danger; otherwise "
    "SEVERE when they need two or more of food, water, medicine and shelter, or people are ill; "
    "MODERATE when they need one of these or there is flooding; LOW when no harm or need is stated."
)


def decide_severity(
    needs: Collection[str], trapped: bool = False, danger: bool = False, ill: bool = False, harm: bool = False
) -> str:
    """`harm` is flooding, or people said to be affected, without a stated need."""
    if trapped or danger or "Boat Rescue" in needs:
        return "CRITICAL"
    if ill or len(needs) >= 2:
        return "SEVERE"
    return "MODERATE" if needs or harm else "LOW"
