"""Every reader follows the one severity definition."""

import pytest

from backend.app.services.llm_service import PROMPTS
from backend.app.core.severity import DEFINITION
from backend.app.sms.parser import parse_sms_report


@pytest.mark.parametrize("message, level", [
    ("Sonagazi e 20 poribar panibondi", "CRITICAL"),
    ("boat lagbe", "CRITICAL"),
    ("amader bachan", "CRITICAL"),
    ("khabar ar oshudh lagbe", "SEVERE"),
    ("শিশুরা ডায়রিয়া আক্রান্ত", "SEVERE"),
    ("urgent, khabar lagbe", "MODERATE"),
    ("ছাগলনাইয়া মহামায়া ইউনিয়নে পানি বাড়ছে।", "MODERATE"),
    ("help", "LOW"),
    ("brishti onek", "LOW"),
])
def test_keyword_rules(message, level):
    assert parse_sms_report("", message)["severity"] == level


def test_the_llm_is_given_the_same_definition():
    assert DEFINITION in PROMPTS["read"]
