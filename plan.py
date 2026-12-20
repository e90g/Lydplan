"""Wall-clock weekly scheduling. Monday is 0 and each slot owns its start day."""

import ipaddress
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

OSLO = ZoneInfo("Europe/Oslo")
DAY, WEEK = 1440, 7 * 1440
NRK = {
    "p1_hordaland": "NRK P1 Hordaland",
    "p1_sogn_fjordane": "NRK P1 Sogn og Fjordane",
    "p1": "NRK P1",
    "p2": "NRK P2",
    "p3": "NRK P3",
    "p1pluss": "NRK P1+",
    "alltid_nyheter": "NRK Nyheter",
    "jazz": "NRK Jazz",
    "klassisk": "NRK Klassisk",
}
PROVIDERS = {
    "nrk": ("radio.nrk.no",),
    "bt": ("bt.no",),
    "youtube": ("youtube.com", "youtu.be"),
    "twitch": ("twitch.tv",),
    "soundcloud": ("soundcloud.com", "snd.sc"),
    "mixcloud": ("mixcloud.com",),
}
LABELS = {
    "nrk": "NRK Radio",
    "youtube": "YouTube",
    "twitch": "Twitch",
    "soundcloud": "SoundCloud",
    "mixcloud": "Mixcloud",
    "bt": "BT",
    "direct": "Nettstrøm",
}


class Invalid(ValueError):
    pass


def require(ok, msg="Ugyldig oppsett."):
    if not ok:
        raise Invalid(msg)


def provider(url):
    require(
        isinstance(url, str)
        and 1 <= len(url) <= 4096
        and not re.search(r"[\s\\\x00-\x1f\x7f]", url),
        "Skriv inn en gyldig nettadresse.",
    )
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise Invalid("Ugyldig nettadresse.") from None
    require(
        parsed.scheme in ("http", "https")
        and host
        and parsed.username is None
        and port != 0,
        "Bruk en http- eller https-lenke uten brukernavn og passord.",
    )
    for key, names in PROVIDERS.items():
        if any(host == name or host.endswith("." + name) for name in names):
            return key
    return "direct"


