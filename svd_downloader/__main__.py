import sys
import logging
from argparse import ArgumentParser
from .downloader import Downloader


def get_logger():
    log_handler = logging.StreamHandler(sys.stdout)
    log_formatter = logging.Formatter(fmt="[%(asctime)s] %(levelname)-8s:: %(message)s")
    log_handler.setFormatter(log_formatter)

    logger = logging.Logger("SVD Downloader")
    logger.addHandler(log_handler)
    return logger


if __name__ == "__main__":
    parser = ArgumentParser("SVD Downloader")
    parser.add_argument(
        "out_path", type=str, help="The location of where to store data"
    )
    parser.add_argument(
        "--refetch-links",
        action="store_true",
        help="Whether to refetch the metadata (data.json)",
    )
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help="Only save the metadata (data.json), without downloading recordings",
    )
    parser.add_argument(
        "--keep-zip",
        action="store_true",
        help="Keep data.zip after extracting the recordings",
    )
    args = parser.parse_args()

    logger = get_logger()
    downloader = Downloader(
        out_path=args.out_path,
        refetch_links=args.refetch_links,
        metadata_only=args.metadata_only,
        keep_zip=args.keep_zip,
        logger=logger,
    )
    downloader.run()
