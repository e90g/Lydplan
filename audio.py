"""Resolve fresh, public media URLs and produce a fixed format for the Sonos radio."""

import asyncio
import json
import os
import re
import signal
import sys
from contextlib import aclosing, asynccontextmanager, suppress
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from .plan import LABELS, Invalid, provider

PLAYLISTS = {
    "soundcloud": re.compile(r"/[^/]+/sets/[^/]+/?"),
    "mixcloud": re.compile(r"/[^/]+/playlists/[^/]+/?"),
}

MIXCLOUD_LIVE = """
query PublicLive($user: UserLookup!) {
  userLookup(lookup: $user) {
    liveStream(isPublic: true) { streamStatus hlsUrl }
  }
}
"""


class StreamError(Exception):
    """A safe explanation for the operator. Never include a signed URL or subprocess log."""


class BTPage(HTMLParser):
    def __init__(self, url, episode):
        super().__init__()
        self.url = url
        self.episode = episode
        self.media = None
        self.in_media = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.episode:
            # Each episode has its own player. Ignore recommendations and require an
            # explicit free flag on the selected episode.
            if tag == "astro-island" and "props" in attrs:
                try:
                    props = json.loads(attrs["props"])
                    if str(props["id"][1]) != self.episode:
                        return
                    if props["isPaid"][1] is not False:
                        raise StreamError("BT-episoden krever abonnement.")
                    streams = props["asset"][1]["streamUrls"][1]
                    for fmt in ("mp4", "hls"):
                        link = streams.get(fmt, [0, None])[1]
                        if link:
                            self.media = link
                            return
                except (ValueError, KeyError, IndexError, TypeError):
                    return
        elif not self.media:
            if tag in ("audio", "video"):
                self.in_media = True
            if (
                self.in_media
                and tag in ("audio", "video", "source")
                and attrs.get("src")
            ):
                self.media = urljoin(self.url, attrs["src"])
            if tag == "meta" and attrs.get("property") in ("og:audio", "og:video:url"):
                link = attrs.get("content", "")
                if (
                    urlsplit(link)
                    .path.lower()
                    .endswith((".m3u8", ".mp3", ".mp4", ".m4a"))
                ):
                    self.media = urljoin(self.url, link)

    def handle_endtag(self, tag):
        if tag in ("audio", "video"):
            self.in_media = False


def bt_media(url, page):
    match = re.search(r"/podcasts/\d+/episode/(\d+)", urlsplit(url).path)
    parser = BTPage(url, match[1] if match else None)
    parser.feed(page)
    if not parser.media and "/podcasts" in urlsplit(url).path:
        raise StreamError("Velg lenken til én åpen BT-episode.")
    return parser.media


def nrk_media(manifest):
    if manifest.get("playability") == "playable":
        for item in (manifest.get("playable") or {}).get("assets", []):
            if (
                item.get("url")
                and not item.get("encrypted")
                and item.get("format") in ("HLS", "MP3")
            ):
                return item["url"]
    raise StreamError("NRK har ingen åpen strøm for denne kanalen.")


@asynccontextmanager
async def process(*args):
    # Isolate child tools from Home Assistant credentials, also for JS runtimes.
    env = {
        k: v for k, v in os.environ.items() if k not in {"SUPERVISOR_TOKEN", "HA_TOKEN"}
    }
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=env,
        start_new_session=True,
    )
    try:
        yield proc
    finally:
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
        # A full StreamReader can otherwise prevent wait() from completing.
        await proc.communicate()


async def yt_metadata(url, *options):
    async with process(
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--no-cache-dir",
        "--socket-timeout",
        "10",
        "--retries",
        "1",
        "--extractor-retries",
        "1",
        "--js-runtimes",
        "node",
        *options,
        "--",
        url,
    ) as proc:
        result = await proc.stdout.read()
        if await proc.wait():
            return []
        return [json.loads(line) for line in result.splitlines() if line.strip()]


async def extract(url, kind):
    # Prefer a directly playable audio stream to DASH's individual fragments.
    audio_format = (
        "bestaudio[protocol^=m3u8]/bestaudio[protocol=https]/bestaudio[protocol=http]"
        if kind in PLAYLISTS
        else "bestaudio/worst[acodec!=none]/best"
    )
    records = await yt_metadata(
        url,
        "--no-playlist",
        "--playlist-end",
        "1",
        "-f",
        audio_format,
        "--print",
        "%(.{url,http_headers})j",
    )
    if not records or not records[0].get("url"):
        if kind == "soundcloud":
            raise StreamError(
                "Fant ikke et åpent SoundCloud-spor. Sjekk lenken og tilgangen."
            )
        if kind == "mixcloud":
            raise StreamError(
                "Fant ingen åpen Mixcloud-miks. Sjekk lenken og tilgangen."
            )
        raise StreamError(
            f"{LABELS[kind]} fant ingen åpen sending. Sjekk lenken og om kanalen er på lufta."
        )
    return records[0]["url"], records[0].get("http_headers") or {}


