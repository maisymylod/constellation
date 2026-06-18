from constellation.config import GenConfig
from constellation.produce import _records
from constellation.schema import CHANNEL_NAMES


def test_records_shape_and_keys():
    cfg = GenConfig(n_satellites=5, duration_s=20)
    recs = list(_records(cfg))
    assert len(recs) == cfg.total_records == 5 * 20
    sample = recs[0]
    assert "ts" in sample and "sat_id" in sample
    for ch in CHANNEL_NAMES:
        assert ch in sample
    assert sample["is_anomaly"] in (0, 1)
    assert isinstance(sample["ts"], str)  # ISO-8601 for JSON transport
