"""Supervisor ingress and LAN audio use separate HTTP servers."""

import argparse
import asyncio
import json
import logging
import os
import secrets
from contextlib import aclosing
from datetime import datetime
from pathlib import Path

import aiohttp
from aiohttp import web

from .audio import StreamError, audio
from .plan import LABELS, NRK, OSLO, Invalid, current, initial, provider, validate
from .radio import PORT, HomeAssistant, Radio

STATIC = Path(__file__).parent / "static"
PLAN = Path("/data/plan.json")


def save(path, plan):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.chmod(0o600)
    temp.replace(path)


def create_app(demo=False, path=PLAN):
    if demo or not path.exists():
        plan = initial(demo)
    else:
        plan = validate(json.loads(path.read_text(encoding="utf-8")))
    version = secrets.token_hex(8)
    radio = None
    probe_lock = asyncio.Lock()

    @web.middleware
    async def access(request, handler):
        if not demo and request.remote != "172.30.32.2":
            raise web.HTTPForbidden(text="Åpne Lydplan via Home Assistant.")
        if request.method == "POST" and (
            request.headers.get("X-Lydplan") != "1"
            or request.content_type != "application/json"
        ):
            raise web.HTTPForbidden()
        response = await handler(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return response

    app = web.Application(middlewares=[access], client_max_size=1024**2)

    async def lifetime(app):
        nonlocal radio
        if demo:
            yield
            return
        token = os.environ["SUPERVISOR_TOKEN"]
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=20)
        ) as session:
            ha = HomeAssistant(session, "http://supervisor/core/api", token)
            radio = Radio(session, ha, plan)
            streams = web.Application()
            streams.router.add_get("/live/{token}/radio.mp3", radio.relay.serve)

            async def health(request):
                return web.Response(status=503 if worker.done() else 200)

            streams.router.add_get("/health", health)
            runner = web.AppRunner(streams, access_log=None, shutdown_timeout=3)
            await runner.setup()
            worker = asyncio.create_task(radio.run())
            try:
                await web.TCPSite(runner, "0.0.0.0", PORT).start()
                yield
            finally:
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)
                await runner.cleanup()

    app.cleanup_ctx.append(lifetime)

    async def players(request):
        if demo:
            items = [
                {
                    "id": "media_player." + name.lower().replace("ø", "o"),
                    "name": name,
                    "state": "idle",
                }
                for name in ("Stue", "Kjøkken", "Soverom")
            ]
        else:
            try:
                items = await radio.ha.players()
            except (aiohttp.ClientError, TimeoutError, ValueError):
                raise web.HTTPBadGateway(
                    text="Fikk ikke kontakt med Home Assistant."
                ) from None
        return web.json_response(items)

    async def state(request):
        now = datetime.now(OSLO)
        slot = current(plan, now)
        if demo:
            active = (
                (slot["source"] if slot else plan["fallback"])
                if plan["enabled"]
                else None
            )
            player_status = {"active": active, "errors": [], "connected": bool(active)}
        else:
            player_status = radio.status()
        return web.json_response(
            {
                "demo": demo,
                "plan": plan,
                "version": version,
                "labels": LABELS,
                "nrk": NRK,
                "status": player_status,
                "slot": slot,
            }
        )

    async def update(request):
        nonlocal plan, version
        try:
            data = await request.json()
            if not isinstance(data, dict) or data.get("version") != version:
                raise web.HTTPConflict(
                    text="Planen er endret et annet sted. Last siden på nytt."
                )
            updated = validate(data.get("plan"))
        except Invalid as exc:
            raise web.HTTPBadRequest(text=str(exc)) from None
        except (ValueError, TypeError):
            raise web.HTTPBadRequest(text="Ugyldige data.") from None
        if not demo:
            save(path, updated)
            radio.update(updated)
        plan, version = updated, secrets.token_hex(8)
        return await state(request)

    async def page(request):
        return web.FileResponse(STATIC / "index.html")

    async def probe(request):
        if demo:
            raise web.HTTPForbidden(text="Demoen henter ikke lyd.")
        if probe_lock.locked():
            raise web.HTTPConflict(text="En annen lydtest pågår.")
        try:
            async with probe_lock, asyncio.timeout(45):
                payload = await request.json()
                url = payload.get("url") if isinstance(payload, dict) else None
                source = {"url": url, "kind": provider(url)}
                async with aclosing(audio(radio.session, source)) as stream:
                    await anext(stream)
        except (StreamError, Invalid) as exc:
            raise web.HTTPBadRequest(text=str(exc)) from None
        except (aiohttp.ClientError, OSError, ValueError, KeyError, StopAsyncIteration):
            raise web.HTTPBadRequest(
                text="Ingen lyd. Sjekk lenken og tilgangen."
            ) from None
        return web.json_response({"ok": True})

    app.router.add_get("/", page)
    app.router.add_get("/api/state", state)
    app.router.add_get("/api/players", players)
    app.router.add_post("/api/plan", update)
    app.router.add_post("/api/probe", probe)
    app.router.add_static("/static", STATIC)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Eksempeldata uten tilgang til Sonos eller lyd",
    )
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    web.run_app(
        create_app(args.demo),
        host="0.0.0.0",
        port=args.port or (3000 if args.demo else 8099),
        access_log=None,
    )
