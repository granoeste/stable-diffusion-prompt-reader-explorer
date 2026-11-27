import json
import shutil
from pathlib import Path

import click

from .image_data_reader import ImageDataReader
from .constants import SUPPORTED_FORMATS


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _list_images(target_path, recursive=False):
    if recursive:
        return [f for f in target_path.rglob("*")
                if f.is_file() and f.suffix.lower() in SUPPORTED_FORMATS]
    return [f for f in target_path.iterdir()
            if f.is_file() and f.suffix.lower() in SUPPORTED_FORMATS]


def _get_metadata(file_path, cache):
    if file_path in cache:
        return cache[file_path]
    try:
        with open(file_path, "rb") as f:
            reader = ImageDataReader(f)
            if reader.status.name == "READ_SUCCESS":
                data = reader.positive if reader.positive else reader.raw
                cache[file_path] = data
                return data
    except Exception:
        pass
    cache[file_path] = ""
    return ""


def _load_search_strings(file_path):
    path = Path(file_path)
    if not path.exists():
        click.echo(f"Error: Wildcard file not found: {path}")
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f
                     if line.strip() and not line.strip().startswith("#")]
            lines.sort(key=len, reverse=True)
            return lines
    except Exception as e:
        click.echo(f"Error reading wildcard file: {e}")
        return []


def _extract_setting(raw, positive, negative):
    if not raw:
        return ""
    remainder = raw
    if positive and positive in remainder:
        remainder = remainder[remainder.index(positive) + len(positive):]
    neg_prefix = f"Negative prompt: {negative}" if negative else ""
    if neg_prefix and neg_prefix in remainder:
        remainder = remainder[remainder.index(neg_prefix) + len(neg_prefix):]
    return remainder.strip().lstrip("\n")


# ---------------------------------------------------------------------------
# sd-prompt-move
# ---------------------------------------------------------------------------

@click.command()
@click.argument("target_dir", type=click.Path(exists=True), default=".")
@click.argument("keywords", nargs=-1)
@click.option("-w", "--wildcard-file", type=click.Path(exists=True),
              help="Text file with one keyword per line.")
@click.option("-R", "--recursive", is_flag=True, default=False,
              help="Search subdirectories recursively.")
@click.option("-d", "--dest-mode", type=click.Choice(["root", "local"]), default="root",
              help="'root' creates folders under TARGET_DIR, 'local' creates next to each file.")
def move_images(target_dir, keywords, wildcard_file, recursive, dest_mode):
    """Move images into keyword sub-folders based on prompt tags."""
    if wildcard_file:
        search_strings = _load_search_strings(wildcard_file)
    elif keywords:
        search_strings = sorted(keywords, key=len, reverse=True)
    else:
        click.echo("Error: Provide keywords or --wildcard-file.")
        raise SystemExit(1)

    target_path = Path(target_dir)
    all_image_files = _list_images(target_path, recursive)
    cache = {}

    moved_total = 0
    click.echo(f"Target: {target_path}")
    click.echo(f"Dest mode: {dest_mode}")
    click.echo(f"Found {len(all_image_files)} images and {len(search_strings)} keywords.\n")

    for s in search_strings:
        click.echo(f"--- Processing Keyword: '{s}' ---")
        match_count = 0
        remaining = []

        for file_path in all_image_files:
            prompt_data = _get_metadata(file_path, cache)
            tags = [tag.strip() for tag in prompt_data.split(",")]
            if s in tags:
                if dest_mode == "local":
                    dest_path = file_path.parent / s
                else:
                    dest_path = target_path / s
                dest_path.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.move(str(file_path), str(dest_path / file_path.name))
                    click.echo(f"  [MATCH] {file_path.name} -> {dest_path}")
                    match_count += 1
                except Exception as e:
                    click.echo(f"  [ERROR] {file_path.name}: {e}")
            else:
                remaining.append(file_path)

        all_image_files = remaining
        moved_total += match_count
        if match_count > 0:
            click.echo(f"> Done. Moved {match_count} files.\n")
        else:
            click.echo("> No matches found.\n")

    click.echo(f"All operations completed! Total moved: {moved_total}")


# ---------------------------------------------------------------------------
# sd-prompt-export
# ---------------------------------------------------------------------------

@click.command()
@click.argument("target_dir", type=click.Path(exists=True), default=".")
@click.option("-R", "--recursive", is_flag=True, default=False,
              help="Search subdirectories recursively.")
def export_prompts(target_dir, recursive):
    """Export image prompt metadata to JSON files."""
    target_path = Path(target_dir)
    image_files = _list_images(target_path, recursive)

    click.echo(f"Target: {target_path}")
    click.echo(f"Found {len(image_files)} images.\n")

    exported = 0
    for file_path in image_files:
        try:
            with open(file_path, "rb") as f:
                reader = ImageDataReader(f)

            if reader.status.name != "READ_SUCCESS":
                click.echo(f"  [SKIP] {file_path.name} ({reader.status.name})")
                continue

            data = {
                "tool": reader.tool,
                "positive": reader.positive or "",
                "negative": reader.negative or "",
                "parameter": reader.parameter or {},
                "raw": reader.raw or "",
            }

            json_path = file_path.with_suffix(".json")
            with open(json_path, "w", encoding="utf-8") as jf:
                json.dump(data, jf, ensure_ascii=False, indent=2)

            click.echo(f"  [OK] {file_path.name} -> {json_path.name}")
            exported += 1

        except Exception as e:
            click.echo(f"  [ERROR] {file_path.name}: {e}")

    click.echo(f"\nDone! Exported {exported}/{len(image_files)} files.")


# ---------------------------------------------------------------------------
# sd-prompt-import
# ---------------------------------------------------------------------------

@click.command()
@click.argument("target_dir", type=click.Path(exists=True), default=".")
@click.option("-R", "--recursive", is_flag=True, default=False,
              help="Search subdirectories recursively.")
def import_prompts(target_dir, recursive):
    """Write JSON metadata back into image files."""
    target_path = Path(target_dir)
    glob_fn = target_path.rglob if recursive else target_path.glob
    json_files = sorted(glob_fn("*.json"))

    click.echo(f"Target: {target_path}")
    click.echo(f"Found {len(json_files)} JSON files.\n")

    imported = 0
    for json_path in json_files:
        image_path = None
        for ext in SUPPORTED_FORMATS:
            candidate = json_path.with_suffix(ext)
            if candidate.exists():
                image_path = candidate
                break

        if not image_path:
            click.echo(f"  [SKIP] {json_path.name} (no matching image)")
            continue

        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            positive = data.get("positive", "")
            negative = data.get("negative", "")
            raw = data.get("raw", "")
            setting = _extract_setting(raw, positive, negative)

            metadata = ImageDataReader.construct_data(positive, negative, setting)
            image_format = image_path.suffix.lstrip(".").upper()

            ImageDataReader.save_image(
                str(image_path), str(image_path), image_format, data=metadata
            )

            click.echo(f"  [OK] {json_path.name} -> {image_path.name}")
            imported += 1

        except Exception as e:
            click.echo(f"  [ERROR] {json_path.name}: {e}")

    click.echo(f"\nDone! Imported {imported}/{len(json_files)} files.")
