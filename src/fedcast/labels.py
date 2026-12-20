"""Human-readable series labels for the dashboard, independent of archive keys."""

# Expand abbreviated registry names without modifying pinned source metadata.
DESCRIPTIONS = {
    "CPIAUCSL": "Consumer price index",
    "CPILFESL": "Core consumer price index",
    "PCEPI": "Consumer spending price index",
    "PCEPILFE": "Core consumer spending price index",
    "PPIFIS": "Producer prices for final demand",
    "ICSA": "Initial unemployment claims",
    "CCSA": "Continuing unemployment claims",
    "PCEC96": "Real consumer spending",
    "GDPC1": "Real gross domestic product",
    "T5YIE": "Five-year breakeven inflation rate",
    "T10YIE": "Ten-year breakeven inflation rate",
    "VIXCLS": "CBOE volatility index",
}


def series_label(state):
    entry = state["registry"]
    code = entry["id"]
    name = DESCRIPTIONS.get(code, entry["name"])
    return f"{name} ({code})"
