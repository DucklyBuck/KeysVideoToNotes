# keys-video-to-notes

Video in, falling-notes piano out. That's it.

## Install

1. **ffmpeg** (must be on PATH; open a new terminal afterwards)
   - Windows: `winget install Gyan.FFmpeg`
   - macOS: `brew install ffmpeg` · Linux: `sudo apt install ffmpeg`
2. **Python packages** (basic-pitch, yt-dlp, pygame, mido):
   ```
   pip install -r requirements.txt
   ```
   yt-dlp is run as `python -m yt_dlp`, so it doesn't need to be on PATH. Keep it fresh with `pip install -U yt-dlp` when URLs stop working.

## Run

```
python main.py                      # file picker; Cancel = 10 s sample clip
python main.py song.mp4             # local video/audio
python main.py "https://youtu.be/…" # anything yt-dlp supports (YouTube, TikTok, IG, …)
python main.py song.mp4 --offset 0.1  # notes hit before you hear them? raise this (seconds)
```

Esc or closing the window quits. The first run on a file transcribes it (a few seconds per minute of audio); after that, `cache/` makes it instant. Delete `cache/` to force a re-transcribe.

## Sample

The sample is the first 10 s of Satie's *Gymnopédie No. 1*, performed by Kevin MacLeod
(CC BY 3.0, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Gymnopedie_No._1_(ISRC_USUAN1100787).mp3)). It downloads automatically on first use.
