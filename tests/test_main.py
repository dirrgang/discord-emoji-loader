import os
import tempfile
import unittest

from main import REQUEST_TIMEOUT, download_file, emoji_urls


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


if __name__ == "__main__":
    unittest.main()
