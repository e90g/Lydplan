"""A continuous MP3 endpoint and a small supervisor for source and speaker failures."""

import asyncio
import logging
import secrets
import time
from collections import deque
from contextlib import aclosing
from datetime import datetime

import aiohttp
from aiohttp import web

from .audio import StreamError, audio
from .plan import OSLO, wanted

LOG = logging.getLogger(__name__)
PORT = 8765


class RadioResponse(web.StreamResponse):
    # Sonos expects a continuous, close-delimited Icecast-style response.
    _length_check = False


class Relay:
    def __init__(self):
        self.path = None
        self.listeners = set()
        self.buffer = deque()
        self.size = 0

    def open(self):
        self.close()
        self.path = f"/live/{secrets.token_urlsafe(24)}/radio.mp3"

    def close(self):
        self.path = None
        self.clear()
        for queue in self.listeners:
            queue.put_nowait(None)
        self.listeners.clear()

    def clear(self):
        self.buffer.clear()
        self.size = 0

    def publish(self, chunk):
        self.buffer.append(chunk)
        self.size += len(chunk)
        while self.size > 40000:
            self.size -= len(self.buffer.popleft())
        for queue in list(self.listeners):
            if queue.qsize() > 120:
                self.listeners.discard(queue)
                queue.put_nowait(None)
            else:
                queue.put_nowait(chunk)

    async def serve(self, request):
        if not self.path or not secrets.compare_digest(
            request.path.encode(), self.path.encode()
        ):
            raise web.HTTPNotFound()
        response = RadioResponse(
            headers={
                "Content-Type": "audio/mpeg",
                "Cache-Control": "no-store",
                "icy-name": "Lydplan",
                "icy-br": "160",
                "Accept-Ranges": "none",
            }
        )
        response.force_close()
        await response.prepare(request)
        if request.method == "HEAD" or request.path != self.path:
            return response
        queue = asyncio.Queue()
        self.listeners.add(queue)
        try:
            async with asyncio.timeout(10):
                await response.write(b"".join(self.buffer))
            while request.path == self.path:
                chunk = await asyncio.wait_for(queue.get(), 25)
                if chunk is None:
                    break
                await asyncio.wait_for(response.write(chunk), 8)
        except (ConnectionError, TimeoutError):
            pass
        finally:
            self.listeners.discard(queue)
        return response


class HomeAssistant:
    def __init__(self, session, base, token):
        self.session = session
        self.base = base.rstrip("/")
        self.headers = {"Authorization": "Bearer " + token}

    async def request(self, method, path, **kwargs):
        async with self.session.request(
            method,
            self.base + path,
            headers=self.headers,
            allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=12),
            **kwargs,
        ) as res:
            res.raise_for_status()
            return await res.json()

    async def players(self):
        states = await self.request("GET", "/states")
        return [
            {
                "id": s["entity_id"],
                "name": s["attributes"].get("friendly_name", s["entity_id"]),
                "state": s["state"],
            }
            for s in states
            if s["entity_id"].startswith("media_player.")
        ]

    async def state(self, player):
        return await self.request("GET", "/states/" + player)

    async def play(self, player, url):
        await self.request(
            "POST",
            "/services/media_player/play_media",
            json={
                "entity_id": player,
                "media_content_type": "music",
                "media_content_id": url,
            },
        )

    async def stop_if_ours(self, player, path):
        try:
            state = await self.state(player)
            if path and path in str(state["attributes"].get("media_content_id", "")):
                await self.request(
                    "POST",
                    "/services/media_player/media_stop",
                    json={"entity_id": player},
                )
        except (aiohttp.ClientError, TimeoutError, ValueError, KeyError):
            LOG.warning("Fikk ikke bekreftet stopp av %s.", player)


