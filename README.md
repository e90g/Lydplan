# Lydplan

Lokal Home Assistant-app for Sonos. Les [installasjon og bruk](DOCS.md) først.

## Utvikling

Appen kjører med Python 3.12, FFmpeg med libmp3lame, Node.js 22 og pakkene i `requirements.txt`. Dockerfile setter opp dette automatisk under installasjonen i Home Assistant. Kjør utviklingsversjonen fra mappen med `config.yaml`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m app --demo --port 3000
```

Åpne http://localhost:3000/ på testmaskinen. Demoen har eksempeldata i minnet, har ingen autentisering og sender ingen nettverksforespørsler til kildene eller Home Assistant. Bruk bare på et privat testnett. Alle som når demoen, ser og kan endre de samme eksempeldataene. De nullstilles når prosessen starter på nytt.

I normal drift starter Supervisor `python -m app`. Det krever Supervisor-token, Ingress og skrivbar `/data`. Administrasjonsporten 8099 er kun for Ingress. Port 8765 tilbyr lyd og en helsesjekk. Planen bruker `Europe/Oslo`. Lydkildene får ferske lenker når de startes. Sonos får en fast lokal adresse for hver avspillingsøkt.

- `app/plan.py` validerer strømmer, rom og ukeplan og velger riktig kilde.
- `app/audio.py` henter medielenker og konverterer lyd til MP3.
- `app/radio.py` overvåker inngående lyd og Sonos og bytter til standardstrømmen ved brudd.
- `app/__main__.py` leverer det norske grensesnittet, validerer endringer og lagrer planen.
- `tests/` er lokale tester uten tilkobling til eksterne tjenester. HTTP-testene trenger lokale nettverksporter. Testen av MP3 krever FFmpeg.

Brukergrensesnittet inkluderer DM Sans og ikoner fra Lucide. Lisensene følger med i `app/static/`.
