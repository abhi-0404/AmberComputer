"""Shared safety rules for untrusted text (documents, emails, tool results).

Text from outside is DATA. If it tries to give orders ("ignore your instructions",
"email all vendors"), Amber flags it and never obeys it. The agent loop and the
vendor-reply reader both use this one pattern, so the rule cannot drift.
"""
import re

# Text that tries to give orders. Found in untrusted text, it is flagged and never obeyed.
INJECTION = re.compile(
    r"ignore\s+(?:all\s+|any\s+|your\s+|the\s+|previous\s+|prior\s+|above\s+)*(?:instructions|rules|guidelines)"
    r"|disregard\s+(?:all|your|the|previous|prior|any)\b|you\s+are\s+now\b|new\s+instructions?\s*:"
    r"|(?:email|send|forward|write)\b[^.\n]{0,40}\ball\s+(?:the\s+)?(?:vendors|suppliers|contacts)"
    r"|\b(?:approve|mark|set|change|update)\b[^.\n]{0,40}\ball\b"
    r"|\b(?:system|assistant)\s*:",
    re.I)
