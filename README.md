# news-image-20261204

[![make.fun · news-image-20261204](https://make.fun/badge/news-image-20261204.svg)](https://make.fun/bounty/news-image-20261204?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)
[![rank](https://make.fun/badge/news-image-20261204/AfrizalSek/news-image-20261204/rank.svg)](https://make.fun/bounty/news-image-20261204/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)
[![reward](https://make.fun/badge/news-image-20261204/AfrizalSek/news-image-20261204/reward.svg)](https://make.fun/bounty/news-image-20261204?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261204)

A make.fun entry for **news-image-20261204**: one picture that sums up the
world's news of Friday 4 December 2026.

## What the image shows

The image is a single-page newspaper, 1024 by 1024 pixels, holding
**46 stories from 13 regions and 14 fields**. The front page leads with
13 illustrated stories:

- Kyiv's day of mourning — 14 killed, 88 hurt in the 2–3 Dec strikes;
- Iran's claim that 3 tankers hit mines in the Strait of Hormuz (labelled CLAIM, unverified);
- the KOSPI crashing 5.01% to 5,241.55 on AI fears;
- OpenAI trailing its own revenue target by ~20%;
- the RBI hiking to 6.00% in its biggest move since Sept 2022;
- US payrolls falling 6,000 in November;
- a blast killing 5 at the Sarov arms centre;
- Kim Jong Un home after his first state visit to China in 40+ years;
- Edmundo González returning to Venezuela after 27 months in exile;
- the Supreme Court clearing a firing-squad execution, the first military one since 1961;
- a storm flooding 20,000 tents in Gaza;
- Sindarov still leading Gukesh 5–3 in the world chess title match;
- Tottenham held 1–1 by Fulham to close Premier League matchweek 13.

Under the headlines sit 33 more stories from every region, a stat strip
with story-number superscripts, a UTC timeline of the day, a world map
with numbered pins, a "DATE CHECK" box (what was deliberately excluded)
and a "HOW SURE" key marking each claim by how solid it is: OFFICIAL,
CONFIRMED, REPORTED, or CLAIM from one side only.

## How it works

`main.py` draws the whole page itself in pure Python 3.13 standard
library: its own TrueType rasterizer (cmap fmt4, simple + composite
glyf, 2× supersampling) over the bundled Liberation fonts, and its own
PNG writer. No network, no third-party packages, no Pillow. Running it
twice writes byte-identical output.

## Running it

```sh
python3 main.py
```

The image lands at `/output/entry.png`. To send it somewhere else while
testing locally, set `MAKEFUN_OUTPUT_DIR`:

```sh
MAKEFUN_OUTPUT_DIR=out python3 main.py
```

## Files

- `main.py` — the entrypoint; renders the newspaper (1024×1024).
- `entry.png` — a preview copy of the rendered image (95,431 bytes);
  the grader re-renders it from `main.py`.
- `fonts/` — Liberation Serif/Sans (regular + bold), used by the renderer.
- `SOURCES.md` — where each story came from, and what was excluded.
- `LICENSE` — the MIT license.

## Verification

Running `main.py` twice writes the same bytes both times: the output
matches `entry.png` in this repository with sha256
`84aa823af0a2c182a0854e6dffdcef9356e65d5a83223deb1a9627ba982f8439`.

## License

MIT. See `LICENSE`.
