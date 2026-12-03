# svd-downloader

This repo allows downloading the entire Saarbruecken Voice Database.

The database is now hosted by Essen University Hospital: metadata comes from the [SVD portal](https://stimmdb.coli.uni-saarland.de) and recordings from [Zenodo](https://zenodo.org/records/16874898). Recordings are converted from NSP to WAV and saved as `<output_directory>/<healthy|pathological>/<gender>/<speaker_id>/<session_id>/<recording_id>.wav`. Metadata is saved in `data.json`, in the same format as earlier versions.

Versions before 0.2.0 scraped the old portal, which no longer exists. They were originally based on (https://github.com/HAMMADIPRO/SVD_downloader).

## Installation

```bash
pip install svd-downloader
```

## Running

```bash
python -m svd_downloader <output_directory>
```

### Arguments

- <output_directory>: positional argument, specifies where to download data
- --refetch-links: refetch the metadata even if `data.json` exists
- --metadata-only: only save `data.json`. The file lists are read from the Zenodo archive's directory, so this needs no large download
- --keep-zip: keep `data.zip` (about 18 GB) after extracting the recordings

The portal lists 182 healthy sessions (2612 to 2797) for which Zenodo has no recordings; they are kept in `data.json` with an empty file list.

## License

This project itself is licensed under the [MIT License](./LICENSE), but the dataset that will be downloaded is licensed licensed under [SVD dataset License](LICENSE).
