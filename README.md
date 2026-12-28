# Pixeluhr

A child-friendly web interface for an Ulanzi TC001 pixel clock running AWTRIX 3 (0.98), made for a phone on the home
Wi-Fi: clips, effects, drawing, messages, sounds, a countdown timer and a parents' area with quiet hours.

![Clips, effects, drawing and timer on a phone](docs/screenshot.png)

The page is in German if the browser is set to German, and in English otherwise.

## Run it locally

    cp -n .env.example .env
    uv run --env-file .env uvicorn app.main:create_app --factory --port 8090

Then open <http://localhost:8090>. To reach it from other devices, add `--host 0.0.0.0`. Tests: `uv run pytest`

## Raspberry Pi (Docker)

    cp .env.example .env    # adjust PORT and TZ
    docker compose up -d --build

Data is kept in the Docker volume `daten`. If you mount a folder instead (`./data:/data`), it must belong to user 1000,
otherwise nothing can be saved: `sudo chown -R 1000:1000 data`

On an iPhone, open `http://<raspi>:8090` in Safari → Share → Add to Home Screen.

## Timer from Home Assistant

    # configuration.yaml
    rest_command:
      pixeluhr_timer:
        url: http://<raspi>:8090/api/timer
        method: post
        timeout: 30
        content_type: application/json
        payload: '{"seconds": {{ seconds }}, "minutes_only": {{ minutes_only | default(false) | tojson }}, "melody": {{ melody | default("sieg") | tojson }}, "lang": {{ lang | default("en") | tojson }}}'
      pixeluhr_stop:
        url: http://<raspi>:8090/api/timer
        method: delete

    # action in an automation
    - action: rest_command.pixeluhr_timer
      data:
        seconds: 600        # 5 to 5940
        minutes_only: true  # optional: show seconds only in the last minute
        melody: burg        # optional: sound at the end, null = none
        lang: de            # optional: language of the final message, en or de

The timer replaces whatever is running, including endless effects. The ids of the melodies are in `app/melodies.py`.

## Good to know

- The clock is found via mDNS (`_awtrix._tcp`), even after its address changes. For that, server and clock must be on
  the same network, and the container runs with `network_mode: host`. Otherwise set `CLOCK_URL`.
- Several clocks: the first one found is remembered. Pick another one in the Parents tab under "Connection to the
  clock". The clock's user name and password go there too, if it has one (stored in plain text in `data/daten.json`).
- The countdown is uploaded as a GIF and played by the clock, so slow Wi-Fi does not make it stutter.
- Parents' password: set it on first opening the Parents tab, or in advance with `ELTERN_PASSWORT`.
  Forgotten? Set `password` to `null` in `data/daten.json` and restart.
- It only protects the settings of this page. The clock itself stays reachable on the Wi-Fi.
- Only run this on your home network, do not expose it to the internet.
- Most small clips come from the LaMetric gallery, so the server needs internet access for them.

## Translations

All texts are in `static/i18n/en.json` and `static/i18n/de.json`. English is the fallback for missing texts.

## License and origins

- The code is under the [MIT License](LICENSE). Animations, melodies and effect previews were made for this project
  (except for the tune of "Happy Birthday", which is in the public domain). `uv run python -m tools.previews` draws the
  previews; the real effects on the clock look a little different.
- Icons: [Lucide](https://lucide.dev), ISC and MIT License, see [static/icons-LICENSE.txt](static/icons-LICENSE.txt).
- Clips from the LaMetric gallery are not included. The server loads them on demand, the rights belong to their creators.
- This is a private, unofficial project. It is not affiliated with Ulanzi, AWTRIX or LaMetric.
