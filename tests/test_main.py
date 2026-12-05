import base64
import json
import os
import tempfile
import unittest

from main import (
    REQUEST_TIMEOUT,
    download_file,
    emoji_names,
    emoji_urls,
    named_filenames,
)


def har(*urls):
    return {"log": {"entries": [{"request": {"url": url}} for url in urls]}}


class EmojiUrlTests(unittest.TestCase):
    def test_only_cdn_emoji_paths(self):
        urls = emoji_urls(
            har(
                "https://cdn.discordapp.com/emojis/111.webp?size=48&quality=lossless",
                "https://discord.com/api/v9/guilds/1/emojis",
                "https://discord.com/assets/emoji-picker.js",
                "http://cdn.discordapp.com/emojis/222.png",
                "https://evil.example/emojis/333.png",
                "https://cdn.discordapp.com/emojis/",
            )
        )
        self.assertEqual(urls, ["https://cdn.discordapp.com/emojis/111.webp"])

    def test_keeps_animated_and_prefers_it(self):
        urls = emoji_urls(
            har(
                "https://cdn.discordapp.com/emojis/111.webp?size=48",
                "https://cdn.discordapp.com/emojis/111.webp?size=96&animated=true",
                "https://media.discordapp.net/emojis/222.webp?animated=true&size=44",
            )
        )
        self.assertEqual(
            urls,
            [
                "https://cdn.discordapp.com/emojis/111.webp?animated=true",
                "https://media.discordapp.net/emojis/222.webp?animated=true",
            ],
        )

    def test_deduplicates_sizes(self):
        urls = emoji_urls(
            har(
                "https://cdn.discordapp.com/emojis/111.png?size=32",
                "https://cdn.discordapp.com/emojis/111.png?size=96",
            )
        )
        self.assertEqual(urls, ["https://cdn.discordapp.com/emojis/111.png"])

    def test_tolerates_incomplete_har(self):
        self.assertEqual(emoji_urls({}), [])
        self.assertEqual(emoji_urls({"log": {"entries": [{}]}}), [])


def response_entry(body, mime="application/json", encode=False):
    text = json.dumps(body)
    content = {"mimeType": mime, "text": text}
    if encode:
        content.update(text=base64.b64encode(text.encode()).decode(), encoding="base64")
    return {
        "request": {"url": "https://discord.com/api/v9/x"},
        "response": {"content": content},
    }


def emoji(emoji_id, name, **extra):
    return {"id": emoji_id, "name": name, "animated": False, "roles": [], **extra}


class EmojiNameTests(unittest.TestCase):
    def test_reads_lists_nested_objects_and_base64_bodies(self):
        data = {
            "log": {
                "entries": [
                    response_entry([emoji("111", "party_parrot")]),
                    response_entry({"emojis": [emoji("222", "wave")]}, encode=True),
                    response_entry(
                        [emoji("333", "blob")], mime="application/json; charset=utf-8"
                    ),
                ]
            }
        }
        self.assertEqual(
            emoji_names(data), {"111": "party_parrot", "222": "wave", "333": "blob"}
        )

    def test_ignores_non_emoji_objects_and_bad_bodies(self):
        data = {
            "log": {
                "entries": [
                    # channels and users have id and name, but no emoji fields
                    response_entry([{"id": "444", "name": "general", "type": 0}]),
                    response_entry([emoji("555", "html")], mime="text/html"),
                    {
                        "response": {
                            "content": {"mimeType": "application/json", "text": "{"}
                        }
                    },
                    {
                        "response": {
                            "content": {
                                "mimeType": "application/json",
                                "text": "!!",
                                "encoding": "base64",
                            }
                        }
                    },
                    {},
                ]
            }
        }
        self.assertEqual(emoji_names(data), {})

    def test_named_filenames_sanitizes_and_resolves_collisions(self):
        urls = [
            "https://cdn.discordapp.com/emojis/111.webp?animated=true",
            "https://cdn.discordapp.com/emojis/222.png",
            "https://cdn.discordapp.com/emojis/333.webp",
            "https://cdn.discordapp.com/emojis/444.png",
            "https://cdn.discordapp.com/emojis/555.png",
        ]
        names = {"111": "wave", "222": "../etc/pass wd", "333": "wave", "555": "///"}
        self.assertEqual(
            named_filenames(urls, names),
            {
                urls[0]: "wave.webp",
                urls[1]: "etc_pass_wd.png",
                urls[2]: "wave_333.webp",
                urls[3]: "444.png",
                urls[4]: "555.png",
            },
        )


class FakeResponse:
    content = b"GIF89a"

    def raise_for_status(self):
        pass


class FakeSession:
    def __init__(self):
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append((url, timeout))
        return FakeResponse()


class DownloadTests(unittest.TestCase):
    def test_uses_timeout_strips_query_from_name_and_skips_existing(self):
        session = FakeSession()
        url = "https://cdn.discordapp.com/emojis/111.webp?animated=true"
        with tempfile.TemporaryDirectory() as folder:
            download_file(session, url, folder)
            download_file(session, url, folder)
            self.assertEqual(os.listdir(folder), ["111.webp"])
        self.assertEqual(session.calls, [(url, REQUEST_TIMEOUT)])

    def test_uses_given_filename(self):
        session = FakeSession()
        url = "https://cdn.discordapp.com/emojis/111.png"
        with tempfile.TemporaryDirectory() as folder:
            download_file(session, url, folder, "wave.png")
            self.assertEqual(os.listdir(folder), ["wave.png"])


if __name__ == "__main__":
    unittest.main()
