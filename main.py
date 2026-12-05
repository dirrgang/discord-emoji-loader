"""Download Discord emojis whose URLs appear in a HAR capture of the web client."""

import argparse
import json
import os
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

EMOJI_HOSTS = {"cdn.discordapp.com", "media.discordapp.net"}
REQUEST_TIMEOUT = 30  # seconds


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


def download_file(session, url, folder):
    """Download ``url`` into ``folder`` unless a file of that name exists."""
    filename = os.path.basename(urlparse(url).path)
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
    args = parser.parse_args(argv)

    with open(args.har_file, encoding="utf-8") as file:
        urls = emoji_urls(json.load(file))

    os.makedirs(args.folder, exist_ok=True)

    import requests
    from tqdm import tqdm

    with requests.Session() as session:
        for url in tqdm(urls, desc="Downloading", unit="file"):
            download_file(session, url, args.folder)


if __name__ == "__main__":
    main()
