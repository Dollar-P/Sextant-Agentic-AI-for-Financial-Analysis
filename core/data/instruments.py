"""Verified instrument context for cases where listing and economic exposure differ."""

PAM_FILING = "https://www.sec.gov/Archives/edgar/data/1469395/000129281426002185/pamform20f_2025.htm"

CONTEXT = {
    "PAM": {"issuer": "Pampa Energía", "country": "Argentina", "sector": "Energy and utilities",
            "listing": "NYSE ADS", "quote_currency": "USD", "shares_per_ads": 25,
            "reporting_currency": "USD", "source": PAM_FILING, "published_after": "2026-04-10"},
}
