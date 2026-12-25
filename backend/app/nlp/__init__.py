"""ReliefNet learned SMS NLU package.

Provides lazy, in-process inference over the fine-tuned BanglishBERT model.
The model is loaded on first use and kept in a process-wide singleton; if the
artifacts are unavailable the caller falls back to the regex parser.
"""

from backend.app.nlp.inference import (
    NLUUnavailableError,
    SmsNluEngine,
    get_engine,
)

__all__ = [
    "NLUUnavailableError",
    "SmsNluEngine",
    "get_engine",
]
