"""Download Discord emojis whose URLs appear in a HAR capture of the web client."""

import argparse
import base64
import binascii
import json
import os
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

EMOJI_HOSTS = {"cdn.discordapp.com", "media.discordapp.net"}
REQUEST_TIMEOUT = 30  # seconds
UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9_-]+")


def emoji_urls(har_data):
    """Return normalized, de-duplicated emoji CDN URLs from parsed HAR data.

    Only requests to Discord's media hosts below ``/emojis/`` are used, so API
    calls such as ``/api/v9/guilds/<id>/emojis`` are never fetched. Size and
    quality parameters are dropped to get the original image, but
    ``animated=true`` is kept: without it the CDN returns a still frame. When
    both a still and an animated request exist for one emoji, the animated one
    wins.
    """
    by_path = {}
    for entry in har_data.get("log", {}).get("entries", []):
        url = entry.get("request", {}).get("url", "")
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in EMOJI_HOSTS:
            continue
        if not parsed.path.startswith("/emojis/") or parsed.path == "/emojis/":
            continue
        animated = any(
            key == "animated" and value.lower() == "true"
            for key, value in parse_qsl(parsed.query)
        )
        query = urlencode({"animated": "true"}) if animated else ""
        normalized = urlunparse(parsed._replace(query=query, fragment=""))
        if animated or parsed.path not in by_path:
            by_path[parsed.path] = normalized
    return list(by_path.values())


def _json_bodies(har_data):
    """Yield parsed JSON response bodies stored in the HAR."""
    for entry in har_data.get("log", {}).get("entries", []):
        content = entry.get("response", {}).get("content", {})
        text = content.get("text")
        if not text or "json" not in content.get("mimeType", ""):
            continue
        try:
            if content.get("encoding") == "base64":
                text = base64.b64decode(text).decode("utf-8")
            yield json.loads(text)
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue


def _emoji_objects(node):
    """Yield Discord emoji objects found anywhere in a JSON value."""
    if isinstance(node, dict):
        if (
            isinstance(node.get("id"), str)
            and node["id"].isdigit()
            and isinstance(node.get("name"), str)
            and "animated" in node
            and ("require_colons" in node or "roles" in node)
        ):
            yield node
        for value in node.values():
            yield from _emoji_objects(value)
    elif isinstance(node, list):
        for value in node:
            yield from _emoji_objects(value)


def emoji_names(har_data):
    """Map emoji id to name, from emoji lists captured in API responses.

    The web client fetches such lists for example under Server Settings →
    Emoji (``/api/v9/guilds/<id>/emojis``). Emojis seen only in messages carry
    no name in the HAR and keep their id as file name.
    """
    names = {}
    for body in _json_bodies(har_data):
        for emoji in _emoji_objects(body):
            names.setdefault(emoji["id"], emoji["name"])
    return names


def named_filenames(urls, names):
    """Return ``{url: filename}`` using emoji names where known.

    Names are reduced to ``[A-Za-z0-9_-]``. A name used by more than one emoji
    (e.g. across servers) gets the id appended from its second use on, so no
    file overwrites or shadows another. Unknown ids keep the id as name.
    """
    filenames = {}
    used = set()
    for url in urls:
        basename = os.path.basename(urlparse(url).path)
        emoji_id, ext = os.path.splitext(basename)
        name = UNSAFE_FILENAME_CHARS.sub("_", names.get(emoji_id, "")).strip("_")
        if not name:
            filename = basename
        elif name + ext in used:
            filename = f"{name}_{emoji_id}{ext}"
        else:
            filename = name + ext
        used.add(filename)
        filenames[url] = filename
    return filenames


def download_file(session, url, folder, filename=None):
    """Download ``url`` into ``folder`` unless a file of that name exists.

    Without ``filename`` the file is named after the URL path (the emoji id).
    """
    filename = filename or os.path.basename(urlparse(url).path)
    filepath = os.path.join(folder, filename)

    if os.path.exists(filepath):
        print(f"Skipped (already exists): {filename}")
        return

    try:
        response = session.get(url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except Exception as e:  # requests.RequestException, kept generic for the lazy import
        print(f"Error downloading {filename}: {e}")
        return

    try:
        with open(filepath, "wb") as file:
            file.write(response.content)
        print(f"Downloaded: {filename}")
    except OSError as e:
        print(f"Error storing {filename}: {e}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Download Discord emojis referenced in a HAR file. "
        "HAR files contain your Discord session token: never share them, delete them after use."
    )
    parser.add_argument("har_file", help="Path to the HAR file")
    parser.add_argument(
        "--folder", "-f", help="Destination folder for downloaded files", default="./"
    )
    parser.add_argument(
        "--names",
        action="store_true",
        help="Name files after the emoji where the HAR contains its name "
        "(e.g. capture Server Settings > Emoji); others keep the id",
    )
    args = parser.parse_args(argv)

    with open(args.har_file, encoding="utf-8") as file:
        har_data = json.load(file)
    urls = emoji_urls(har_data)
    filenames = named_filenames(urls, emoji_names(har_data)) if args.names else {}

    os.makedirs(args.folder, exist_ok=True)

    import requests
    from tqdm import tqdm

    with requests.Session() as session:
        for url in tqdm(urls, desc="Downloading", unit="file"):
            download_file(session, url, args.folder, filenames.get(url))


if __name__ == "__main__":
    main()
