"""The activity files of a Strava bulk export, whether they sit in activities.zip or in the unzipped activities/ folder.

Strava's archive unzips to activities.csv plus an activities/ folder of FIT / TCX / GPX files (most gzipped); some
people keep that folder zipped as activities.zip. Names in activities.csv (`Filename`) look like "activities/123.fit.gz"
either way.
"""

import zipfile
from pathlib import Path


class ExportFiles:
    """read(name) → bytes, from activities.zip if there is one, else from the export folder. Usable as a context manager."""

    def __init__(self, export_dir: Path):
        self.dir = Path(export_dir)
        z = self.dir / "activities.zip"
        self.zip = zipfile.ZipFile(z) if z.exists() else None

    def read(self, name: str) -> bytes:
        if self.zip:
            return self.zip.read(name)
        return (self.dir / name).read_bytes()

    def close(self):
        if self.zip:
            self.zip.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
