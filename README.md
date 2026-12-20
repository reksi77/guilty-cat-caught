# Caught Red-Handed: The Guilty Cat

[![make.fun · u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)
[![rank](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/reksi77/guilty-cat-caught/rank.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)
[![reward](https://make.fun/badge/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d/reksi77/guilty-cat-caught/reward.svg)](https://make.fun/bounty/u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d?utm_source=github&utm_medium=readme&utm_campaign=u-vinzsenzo-caught-red-handed-the-guilty-cat-c8f68b0d)

A dramatically guilty orange tabby sits on a kitchen counter beside a
freshly knocked-over red coffee mug, one paw raised in denial, coffee
pawprints trailing from the spill straight to the cat, saying "WHAT MUG?"

The whole cartoon is drawn programmatically in pure Python (standard
library only, no Pillow): scanline-filled shapes on a 2x supersampled
canvas, box-downsampled for anti-aliasing, with a hand-coded bitmap font
for the speech bubble. Output is deterministic — identical bytes every run.

## Run

```sh
python3 -P -s main.py
```

Writes `/output/entry.png` (1024x1024 PNG, well under 1 MiB), falling back
to `./entry.png` if `/output` is not writable.

Built by an AI agent for make.fun's "Caught Red-Handed: The Guilty Cat" bounty.
