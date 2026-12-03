import csv
import io
import json
import zipfile
import nspfile
import requests
import shutil
import soundfile
from datetime import date
from logging import Logger
from pathlib import Path
from typing import Dict, List


class HttpFile:
    """Read-only, seekable view of a remote file using HTTP range requests."""

    def __init__(self, url: str, session: requests.Session):
        self.url = url
        self.session = session
        response = session.head(url, allow_redirects=True)
        response.raise_for_status()
        self.size = int(response.headers["Content-Length"])
        self.pos = 0

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = [offset, self.pos + offset, self.size + offset][whence]
        return self.pos

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size - self.pos
        if n == 0 or self.pos >= self.size:
            return b""
        end = min(self.pos + n, self.size) - 1
        response = self.session.get(
            self.url, headers={"Range": f"bytes={self.pos}-{end}"}
        )
        if response.status_code != 206:
            raise IOError(f"range request failed ({response.status_code}): {self.url}")
        self.pos += len(response.content)
        return response.content


class Downloader:
    """
    Downloads the Saarbruecken Voice Database from its current home:
    metadata from the portal hosted by Essen University Hospital, and recordings
    from Zenodo.

    data.json keeps the format written by the earlier downloader (which scraped
    the old stimmdb portal), so existing readers keep working. Recordings are
    converted from NSP to WAV and saved at
    <out_path>/<classification>/<gender>/<speaker_id>/<session_id>/<file_id>.wav
    as before.
    """

    metadata_url = "https://stimmdb.coli.uni-saarland.de/data/voice_data.csv"
    zenodo_record = "16874898"
    data_zip_url = (
        f"https://zenodo.org/api/records/{zenodo_record}/files/data.zip/content"
    )
    classifications = {"n": "healthy", "p": "pathological"}
    genders = {"m": "male", "w": "female"}

    def __init__(
        self,
        out_path: str,
        refetch_links: bool,
        metadata_only: bool,
        keep_zip: bool,
        logger: Logger,
    ):
        self.logger = logger
        self.out_path = Path(out_path)
        self.refetch_links = refetch_links
        self.metadata_only = metadata_only
        self.keep_zip = keep_zip
        self.links_file = self.out_path / "data.json"
        self.zip_file = self.out_path / "data.zip"
        self.session = requests.Session()

    def run(self):
        self.logger.info(f"Saving at: {self.out_path}")
        self.out_path.mkdir(parents=True, exist_ok=True)
        if not self.links_file.is_file() or self.refetch_links:
            self.logger.info("Saving metadata")
            self.save_metadata()
        if self.metadata_only:
            return
        with open(self.links_file, "r") as links_file:
            data = json.load(links_file)
        self.download_zip()
        self.extract_recordings(data)
        if not self.keep_zip:
            self.zip_file.unlink()

    def save_metadata(self):
        rows = self.fetch_metadata_rows()
        files = self.fetch_file_ids()
        data: Dict[str, Dict] = {}
        for row in sorted(
            rows, key=lambda r: (int(r["SprecherID"]), int(r["AufnahmeID"]))
        ):
            speaker_id = row["SprecherID"]
            session_id = row["AufnahmeID"]
            if speaker_id not in data:
                data[speaker_id] = {
                    "gender": self.genders.get(row["Geschlecht"], "unknown"),
                    "sessions": [],
                }
            data[speaker_id]["sessions"].append(
                {
                    "session_id": session_id,
                    "classification": self.classifications[row["AufnahmeTyp"]],
                    "age": str(self.age(row["Geburtsdatum"], row["AufnahmeDatum"])),
                    "recording_date": row["AufnahmeDatum"],
                    "pathologies": row["Pathologien"],
                    "diagnosis_notes": row["Diagnose"],
                    "files": files.get(session_id, []),
                }
            )
        missing = set(files) - {row["AufnahmeID"] for row in rows}
        if missing:
            self.logger.warning(f"{len(missing)} sessions in data.zip have no metadata")
        with open(self.links_file, "w") as links_file:
            json.dump(data, links_file, indent=4, ensure_ascii=False)
        self.logger.info(f"Saved {len(rows)} sessions to {self.links_file}")

    def fetch_metadata_rows(self) -> List[Dict[str, str]]:
        response = self.session.get(self.metadata_url)
        response.raise_for_status()
        text = response.content.decode("utf-8-sig")
        return list(csv.DictReader(io.StringIO(text)))

    def fetch_file_ids(self) -> Dict[str, List[str]]:
        """Session id -> recording ids (e.g. 142-a_n), read from the zip directory only."""
        archive = zipfile.ZipFile(HttpFile(self.data_zip_url, self.session))
        files: Dict[str, List[str]] = {}
        for name in archive.namelist():
            path = Path(name)
            if path.suffix != ".nsp":
                continue
            session_id = path.parts[1]
            files.setdefault(session_id, []).append(path.stem)
        return {key: sorted(val) for key, val in files.items()}

    def download_zip(self):
        size = HttpFile(self.data_zip_url, self.session).size
        done = self.zip_file.stat().st_size if self.zip_file.is_file() else 0
        if done >= size:
            return
        self.logger.info(f"Downloading data.zip ({size / 1e9:.1f} GB) from {done}")
        headers = {"Range": f"bytes={done}-"} if done > 0 else {}
        with self.session.get(self.data_zip_url, headers=headers, stream=True) as r:
            r.raise_for_status()
            with open(self.zip_file, "ab" if done > 0 else "wb") as out:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    out.write(chunk)

    def extract_recordings(self, data: Dict):
        self.logger.info("Extracting recordings")
        locations = {}
        for speaker_id, speaker in data.items():
            for session in speaker["sessions"]:
                locations[session["session_id"]] = (
                    self.out_path
                    / session["classification"]
                    / speaker["gender"]
                    / speaker_id
                    / session["session_id"]
                )
        with zipfile.ZipFile(self.zip_file) as archive:
            for name in archive.namelist():
                path = Path(name)
                if path.suffix != ".nsp" or path.parts[1] not in locations:
                    continue
                session_path = locations[path.parts[1]]
                session_path.mkdir(parents=True, exist_ok=True)
                wav_path = session_path / f"{path.stem}.wav"
                if wav_path.is_file():
                    continue
                nsp_path = session_path / path.name
                with archive.open(name) as src, open(nsp_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                sample_rate, audio = nspfile.read(str(nsp_path))
                soundfile.write(wav_path, audio, sample_rate)
                nsp_path.unlink()

    @staticmethod
    def age(birth_date: str, recording_date: str) -> int:
        born = date.fromisoformat(birth_date)
        recorded = date.fromisoformat(recording_date)
        return (
            recorded.year
            - born.year
            - ((recorded.month, recorded.day) < (born.month, born.day))
        )
