# Contributing

Start with a small, reproducible example. For timing bugs, include the tempo, the expected and actual timestamps, your operating system and Python version. A synthetic MIDI event sequence is ideal. Please leave out recordings, signed URLs, personal file paths and cache folders.

## Run the fast tests

```sh
python -m pip install mido pygame
python -m unittest discover -s tests -v
python main.py --help
```

These tests run without a display, sound card, network connection or model download after setup. For changes to transcription, install the full requirements and FFmpeg, then run the README demo with new output filenames. Check that the CSV contains note 69 and the MIDI file opens.

## Send a change

Branch from main, include a failing regression test for a bug when possible, and keep changes focused. In your pull request, describe what changed, how to reproduce it and what you tested. If you change the CSV format or command-line options, update the examples in the README.

Useful areas for contributions include sustain-pedal support, audio device latency measurements and setup notes from other platforms.
