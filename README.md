# discord-emoji-loader
Downloads discord emojis contained in an HAR file.

Possibly an edge case only relevant to me, but I wanted to download a bunch of Discord emojis for use on my own server. Problem is that discord bots can only access emojis on servers they were invited to, so this doesn't help with emojis of servers you don't own. Some client-side JS would have probably done the trick too, but this was a viable alternative.

Basically you open Discord's web client and start a network capture within Firefox while browsing the available emojis in the emoji finder. Then you save that as .har file, which contains all the URLs of the requested emojis.

This script extracts the URLs and downloads them. ezpz

## Security: keep the HAR file private

A HAR capture contains **every request header** of the session, including the `Authorization`
header with your **Discord account token** and your cookies. Anyone who gets the file can take
over your account.

- Never upload, share or commit the HAR file (`*.har` is ignored by git here).
- Delete it as soon as the download is done.
- If you shared one by accident, change your Discord password, which invalidates the token.

## Usage

Requires Python 3.10 or newer.

```sh
pip install -r requirements.txt
python main.py capture.har --folder emojis/
```

Only Discord CDN emoji URLs (`cdn.discordapp.com/emojis/…`, `media.discordapp.net/emojis/…`) are
downloaded; API requests in the capture are ignored. Size parameters are removed to fetch the
original image, while `animated=true` is kept so animated emojis are not saved as a still frame.
Files are named by emoji id.

With `--names`, files are named after the emoji (`partyblob.webp`) where the capture contains its
name. Emoji URLs alone carry no name; the names come from emoji lists in API responses, which the
web client loads for example under *Server Settings → Emoji*, so open that page while recording.
Emojis without a known name keep their id; a name used twice gets the id appended
(`wave_123….webp`).

Tests: `python -m unittest discover -s tests -t .`
