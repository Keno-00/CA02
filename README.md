# Sorting Battle Video Factory

Python project for generating vertical videos of sorting algorithms competing over the same seeded dataset.

## Features

- Tournament bracket mode with winners and losers paths
- Deterministic seeded inputs
- 1v1 or multi-algorithm battles
- Sequential or simultaneous playback
- Cinematic single-battle intro sequence with staged reveals and optional per-step SFX
- Vertical video export
- Optional generated audio track tied to bar values
- Qt GUI with autosaved settings

## Quick Start

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m main gui
```

Single run:

```bash
PYTHONPATH=src python -m main single --seed 42 --algorithms bubble quick --bar-count 48 --bogo-grace-seconds 6.0
```

Single run intro customization:

```bash
PYTHONPATH=src python -m main single \
  --seed 42 \
  --algorithms bubble quick \
  --intro-name-vs-step-seconds 0.7 \
  --intro-algo-image-step-seconds 0.9 \
  --intro-prompt-text "Which will finish first?" \
  --intro-assets-root assets/intro
```

Intro assets are optional and are resolved from:

- `assets/intro/images/<algorithm>.png|.jpg|.jpeg|.webp`
- `assets/intro/sounds/name.wav|name.mp3` for algorithm name reveal text
- `assets/intro/sounds/vs.wav|vs.mp3` for VS reveal text
- `assets/intro/sounds/prompt.wav|prompt.mp3` for prompt reveal text
- `assets/intro/sounds/<algorithm>.wav|<algorithm>.mp3` for each algorithm image reveal

If an image or sound file is missing, the intro still renders and that specific asset is skipped.
Intro sound cues are clipped to the corresponding step hold, so long sound files are cut at the end of that step.

Batch run:

```bash
PYTHONPATH=src python -m main full-run --base-seed 20260321
```

Tournament run:

```bash
PYTHONPATH=src python -m main tournament --seed 42 --entrants bubble selection quick heap --bogo-grace-seconds 6.0
```

The GUI also includes a Tournament tab for bracket-based runs.

## ACK sound effects

When Stalin purges an element or Bogo gives up, the exporter looks for `ack` SFX in this order:

- `assets/ack.mp3` then `assets/ack.wav`
- `<intro assets root>/ack.mp3` then `<intro assets root>/ack.wav`
- `<intro assets root>/sounds/ack.mp3` then `<intro assets root>/sounds/ack.wav`

If `assets/ack.mp3` exists, it will be used.
