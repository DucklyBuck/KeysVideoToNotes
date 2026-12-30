"""Transcribe authorized media or inspect an existing MIDI file."""
import argparse
import csv
from collections import defaultdict, deque
from pathlib import Path
import tempfile
import math
import wave
import struct
import hashlib
import os
import shutil
import subprocess
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import mido
import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache")
W, H = 1280, 720
KEYBOARD_H = 130
HIT_Y = H - KEYBOARD_H
FALL_TIME = 2.5  # seconds a note takes from top of screen to the hit line
PPS = HIT_Y / FALL_TIME
BLACK = {1, 3, 6, 8, 10}  # pitch classes of black keys


def run(cmd):
    print("Running", Path(cmd[0]).stem, "...")
    subprocess.run(cmd, check=True)


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg not found on PATH. Install it (see README) and open a new terminal.")
    return exe


def prepare(source):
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
    d = os.path.join(CACHE, hashlib.sha1(f"v2|{key}".encode()).hexdigest()[:16])
    os.makedirs(d, exist_ok=True)
    wav, mid = os.path.join(d, "audio.wav"), os.path.join(d, "notes.mid")
    if all(os.path.isfile(f) and os.path.getsize(f) for f in (wav, mid)):
        print("Using cached transcription:", d)
        return wav, mid

    if not os.path.isfile(wav) or not os.path.getsize(wav):
        ffmpeg = find_ffmpeg()
        with tempfile.TemporaryDirectory(dir=d) as tmp:
            media = source
            if is_url:
                run([sys.executable, "-m", "yt_dlp", "--ignore-config", "-f", "bestaudio/best",
                     "--no-playlist", "-o", os.path.join(tmp, "download.%(ext)s"), source])
                files = list(Path(tmp).glob("download.*"))
                if len(files) != 1:
                    raise ValueError("Expected one media file from the URL.")
                media = str(files[0])
            partial = os.path.join(tmp, "audio.wav")
            run([ffmpeg, "-nostdin", "-loglevel", "error", "-i", media,
                 "-vn", "-ac", "1", "-ar", "16000", partial])
            os.replace(partial, wav)

    print("Transcribing with basic-pitch (first run only)...")
    from basic_pitch.inference import predict  # slow import, only when needed
    _, midi_data, _ = predict(wav)
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        partial = os.path.join(tmp, "notes.mid")
        midi_data.write(partial)
        os.replace(partial, mid)
    return wav, mid


def parse_midi(path):
    """-> sorted list of (note_number, start_sec, duration_sec)."""
    notes, on, t = [], defaultdict(deque), 0.0
    for msg in mido.MidiFile(path):  # iterating a MidiFile yields delta times in seconds
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            on[msg.channel, msg.note].append(t)
        elif msg.type in ("note_off", "note_on"):
            queue = on[msg.channel, msg.note]
            if queue:
                start = queue.popleft()
                notes.append((msg.note, start, t - start))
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
    font = pygame.font.Font(None, 24)
    small = pygame.font.Font(None, 20)
    pygame.display.set_caption(f"Keys - {title}")
    clock = pygame.time.Clock()
    pygame.mixer.music.load(wav)

    lo, hi = min(n[0] for n in notes), max(n[0] for n in notes)
    if hi - lo < 24:
        center = (lo + hi) // 2
        lo, hi = max(0, center - 12), min(127, center + 12)
    keys = key_layout(lo, hi)
    end_t = max(s + d for _, s, d in notes) + 1.0
    t0 = time.perf_counter() + FALL_TIME  # lead-in so the first notes fall from the top
    started = False
    paused_at = None
    first = 0

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                pygame.quit()
                return
            if e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE:
                if paused_at is None:
                    paused_at = time.perf_counter()
                    if started:
                        pygame.mixer.music.pause()
                    pygame.display.set_caption(f"Paused | {title} | Space to resume")
                else:
                    t0 += time.perf_counter() - paused_at
                    paused_at = None
                    if started:
                        pygame.mixer.music.unpause()
                    pygame.display.set_caption(f"Keys - {title}")
        if paused_at is not None:
            clock.tick(30)
            continue
        now = time.perf_counter()
        if not started and now >= t0:
            pygame.mixer.music.play()
            t0 = time.perf_counter()  # audio clock origin = moment play() was issued
            started = True
        t = now - t0 - offset
        if started and t > end_t and not pygame.mixer.music.get_busy():
            pygame.quit()
            return

        screen.fill((14, 22, 36))
        for n, (rect, black) in keys.items():
            if not black:
                color = (43, 61, 82) if n % 12 == 0 else (23, 36, 54)
                pygame.draw.line(screen, color, (rect.left, 0), (rect.left, HIT_Y))
        for beat in range(1, 6):
            y = HIT_Y - round(beat * PPS / 2)
            pygame.draw.line(screen, (30, 45, 64), (0, y), (W, y))
        screen.set_clip((0, 0, W, HIT_Y))
        active = set()
        while first < len(notes) and sum(notes[first][1:]) < t:
            first += 1
        for index in range(first, len(notes)):
            n, s, d = notes[index]
            if s > t + FALL_TIME:
                break
            if s + d < t:
                continue
            if s <= t:
                active.add(n)
            rect, black = keys[n]
            bottom = HIT_Y - (s - t) * PPS
            top = bottom - d * PPS
            color = (168, 141, 255) if black else (83, 222, 200)
            pygame.draw.rect(screen, color, (rect.x + 1, top, rect.w - 2, max(2, min(bottom, HIT_Y) - top)), border_radius=4)

        screen.set_clip(None)
        for black_pass in (False, True):
            for n, (rect, black) in keys.items():
                if black != black_pass:
                    continue
                lit = n in active
                if black:
                    pygame.draw.rect(screen, (168, 141, 255) if lit else (13, 20, 33), rect, border_radius=3)
                else:
                    pygame.draw.rect(screen, (83, 222, 200) if lit else (239, 244, 250), rect)
                    pygame.draw.rect(screen, (60, 60, 60), rect, 1)
                    if n % 12 == 0 and rect.width >= 24:
                        label = small.render(f"C{n // 12 - 1}", True, (42, 62, 86))
                        screen.blit(label, label.get_rect(center=(rect.centerx, H - 17)))
        pygame.draw.line(screen, (83, 222, 200), (0, HIT_Y), (W, HIT_Y), 3)
        pygame.draw.rect(screen, (10, 16, 28), (0, 0, W, 44))
        screen.blit(font.render("KeysVideoToNotes", True, (238, 245, 255)), (18, 14))
        elapsed = max(0, int(t))
        status = f"{elapsed // 60:02}:{elapsed % 60:02}      SPACE  Pause      ESC  Exit"
        text = small.render(status, True, (185, 205, 224))
        screen.blit(text, (W - text.get_width() - 18, 16))
        pygame.display.flip()
        clock.tick(120)


