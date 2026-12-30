# KeysVideoToNotes

[![Tests](https://github.com/DucklyBuck/KeysVideoToNotes/actions/workflows/tests.yml/badge.svg)](https://github.com/DucklyBuck/KeysVideoToNotes/actions/workflows/tests.yml)
[MIT license](LICENSE) · [Report a bug](https://github.com/DucklyBuck/KeysVideoToNotes/issues/new) · [Contribute](CONTRIBUTING.md)

Turn a recording into **editable MIDI** and a **CSV of note timings**. Watch notes fall onto a piano keyboard as the recording plays, or export the files without opening a window.

![KeysVideoToNotes showing a single 440 Hz calibration tone approaching the A4 key](docs/player.png)

## Try it with one note

Use Python 3.10 and FFmpeg on your PATH. On Windows install FFmpeg with `winget install Gyan.FFmpeg` and reopen your terminal. On macOS use `brew install ffmpeg`. On Ubuntu use `sudo apt install ffmpeg python3-tk`.

```sh
git clone https://github.com/DucklyBuck/KeysVideoToNotes.git
cd KeysVideoToNotes
python -m venv .venv
```

Activate the environment with `.venv\Scripts\Activate.ps1` in Windows PowerShell or `source .venv/bin/activate` in macOS/Linux shells. Use `python3.10` to create it if needed.

```sh
python -m pip install -r requirements.txt
python main.py --demo --no-play --midi tone.mid --csv tone.csv
```

The demo generates a short 440 Hz tone locally. Look for MIDI note **69** (A4) lasting about one second. This checks that the pipeline works on your machine. It does not measure transcription accuracy on music. Run `python main.py --demo` to see it. Keep the volume low for the test tone.

## Use your own files

| Goal | Command |
| --- | --- |
| Pick a recording | `python main.py` |
| Watch a video’s audio as notes | `python main.py "my recording.mp4"` |
| Export without playback | `python main.py take.wav --no-play --midi take.mid --csv take.csv` |
| Inspect existing MIDI | `python main.py take.mid --csv timing.csv` |
| Delay the display by 100 ms | `python main.py take.wav --offset 0.1` |

**Space** pauses or resumes. **Esc** exits. Raise the offset if notes light up before you hear them. The offset affects only playback. New exports require unused filenames and an existing output directory.

Already have a MIDI file? The MIDI-to-CSV command only requires `python -m pip install mido pygame`. It skips FFmpeg, inference and playback.

## Understanding the output

FFmpeg extracts mono audio. [Basic Pitch](https://github.com/spotify/basic-pitch) estimates the notes. Mido converts MIDI ticks to seconds using the tempo map. Pygame draws the keyboard and plays the recording.

Each CSV row contains `midi_note,start_seconds,duration_seconds`. The parser pairs repeated note events in arrival order within each MIDI channel. Durations end at note-off, so they do not include sustain pedal effects. Notes without a matching end are omitted. For finer editing use the MIDI file, which retains information such as velocity.

Try a clean single-instrument recording first. Drums, dense mixes and background noise can cause extra or missing notes. The player does not isolate instruments or generate sheet music.

## Privacy and troubleshooting

- Local files are processed on your machine. An HTTP(S) source invokes yt-dlp and contacts the media host. Only use material you have permission to process.
- The `cache/` folder beside the script retains extracted audio and MIDI. Delete it with the player closed to reclaim space or refresh an unchanged URL. Keep local paths, private links and recordings out of bug reports.
- If FFmpeg is missing, check `ffmpeg -version` in the same terminal. For file picker issues, pass a file path directly. For a machine without a display or audio device, use `--no-play`.
- If model setup fails, check your Python version and run `python -m pip check` in the virtual environment. The Windows demo was tested with Python 3.10 and ONNX Runtime. CI covers the lightweight parser and CLI on Windows and Linux.

## License

[MIT](LICENSE) © Arthur Pedan. Dependencies and input media retain their own licenses.