class Radio:
    def __init__(self, session, ha, plan, *, stream=audio, clock=time.monotonic):
        self.session, self.ha, self.plan = session, ha, plan
        self.stream, self.clock = stream, clock
        self.relay = Relay()
        self.feeds = {}
        self.failed = {}
        self.active = self.target = self.room = None
        self.speaker_error = None
        self.check_at = self.last_play = float("-inf")
        self.speaker_task = None
        self.wake = asyncio.Event()

    def status(self):
        errors = [self.speaker_error]
        for key in dict.fromkeys([self.target, self.plan["fallback"]]):
            if key in self.failed and self.active != self.target:
                _, deadline, msg = self.failed[key]
                name = next(
                    (s["name"] for s in self.plan["sources"] if s["id"] == key), ""
                )
                errors.append(
                    f"{name} – {msg} Nytt forsøk om {max(0, int(deadline - self.clock()))} s."
                )
        return {
            "active": self.active,
            "connected": bool(self.relay.listeners and self.active),
            "errors": [e for e in errors if e],
        }

    async def _feed(self, source):
        key = source["id"]
        try:
            async with aclosing(self.stream(self.session, source)) as chunks:
                # Wait for real MP3 data before replacing a working fallback.
                async with asyncio.timeout(45):
                    first = await anext(chunks)
                if self.active == self.target and key != self.target:
                    return
                self.active = key
                self.relay.clear()
                self.relay.publish(first)
                self.failed.pop(key, None)
                self.wake.set()
                while True:
                    chunk = await asyncio.wait_for(anext(chunks), 18)
                    if self.active != key:
                        return
                    self.relay.publish(chunk)
        except Exception as exc:  # noqa: BLE001 - isolate failed decoders from the active radio
            if isinstance(exc, StreamError):
                message = str(exc)
            elif isinstance(exc, TimeoutError):
                message = "Det kom ingen lyd i tide."
            else:
                message = "Kunne ikke hente lyd. Kontroller nettverket og lenken."
            count = self.failed.get(key, (0,))[0] + 1
            delay = min(120, 10 * 2 ** min(count - 1, 4))
            self.failed[key] = (count, self.clock() + delay, message)
            LOG.warning("Strøm %s (%s). %s", key, type(exc).__name__, message)
        finally:
            if self.active == key:
                self.active = None
                self.relay.clear()
            self.wake.set()

    async def _drop(self, key):
        _, task = self.feeds.pop(key)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def _speaker(self, player, url):
        try:
            state = (await self.ha.state(player))["state"]
            if state in ("unknown", "unavailable"):
                self.speaker_error = (
                    "Spilleren er utilgjengelig. Prøver igjen automatisk."
                )
                return
            if self.relay.listeners and state in ("playing", "buffering"):
                self.speaker_error = None
                return
            now = self.clock()
            if now - self.last_play < 20:
                return
            if self.last_play != float("-inf") and not self.relay.listeners:
                self.speaker_error = (
                    "Sonos henter ikke lyd. Kontroller IP-adressen og port 8765."
                )
            self.last_play = now
            await self.ha.play(player, url)
        except (aiohttp.ClientError, TimeoutError, KeyError, ValueError):
            self.speaker_error = (
                "Kunne ikke starte spilleren i Home Assistant. Prøver igjen automatisk."
            )

    async def _change_room(self, room):
        if self.speaker_task:
            self.speaker_task.cancel()
            await asyncio.gather(self.speaker_task, return_exceptions=True)
            self.speaker_task = None
        previous = self.room
        path = self.relay.path
        self.relay.close()
        if previous:
            await self.ha.stop_if_ours(previous[0], path)
        self.check_at = self.last_play = float("-inf")
        self.speaker_error = None
        self.room = room
        if room:
            self.relay.open()

    async def tick(self, now):
        plan = self.plan
        room = (plan["player"], plan["host"]) if plan["enabled"] else None
        if self.room != room:
            await self._change_room(room)
        target = wanted(plan, now) if room else None
        sources = {s["id"]: s for s in plan["sources"]}
        fallback = plan["fallback"]
        if target != self.target:
            self.failed.clear()
            self.target = target
        for key, (url, task) in list(self.feeds.items()):
            if not room or key not in (target, fallback) or url != sources[key]["url"]:
                await self._drop(key)
                self.failed.pop(key, None)
            elif task.done():
                self.feeds.pop(key)
        if not room:
            return
        if self.active == target and fallback != target and fallback in self.feeds:
            await self._drop(fallback)
        # The primary can reconnect while the backup keeps delivering audio.
        candidates = [target]
        if target != fallback and target in self.failed and self.active != target:
            candidates.append(fallback)
        for key in candidates:
            if (
                key not in self.feeds
                and self.clock() >= self.failed.get(key, (0, 0))[1]
            ):
                source = sources[key]
                self.feeds[key] = (
                    source["url"],
                    asyncio.create_task(self._feed(source)),
                )
        if (
            self.active
            and self.clock() >= self.check_at
            and (self.speaker_task is None or self.speaker_task.done())
        ):
            self.check_at = self.clock() + 7
            url = f"http://{room[1]}:{PORT}{self.relay.path}"
            self.speaker_task = asyncio.create_task(self._speaker(room[0], url))

    def update(self, plan):
        self.plan = plan
        self.failed.clear()
        self.wake.set()

    async def run(self):
        try:
            while True:
                self.wake.clear()
                try:
                    await self.tick(datetime.now(OSLO))
                except Exception as exc:  # noqa: BLE001 - keep the scheduler alive
                    LOG.error("Avspillingsfeil (%s). Prøver igjen.", type(exc).__name__)
                try:
                    await asyncio.wait_for(self.wake.wait(), 1)
                except TimeoutError:
                    pass
        finally:
            await self.shutdown()

    async def shutdown(self):
        for key in list(self.feeds):
            await self._drop(key)
        if self.room:
            await self._change_room(None)
