"""replytriage: sort replies to outreach email into buckets and keep an opt-out list."""
from .classify import CATEGORIES, Result, bounced_address, classify, strip_quoted
from .suppress import SuppressionList

__all__ = ["CATEGORIES", "Result", "bounced_address", "classify", "strip_quoted", "SuppressionList"]
__version__ = "0.1.0"