def pick_file():
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    path = filedialog.askopenfilename(title="Pick an audio or video file")
    root.destroy()
    return path


def demo_tone():
    """Generate a single 440 Hz calibration tone locally."""
    base = Path(CACHE)
    base.mkdir(parents=True, exist_ok=True)
    path = base / "calibration-440.wav"
    if not path.exists():
        with wave.open(str(path), "wb") as out:
            out.setparams((1, 2, 16000, 0, "NONE", ""))
            samples = (int(16000 * math.sin(2 * math.pi * 440 * i / 16000)
                           * min(1, i / 160, (16000 - i) / 160))
                       for i in range(16000))
            out.writeframes(bytes(4000) + struct.pack("<16000h", *samples) + bytes(8000))
    return str(path)


def export_notes(path, notes):
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["midi_note", "start_seconds", "duration_seconds"])
        for pitch, start, duration in notes:
            writer.writerow([pitch, f"{start:.6f}", f"{duration:.6f}"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("source", nargs="?", help="audio, video, URL, or a MIDI file for CSV export")
    group.add_argument("--demo", action="store_true", help="generate a local 440 Hz test tone")
    ap.add_argument("--midi", type=Path, help="save a new MIDI file")
    ap.add_argument("--csv", type=Path, help="save note timings to a new CSV file")
    ap.add_argument("--no-play", action="store_true", help="skip the playback window")
    ap.add_argument("--offset", type=float, default=0.05, help="visual delay in seconds (default 0.05)")
    a = ap.parse_args()
    if not math.isfinite(a.offset):
        ap.error("Offset must be a finite number.")
    if not a.source and not a.demo and a.no_play:
        ap.error("Provide a source or --demo for headless use.")
    for output, extensions in [(a.midi, (".mid", ".midi")), (a.csv, (".csv",))]:
        if output:
            if output.suffix.lower() not in extensions:
                ap.error(f"Expected {extensions[0]} output: {output}")
            if output.exists() or output.is_symlink():
                ap.error(f"Refusing to overwrite {output}. Choose a new filename.")
            if not output.parent.is_dir():
                ap.error(f"Output directory does not exist: {output.parent}")
    source = demo_tone() if a.demo else a.source or pick_file()
    if not source:
        return
    midi_input = Path(source).suffix.lower() in (".mid", ".midi") and not source.startswith(("http://", "https://"))
    if midi_input:
        if not a.csv or a.midi:
            ap.error("For MIDI input use --csv notes.csv without --midi.")
        mid = source
    else:
        wav, mid = prepare(source)
    notes = parse_midi(mid)
    if not notes:
        ap.error("No notes detected. Try a clearer recording or check the MIDI file.")
    if a.midi:
        with open(mid, "rb") as src, a.midi.open("xb") as dst:
            shutil.copyfileobj(src, dst)
        print("Saved MIDI:", a.midi)
    if a.csv:
        export_notes(a.csv, notes)
        print("Saved CSV:", a.csv)
    print(f"Detected notes: {len(notes)} | MIDI: {mid}")
    if not a.no_play and not midi_input:
        play(wav, notes, a.offset, "Online media" if "://" in source else os.path.basename(source))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Media conversion failed (exit {exc.returncode}). Check the input and tool installation.")
    except (OSError, ValueError, ImportError, EOFError, pygame.error) as exc:
        sys.exit(f"Could not process input: {exc or 'invalid or truncated file'}")