def minute(time):
    require(
        isinstance(time, str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", time),
        "Skriv klokkeslett i formatet TT:MM.",
    )
    return int(time[:2]) * 60 + int(time[-2:])


def intervals(slot):
    start, end = minute(slot["start"]), minute(slot["end"])
    require(start != end, "Fra og til må være forskjellige klokkeslett.")
    for day in slot["days"]:
        beginning = day * DAY + start
        yield beginning, beginning + (end - start) % DAY


def current(plan, now):
    local = now.astimezone(OSLO)
    m = local.weekday() * DAY + local.hour * 60 + local.minute
    for slot in plan["slots"]:
        if slot["enabled"] and any(
            a <= m < b or a <= m + WEEK < b for a, b in intervals(slot)
        ):
            return slot
    return None


def wanted(plan, now):
    slot = current(plan, now)
    return slot["source"] if slot else plan["fallback"]


def validate(data):
    require(isinstance(data, dict))
    require(type(data.get("enabled")) is bool)
    plan = {"enabled": data["enabled"], "sources": [], "slots": []}
    for field in ("sources", "slots"):
        items = data.get(field)
        require(
            isinstance(items, list) and len(items) <= 100,
            "Maks 100 strømmer og 100 tidsrom.",
        )
        seen = set()
        for item in items:
            require(isinstance(item, dict))
            key = item.get("id")
            require(
                isinstance(key, str)
                and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)
                and key not in seen
            )
            seen.add(key)
    names = {}
    for source in data["sources"]:
        key, name, url = source["id"], source.get("name"), source.get("url")
        require(
            isinstance(name, str) and 0 < len(name.strip()) <= 60,
            "Gi strømmen et navn.",
        )
        names[key] = name.strip()
        plan["sources"].append(
            {"id": key, "name": names[key], "url": url, "kind": provider(url)}
        )
    fallback = data.get("fallback")
    require(isinstance(fallback, str) and fallback in names, "Velg en standardstrøm.")
    plan["fallback"] = fallback
    occupied = {}
    for s in data["slots"]:
        sid, days = s.get("source"), s.get("days")
        require(isinstance(sid, str) and sid in names, "Velg en strøm til tidsrommet.")
        require(
            isinstance(days, list)
            and 0 < len(days) <= 7
            and all(type(d) is int and d in range(7) for d in days),
            "Velg minst én ukedag.",
        )
        require(type(s.get("enabled")) is bool)
        slot = {
            "id": s["id"],
            "source": sid,
            "days": sorted(set(days)),
            "enabled": s["enabled"],
            "start": s.get("start"),
            "end": s.get("end"),
        }
        for a, b in intervals(slot):
            if slot["enabled"]:
                for t in range(a, b):
                    if t % WEEK in occupied:
                        raise Invalid(
                            f"Tidsrommene for «{names[occupied[t % WEEK]]}» og "
                            f"«{names[sid]}» overlapper."
                        )
                    occupied[t % WEEK] = sid
        plan["slots"].append(slot)
    plan["slots"].sort(key=lambda s: s["start"])
    host, player = data.get("host", ""), data.get("player", "")
    require(isinstance(host, str) and isinstance(player, str))
    if host:
        try:
            addr = ipaddress.IPv4Address(host)
        except ValueError:
            raise Invalid(
                "Skriv inn IPv4-adressen til Home Assistant, f.eks. 192.168.1.20."
            ) from None
        require(
            not (
                addr.is_loopback
                or addr.is_unspecified
                or addr.is_multicast
                or addr.is_reserved
            ),
            "Skriv inn en adresse Sonos kan nå i lokalnettet.",
        )
    require(
        not player or re.fullmatch(r"media_player\.[a-z0-9_]+", player),
        "Ugyldig spiller.",
    )
    require(
        not plan["enabled"] or (player and host),
        "Velg Sonos-rom og fyll inn IP-adressen først.",
    )
    plan.update(host=host, player=player)
    return plan


def initial(demo=False):
    sources = [
        {"id": k, "name": name, "url": "https://radio.nrk.no/direkte/" + k}
        for k, name in NRK.items()
        if k in ("p1_hordaland", "p1_sogn_fjordane", "p2", "p3", "jazz")
    ]
    slots = []
    if demo:
        sources += [
            {
                "id": "lofi",
                "name": "Lofi Girl",
                "url": "https://www.youtube.com/watch?v=jfKfPfyJRdk",
            },
            {
                "id": "eslcs",
                "name": "ESL Counter-Strike",
                "url": "https://www.twitch.tv/eslcs",
            },
            {
                "id": "ballspark",
                "name": "Ballspark",
                "url": "https://www.bt.no/podcasts/100123/episode/128577",
            },
            {
                "id": "mezzo",
                "name": "Mezzo Valzer",
                "url": "https://soundcloud.com/giovannisarani/mezzo-valzer",
            },
            {
                "id": "cryptkeeper",
                "name": "Cryptkeeper",
                "url": "https://www.mixcloud.com/dholbach/cryptkeeper/",
            },
        ]
        slots = [
            {
                "id": key,
                "source": key,
                "start": start,
                "end": end,
                "days": days,
                "enabled": on,
            }
            for key, start, end, days, on in [
                ("p3", "07:00", "09:00", [0, 1, 2, 3, 4], True),
                ("lofi", "09:00", "15:30", [0, 1, 2, 3, 4], True),
                ("ballspark", "16:00", "17:00", [0, 3], True),
                ("eslcs", "18:00", "21:00", [4, 5], False),
            ]
        ]
    return validate(
        {
            "enabled": demo,
            "sources": sources,
            "slots": slots,
            "fallback": "p1_hordaland",
            "host": "192.168.1.20" if demo else "",
            "player": "media_player.stue" if demo else "",
        }
    )