async def tracks(session, source):
    """List public page links only. Resolve expiring audio links just before playback."""
    kind, url = source["kind"], source["url"]
    if kind not in PLAYLISTS:
        return [source]
    parsed = urlsplit(url)
    if parsed.hostname in {"on.soundcloud.com", "snd.sc"}:
        async with session.get(url) as response:
            response.raise_for_status()
            url = str(response.url)
        if provider(url) != kind or urlsplit(url).hostname in {
            "on.soundcloud.com",
            "snd.sc",
        }:
            raise StreamError("Bruk hele lenken fra soundcloud.com.")
        parsed = urlsplit(url)
    if kind == "mixcloud":
        # The Mixcloud extractor treats tracking parameters as part of the show slug.
        url = parsed._replace(query="", fragment="").geturl()
    if not PLAYLISTS[kind].fullmatch(parsed.path):
        return [source | {"url": url}]
    entries = await yt_metadata(url, "--flat-playlist", "--print", "%(url)j")
    items = []
    for link in entries:
        try:
            if provider(link) == kind:
                items.append({"url": link, "kind": kind})
        except Invalid:
            continue
    if not items:
        raise StreamError(f"Fant ingen åpne spor i spillelisten fra {LABELS[kind]}.")
    return items


async def mixcloud_live(session, username):
    payload = {"query": MIXCLOUD_LIVE, "variables": {"user": {"username": username}}}
    async with session.post("https://www.mixcloud.com/graphql", json=payload) as res:
        res.raise_for_status()
        body = await res.json(content_type=None)
    user = (body.get("data") or {}).get("userLookup") or {}
    live = user.get("liveStream") or {}
    if live.get("streamStatus") != "LIVE" or not live.get("hlsUrl"):
        raise StreamError("Mixcloud-kanalen har ingen åpen direktesending nå.")
    return live["hlsUrl"], {}


async def resolve(session, source):
    url, kind = source["url"], source["kind"]
    path = urlsplit(url).path
    if kind == "direct" or (
        kind not in PLAYLISTS
        and path.lower().endswith((".m3u8", ".mp3", ".aac", ".m4a", ".mp4", ".ogg"))
    ):
        return url, {}
    if kind == "mixcloud" and path.startswith("/live/"):
        user = path.strip("/").split("/")
        if len(user) != 2:
            raise StreamError("Velg en direktesending på mixcloud.com/live/kanalnavn/.")
        return await mixcloud_live(session, user[1])
    channel = re.fullmatch(r"/direkte/([a-z0-9_-]+)/?", path, re.IGNORECASE)
    if kind == "nrk" and channel:
        async with session.get(
            "https://psapi.nrk.no/playback/manifest/channel/"
            + ("alltid_nyheter" if channel[1] == "nyheter" else channel[1])
        ) as res:
            res.raise_for_status()
            return nrk_media(await res.json(content_type=None)), {}
    if kind == "bt" and not path.startswith("/tv/"):
        async with session.get(url) as res:
            res.raise_for_status()
            page = await res.text()
        media = bt_media(url, page)
        if media:
            return media, {"Referer": url}
        raise StreamError(
            "Fant ingen åpen spiller på BT-siden. Bruk en episode- eller medielenke."
        )
    return await extract(url, kind)


async def audio(session, source):
    items = await tracks(session, source)
    repeat = source["kind"] in PLAYLISTS and not (
        source["kind"] == "mixcloud"
        and urlsplit(source["url"]).path.startswith("/live/")
    )
    while True:
        played = False
        for item in items:
            try:
                url, headers = await resolve(session, item)
                async with aclosing(transcode(url, headers)) as chunks:
                    async for chunk in chunks:
                        played = True
                        yield chunk
            except StreamError:
                if len(items) == 1:
                    raise
                # Skip unavailable entries, without diverting Sonos to the fallback.
                continue
        if not played:
            raise StreamError("Ingen spillbar lyd i den valgte strømmen.")
        if not repeat:
            raise StreamError("Sendingen er slutt eller ble avbrutt.")


async def transcode(url, headers):
    provider(url)  # Also validate links obtained from third-party metadata.
    options = []
    for name, value in headers.items():
        if name.lower() in {"user-agent", "referer", "origin"} and not re.search(
            r"[\r\n]", value
        ):
            options += [f"{name}: {value}\r\n"]
    async with process(
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-protocol_whitelist",
        "http,https,tcp,tls,crypto,httpproxy",
        "-rw_timeout",
        "15000000",
        "-re",
        *(["-headers", "".join(options)] if options else []),
        "-i",
        url,
        "-map",
        "0:a:0",
        "-vn",
        "-ac",
        "2",
        "-ar",
        "44100",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "160k",
        "-write_xing",
        "0",
        "-id3v2_version",
        "0",
        "-flush_packets",
        "1",
        "-f",
        "mp3",
        "pipe:1",
    ) as proc:
        while chunk := await proc.stdout.read(8192):
            yield chunk
        if await proc.wait():
            raise StreamError(
                "Klarte ikke å lese lyd. Kontroller tilgangen til strømmen."
            )
