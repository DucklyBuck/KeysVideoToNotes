"""Video in, falling-notes piano animation out.

python main.py                  -> file picker (cancel = bundled sample clip)
python main.py <file-or-url>    -> that file / any yt-dlp URL
python main.py <src> --offset 0.1    -> delay notes more if they hit before you hear them
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import time

import mido
import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
# Satie, Gymnopedie No. 1, performed by Kevin MacLeod, CC BY 3.0 (Wikimedia Commons)
SAMPLE_URL = "https://upload.wikimedia.org/wikipedia/commons/2/2a/Gymnopedie_No._1_%28ISRC_USUAN1100787%29.mp3"
SAMPLE_SECONDS = 10

W, H = 1280, 720
KEYBOARD_H = 130
HIT_Y = H - KEYBOARD_H
FALL_TIME = 2.5  # seconds a note takes from top of screen to the hit line
PPS = HIT_Y / FALL_TIME
BLACK = {1, 3, 6, 8, 10}  # pitch classes of black keys


def run(cmd):
    print(">", " ".join(cmd))
    subprocess.run(cmd, check=True)


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg not found on PATH. Install it (see README) and open a new terminal.")
    return exe


def prepare(source, limit=None):
    """Return (wav_path, midi_path), both cached under cache/<hash>/."""
    is_url = source.startswith(("http://", "https://"))
    if is_url:
        key = source
    else:
        source = os.path.abspath(source)
        if not os.path.isfile(source):
            sys.exit(f"File not found: {source}")
        st = os.stat(source)
        key = f"{source}|{st.st_size}|{st.st_mtime}"
    d = os.path.join(CACHE, hashlib.sha1(f"{key}|{limit}".encode()).hexdigest()[:16])
    os.makedirs(d, exist_ok=True)
    wav, mid = os.path.join(d, "audio.wav"), os.path.join(d, "notes.mid")
    if os.path.exists(wav) and os.path.exists(mid):
        print("Using cached transcription:", d)
        return wav, mid

    if not os.path.exists(wav):
        media = source
        if is_url:
            run([sys.executable, "-m", "yt_dlp", "-f", "bestaudio/best", "--no-playlist",
                 "-o", os.path.join(d, "download.%(ext)s"), source])
            media = next(os.path.join(d, f) for f in os.listdir(d) if f.startswith("download."))
        cmd = [find_ffmpeg(), "-y", "-loglevel", "error", "-i", media, "-vn", "-ac", "1", "-ar", "16000"]
        if limit:
            cmd += ["-t", str(limit)]
        run(cmd + [wav])

    print("Transcribing with basic-pitch (first run only)...")
    from basic_pitch.inference import predict  # slow import, only when needed
    _, midi_data, _ = predict(wav)
    midi_data.write(mid)
    return wav, mid


def parse_midi(path):
    """-> sorted list of (note_number, start_sec, duration_sec)."""
    notes, on, t = [], {}, 0.0
    for msg in mido.MidiFile(path):  # iterating a MidiFile yields delta times in seconds
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            on.setdefault(msg.note, t)
        elif msg.type in ("note_off", "note_on"):
            if msg.note in on:
                start = on.pop(msg.note)
                notes.append((msg.note, start, max(t - start, 0.03)))
    return sorted(notes, key=lambda n: n[1])


def key_layout(lo, hi):
    """Map note -> (rect, is_black) for a keyboard spanning whole octaves around lo..hi."""
    lo, hi = lo - lo % 12, hi + (11 - hi % 12)
    whites = [n for n in range(lo, hi + 1) if n % 12 not in BLACK]
    ww = W / len(whites)
    keys, x = {}, 0.0
    for n in range(lo, hi + 1):
        if n % 12 in BLACK:
            bw = ww * 0.6
            keys[n] = (pygame.Rect(round(x - bw / 2), HIT_Y, round(bw), round(KEYBOARD_H * 0.62)), True)
        else:
            keys[n] = (pygame.Rect(round(x), HIT_Y, round(ww) + 1, KEYBOARD_H), False)
            x += ww
    return keys


def play(wav, notes, offset, title):
    pygame.mixer.pre_init(16000, -16, 1, 512)  # small buffer = low output latency
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption(f"Keys - {title}")
    clock = pygame.time.Clock()
    pygame.mixer.music.load(wav)

    keys = key_layout(min(n[0] for n in notes), max(n[0] for n in notes))
    end_t = max(s + d for _, s, d in notes) + 1.0
    t0 = time.perf_counter() + FALL_TIME  # lead-in so the first notes fall from the top
    started = False

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                pygame.quit()
                return
        now = time.perf_counter()
        if not started and now >= t0:
            pygame.mixer.music.play()
            t0 = time.perf_counter()  # audio clock origin = moment play() was issued
            started = True
        # ponytail: wall clock, not the audio clock; fine for songs of a few minutes,
        # re-anchor on mixer.music.get_pos() if long tracks drift.
        t = now - t0 - offset
        if started and t > end_t and not pygame.mixer.music.get_busy():
            pygame.quit()
            return

        screen.fill((18, 18, 24))
        active = set()
        for n, s, d in notes:
            if s > t + FALL_TIME:
                break
            if s + d < t:
                continue
            if s <= t:
                active.add(n)
            rect, black = keys[n]
            bottom = HIT_Y - (s - t) * PPS
            top = bottom - d * PPS
            color = (90, 160, 255) if black else (110, 220, 255)
            pygame.draw.rect(screen, color, (rect.x + 1, top, rect.w - 2, min(bottom, HIT_Y) - top), border_radius=4)

        for black_pass in (False, True):
            for n, (rect, black) in keys.items():
                if black != black_pass:
                    continue
                lit = n in active
                if black:
                    pygame.draw.rect(screen, (90, 160, 255) if lit else (20, 20, 20), rect, border_radius=3)
                else:
                    pygame.draw.rect(screen, (110, 220, 255) if lit else (235, 235, 235), rect)
                    pygame.draw.rect(screen, (60, 60, 60), rect, 1)
        pygame.draw.line(screen, (255, 80, 120), (0, HIT_Y), (W, HIT_Y), 3)
        pygame.display.flip()
        clock.tick(120)


def pick_file():
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    path = filedialog.askopenfilename(title="Pick a video (Cancel = sample clip)")
    root.destroy()
    return path


def main():
    ap = argparse.ArgumentParser(description="Video in, falling-notes piano out.")
    ap.add_argument("source", nargs="?", help="video/audio file or URL (default: file picker)")
    # default ~= measured mixer buffer (~40 ms) + device output latency
    ap.add_argument("--offset", type=float, default=0.05,
                    help="seconds to delay notes vs audio (raise if notes hit before you hear them)")
    a = ap.parse_args()

    source = a.source or pick_file()
    limit = None
    if not source:
        source, limit = SAMPLE_URL, SAMPLE_SECONDS
        print("No file picked, using sample: Satie - Gymnopedie No. 1 (first 10 s)")
    wav, mid = prepare(source, limit)
    notes = parse_midi(mid)
    if not notes:
        sys.exit("basic-pitch found no notes in that audio.")
    print(f"{len(notes)} notes, range {min(n[0] for n in notes)}-{max(n[0] for n in notes)}")
    play(wav, notes, a.offset, os.path.basename(source))


if __name__ == "__main__":
    main()
