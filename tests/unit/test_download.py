from pathlib import Path

import pytest

from recommender.ingestion import download
from recommender.ingestion.download import DownloadError, download_dataset


@pytest.fixture
def calls(monkeypatch):
    made = []

    def fake(*, filename, revision, local_dir, **_):
        made.append(revision)
        Path(local_dir).mkdir(parents=True, exist_ok=True)
        (Path(local_dir) / filename).write_text("data", encoding="utf-8")

    monkeypatch.setattr(download, "hf_hub_download", fake)
    return made


def test_e2_03_new_revision_is_downloaded(tmp_path, calls):
    first = download_dataset("a" * 40, tmp_path)
    assert download_dataset("a" * 40, tmp_path) == first
    assert calls == ["a" * 40]
    assert download_dataset("b" * 40, tmp_path) != first
    assert calls == ["a" * 40, "b" * 40]


def test_e2_01_failed_download_is_not_treated_as_complete(tmp_path, monkeypatch):
    def fail(**kwargs):
        partial = Path(kwargs["local_dir"]) / ".cache"
        partial.mkdir(parents=True)
        (partial / "zomato.csv.incomplete").write_text("half", encoding="utf-8")
        raise ConnectionError("network down")

    monkeypatch.setattr(download, "hf_hub_download", fail)
    with pytest.raises(DownloadError, match="network down"):
        download_dataset("a" * 40, tmp_path)
    assert not (tmp_path / ("a" * 40) / "zomato.csv").exists()
