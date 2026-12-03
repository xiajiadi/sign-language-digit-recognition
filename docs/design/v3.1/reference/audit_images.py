"""Read-only inventory of the 0–10 image folders. Outputs aggregate statistics only."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import file_digest
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageOps

CLASSES = tuple(str(label) for label in range(11))
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}
THRESHOLD = 4


def inspect_image(path: Path) -> dict:
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    record = {"folder": path.parent.name, "sha": digest, "size": path.stat().st_size}
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            frames = getattr(image, "n_frames", 1)
            for frame in range(frames):
                image.seek(frame)
                image.load()
            image.seek(0)
            metadata = image.getexif()
            record.update(format=image.format, width=image.width, height=image.height,
                          exif=bool(metadata or image.info.get("exif")), gps=34853 in metadata,
                          xmp=any("xmp" in key.lower() for key in image.info),
                          iptc=bool(getattr(image, "app", {}).get("APP13")),
                          frames=frames)
            pixels = list(ImageOps.exif_transpose(image).convert("L").resize(
                (9, 8), Image.Resampling.LANCZOS).getdata())
            dhash = 0
            for y in range(8):
                for x in range(8):
                    offset = y * 9 + x
                    dhash = (dhash << 1) | (pixels[offset] > pixels[offset + 1])
            record["dhash"] = dhash
    except (OSError, ValueError, Image.DecompressionBombError):
        record["decode_error"] = True
    return record


def inventory(repo: Path) -> dict:
    sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    tree = subprocess.check_output(
        ["git", "-C", str(repo), "ls-tree", "-r", "-z", "--name-only", sha, "--", "data/raw"])
    paths = [repo / item.decode() for item in tree.split(b"\0") if item]
    media = [path for path in paths if path.parent.name in CLASSES and path.suffix.lower() in IMAGE_SUFFIXES]
    for path in media:
        if path.is_symlink() or not path.resolve().is_relative_to(repo.resolve()):
            raise ValueError("Unexpected media symlink or path outside workspace")
    paths_arg = ["data/raw", "data/metadata.csv", "data/splits"]
    status = subprocess.check_output(
        ["git", "-C", str(repo), "status", "--porcelain=v1", "--untracked-files=all", "--", *paths_arg])
    if status:
        raise ValueError("Audit requires the data paths to match the reported commit")
    with ThreadPoolExecutor(max_workers=4) as worker:
        records = list(worker.map(inspect_image, media))
    with (repo / "data/metadata.csv").open(encoding="utf-8-sig", newline="") as stream:
        legacy = list(csv.DictReader(stream))
    grouped = defaultdict(list)
    for row in records:
        grouped[row["sha"]].append(row)
    duplicate_groups = [group for group in grouped.values() if len(group) > 1]
    verified = [row for row in records if "dhash" in row]
    near_pairs = near_cross = 0
    for i, left in enumerate(verified):
        for right in verified[i + 1:]:
            if left["sha"] != right["sha"] and (left["dhash"] ^ right["dhash"]).bit_count() <= THRESHOLD:
                near_pairs += 1
                near_cross += int(left["folder"] != right["folder"])
    counts = {}
    for label in CLASSES:
        group = [row for row in records if row["folder"] == label]
        counts[label] = {"files": len(group), "decodable": sum("format" in row for row in group),
                         "distinct_sha256": len({row["sha"] for row in group}),
                         "with_exif": sum(bool(row.get("exif")) for row in group),
                         "with_gps_tag": sum(bool(row.get("gps")) for row in group)}
    return {
        "baseline": sha, "scope": "committed 0–10 folders, aggregates only",
        "tracked_under_raw": len(paths), "images": len(records), "bytes": sum(x["size"] for x in records),
        "decodable": len(verified), "decode_errors": len(records) - len(verified),
        "formats": dict(sorted(Counter(x["format"] for x in verified).items())),
        "width_range": [min(x["width"] for x in verified), max(x["width"] for x in verified)] if verified else [],
        "height_range": [min(x["height"] for x in verified), max(x["height"] for x in verified)] if verified else [],
        "multi_image_files": sum(x["frames"] > 1 for x in verified),
        "decoded_frames": sum(x["frames"] for x in verified),
        "exif_files": sum(x["exif"] for x in verified), "gps_tag_files": sum(x["gps"] for x in verified),
        "xmp_files": sum(x["xmp"] for x in verified), "app13_files": sum(x["iptc"] for x in verified),
        "sha256_unique": len(grouped), "sha256_duplicate_groups": len(duplicate_groups),
        "sha256_cross_folder_groups": sum(len({r["folder"] for r in group}) > 1 for group in duplicate_groups),
        "near_duplicate_nonidentical_pairs": near_pairs, "near_duplicate_cross_folder_pairs": near_cross,
        "dhash_hamming_threshold": THRESHOLD, "legacy_metadata_rows": len(legacy), "folders": counts,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.repo), ensure_ascii=False, indent=2))
