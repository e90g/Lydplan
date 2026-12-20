# Lydplan for Sonos

Lydplan spiller én strøm om gangen i ett Sonos-rom eller i en eksisterende gruppe. Velg hvilken strøm som skal spille til vanlig, og legg inn unntak i ukeplanen. Planen følger norsk tid og håndterer sommer- og vintertid.

## Oppdater fra 1.0.0 til 1.1.0

Kopier innholdet i den nye `lydplan`-mappen over filene i den eksisterende mappen for lokale apper. Velg **Se etter oppdateringer** i appbutikken, åpne Lydplan og velg **Oppdater**. Behold den eksisterende installasjonen. Ukeplan, spiller og strømmer ligger i appens eget dataområde og leses inn igjen ved oppstart.

SoundCloud og Mixcloud gjenkjennes automatisk fra lenken, også for tidligere lagrede strømmer. Du trenger ingen ekstra integrasjon i Home Assistant.

## Installer i Home Assistant

Du trenger Home Assistant OS med appbutikk, en maskin med 64-bits ARM eller x86 og [Sonos-integrasjonen](https://www.home-assistant.io/integrations/sonos/). Kontroller først at Home Assistant kan styre høyttaleren. Installasjonen laster ned avhengigheter fra nettet. Home Assistant Container uten Supervisor har ingen appbutikk.

1. Pakk ut ZIP-filen på datamaskinen. Kopier hele mappen `lydplan` til Home Assistants mappe for lokale apper, for eksempel via **Samba share**. I nyere versjoner heter mappen `local_apps`. I eldre versjoner heter den `addons`. Kontroller at filen ligger i `/local_apps/lydplan/config.yaml` eller `/addons/lydplan/config.yaml`. Unngå en ekstra mappe rundt `lydplan`.
2. Gå til **Innstillinger → Apper → Installer app**. På eldre versjoner heter dette **Tillegg → Tilleggsbutikk**. Åpne menyen med tre prikker og velg **Se etter oppdateringer**. Last inn siden på nytt.
3. Finn **Lydplan** under lokale apper. Velg **Installer**, vent til byggingen er ferdig og velg **Start**. Aktiver gjerne **Start ved oppstart** og **Watchdog**.
4. Åpne webgrensesnittet. Trykk **Velg spiller**, velg Sonos-rommet og skriv inn den lokale IPv4-adressen til maskinen som kjører Home Assistant, for eksempel `192.168.1.20`. Velg gruppens hovedspiller for en Sonos-gruppe. Listen viser alle mediespillerne dine.
5. Trykk **Lagre**. Velg standardstrøm og opprett eventuelle tidsrom. Sjekk volumet i Sonos. Trykk så på den runde avspillingsknappen for å starte. Lydplan endrer ikke volumet.

Du kan også følge [Home Assistants veiledning for lokale apper](https://developers.home-assistant.io/docs/apps/tutorial/). Lydplan bruker Home Assistants innebygde tilgang til spillerne. Du trenger ingen egen API-nøkkel.

## Velg P1-distrikt og ukeplan

**NRK P1 Hordaland** og **NRK P1 Sogn og Fjordane** ligger klare under **NRK P1 · Distrikt**. Hordaland er forhåndsvalgt som standardstrøm. Begge kan brukes i alle tidsrom og som standardstrøm. Distriktskanalene kan sende samme riksprogram utenom lokalsendingene.

Slik får du Sogn og Fjordane om morgenen og Hordaland resten av døgnet.

1. Velg **Ukeplan → Standardstrøm → NRK P1 Hordaland**, og lagre.
2. Velg **Nytt tidsrom → NRK P1 Sogn og Fjordane**.
3. Velg mandag til fredag og sett **Fra** til 07:00 og **Til** til 09:00. Lagre.

Fra kl. 09:00 går appen tilbake til Hordaland. Du kan opprette flere tidsrom, slå dem av og på med bryteren og endre eller slette dem med blyanten. Aktive tidsrom kan ikke overlappe. Ved 22:00–02:00 velger du dagen tidsrommet starter. Avspillingen følger høyttalerens buffer og kan ligge noen sekunder etter klokken.

**Pauseknappen i Lydplan** stopper automatisk avspilling til du starter den igjen. Stopp eller bytte av kilde i Sonos-appen alene kan få Lydplan til å starte avspillingen igjen. Pause lagres også ved omstart. Lydplan er avslått ved første installasjon.

## Legg til strømmer

Åpne **Strømmer → Ny strøm**. Gi strømmen et navn og lim inn en offentlig lenke, eller velg en kanal fra NRK. **Test lyd uten å spille på Sonos** sjekker at appen mottar og konverterer lyd. Denne testen endrer ikke hva som spiller i rommet.

| Kilde | Hvilken lenke kan jeg bruke? |
| --- | --- |
| NRK Radio | Hurtigvalgene eller en direktelenke som `https://radio.nrk.no/direkte/p1_sogn_fjordane`. |
| SoundCloud | En offentlig låt, et album eller en spilleliste. Eksempler er `https://soundcloud.com/artist/lat` og `https://soundcloud.com/artist/sets/liste`. Hvis en kort delingslenke ikke virker, kopier hele nettadressen fra nettleseren. |
| Mixcloud | En publisert miks, en spilleliste eller en direktesending. Bruk `https://www.mixcloud.com/dj/miks/`, `https://www.mixcloud.com/dj/playlists/liste/` eller `https://www.mixcloud.com/live/kanalnavn/`. |
| Twitch | En offentlig kanal som er på lufta, for eksempel `https://www.twitch.tv/eslcs`. |
| YouTube | En åpen video eller direktesending. YouTube kan kreve innlogging eller avvise enkelte nettverk. |
| BT | En åpen episode fra `bt.no/podcasts/…/episode/…`, en side med en åpen lyd- eller videokilde eller en direkte medielenke. Vanlige tekstsaker, lukkede spillere og abonnementsepisoder støttes ikke. |
| Nettstrøm | En direkte HTTP- eller HTTPS-strøm med lyd, for eksempel MP3, AAC eller HLS. |

For **SoundCloud og Mixcloud** kan du velge den lagrede lenken i **Nytt tidsrom** eller **Standardstrøm**. Spillelister spilles i rekkefølge. Når ett spor er utilgjengelig, prøver appen neste. Det kan bli en kort pause mens neste spor hentes. Når et opptak eller en hel liste er ferdig, starter det fra begynnelsen så lenge samme kilde er valgt. Hvis en planlagt Mixcloud Live-kanal er frakoblet, spiller standardstrømmen mens appen prøver på nytt.

Bruk lenker du har rett til å spille. Appen er til privat bruk på hjemmenettet. Den bruker ingen innloggingskapsler og omgår ikke betalingsmurer, geografiske sperrer eller kopibeskyttelse. Se [NRKs bruksvilkår](https://psapi.nrk.no/documentation/readme.md). Endringer hos tjenestene kan kreve en oppdatering av Lydplan eller yt-dlp.

## Hvis lyden stopper

- **En planlagt sending faller ut.** Lydplan prøver standardstrømmen og forsøker å hente den planlagte sendingen på nytt etter 10, 20, 40, 80 og deretter 120 sekunder mellom forsøkene. Den bytter tilbake når den mottar lyd, hvis tidsrommet fortsatt gjelder. En strøm får opptil 45 sekunder til å starte. Etter oppstart regnes 18 sekunder uten data som brudd.
- **Standardstrømmen svikter også.** Appen fortsetter å prøve. Det kan være stille til en av kildene svarer. Velg gjerne en stabil radiokanal som standard.
- **Et opptak spilles ferdig.** Appen forsøker å starte det fra begynnelsen så lenge planen tilsier at det skal spille. Tilpass tidsrommet om du vil unngå gjentakelse.
- **Sonos henter ikke lyd.** Prøv lydtesten på en NRK-kanal, kontroller spiller, volum, IP-adresse og at Sonos når Home Assistant på TCP-port 8765. Behold portmappingen 8765 til 8765. Reserver gjerne adressen i ruteren. Appen kontrollerer forbindelsen omtrent hvert sjuende sekund og venter minst 20 sekunder mellom startkommandoene.
- **Feil ved installasjon.** Kontroller mappestrukturen, ledig diskplass og at port 8765 er ledig. Se loggen for Lydplan og Supervisor.

## Personvern og nettverk

Lydplan sender en lokal MP3-strøm på 160 kbit/s til Sonos. Den lagrer ukeplanen og lenkene i appens private `/data/plan.json`. Innstillingene vises gjennom Home Assistant Ingress. Den separate lydporten bruker en tilfeldig adresse per avspillingsøkt. Alle som kjenner denne adressen og kan nå porten, kan lytte mens økten varer. Hold port 8765 på det lokale nettet. Ikke videresend den fra internett. Bruk bare medielenker fra kilder du stoler på.
