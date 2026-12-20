"""Fetch the pinned dataset revision."""

from pathlib import Path

from huggingface_hub import hf_hub_download

from recommender.config import RAW_DIR

REPO_ID = "ManikaSaini/zomato-restaurant-recommendation"
FILENAME = "zomato.csv"


class DownloadError(RuntimeError):
    """The raw dataset could not be fetched."""


def download_dataset(revision: str, raw_dir: Path = RAW_DIR) -> Path:
    """Return the path of the raw CSV for `revision`, downloading it only if needed.

    hf_hub_download writes to a temporary file and renames it once complete, so a file
    at the final path is always a finished download. A partial one resumes on rerun.
    """
    folder = raw_dir / revision
    target = folder / FILENAME
    if target.is_file():
        return target
    try:
        hf_hub_download(
            repo_id=REPO_ID,
            filename=FILENAME,
            repo_type="dataset",
            revision=revision,
            local_dir=folder,
        )
    except Exception as exc:  # network, disk and Hub errors share no useful base class
        raise DownloadError(
            f"Could not download {FILENAME} at revision {revision} from {REPO_ID}: {exc}\n"
            "Existing processed data is unchanged. Run the command again to retry."
        ) from exc
    return target
