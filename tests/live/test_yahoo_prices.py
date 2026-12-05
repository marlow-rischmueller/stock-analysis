"""Optional manager-run smoke test, excluded by the default pytest marker filter."""

from datetime import UTC, datetime, timedelta

import pytest

from research.providers.yahoo import YahooPriceSource


@pytest.mark.live
def test_msft_five_days(tmp_path):
    source = YahooPriceSource(cache_dir=tmp_path / "yahoo-cache")
    today = datetime.now(UTC).date()
    response = source.history("MSFT", today - timedelta(days=5), today)
    assert b"Close" in response.body
    assert response.library_version == "1.8.0"
    assert response.metadata.get("currency") == "USD"
