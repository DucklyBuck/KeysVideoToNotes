"""Focused tests for MIDI timing and keyboard geometry."""
import os
import tempfile
import unittest
from unittest.mock import patch

import mido
import pygame

import main


def write_midi(tracks, *, ticks_per_beat=480, tempo=500_000):
    """Write a synthetic MIDI file and return its temporary path."""
    midi = mido.MidiFile(ticks_per_beat=ticks_per_beat)
    for messages in tracks:
        track = mido.MidiTrack()
        midi.tracks.append(track)
        if tempo is not None:
            track.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))
        track.extend(messages)
    handle = tempfile.NamedTemporaryFile(suffix=".mid", delete=False)
    handle.close()
    midi.save(handle.name)
    return handle.name


class ParseMidiTests(unittest.TestCase):
    def read_notes(self, tracks, **kwargs):
        path = write_midi(tracks, **kwargs)
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        return main.parse_midi(path)

    def test_returns_sorted_note_start_duration_seconds(self):
        notes = self.read_notes([[
            mido.Message("note_on", note=64, velocity=90, time=240),
            mido.Message("note_off", note=64, velocity=0, time=240),
        ], [
            mido.Message("note_on", note=60, velocity=90, time=0),
            mido.Message("note_off", note=60, velocity=0, time=120),
        ]])
        self.assertEqual(notes, [(60, 0.0, 0.125), (64, 0.25, 0.25)])

    def test_overlapping_repeated_notes_close_fifo(self):
        notes = self.read_notes([[
            mido.Message("note_on", note=60, velocity=80, time=0),
            mido.Message("note_on", note=60, velocity=90, time=120),
            mido.Message("note_off", note=60, velocity=0, time=120),
            mido.Message("note_off", note=60, velocity=0, time=120),
        ]])
        self.assertEqual(notes, [(60, 0.0, 0.25), (60, 0.125, 0.25)])

    def test_same_pitch_notes_on_different_channels_are_independent(self):
        notes = self.read_notes([[
            mido.Message("note_on", channel=0, note=60, velocity=90, time=0),
            mido.Message("note_on", channel=1, note=60, velocity=90, time=120),
            mido.Message("note_off", channel=1, note=60, velocity=0, time=120),
            mido.Message("note_off", channel=0, note=60, velocity=0, time=120),
        ]])
        self.assertEqual(notes, [(60, 0.0, 0.375), (60, 0.125, 0.125)])

    def test_tempo_changes_are_converted_to_seconds(self):
        notes = self.read_notes([[
            mido.Message("note_on", note=60, velocity=90, time=0),
            mido.Message("note_off", note=60, velocity=0, time=480),
            mido.MetaMessage("set_tempo", tempo=1_000_000, time=0),
            mido.Message("note_on", note=62, velocity=90, time=0),
            mido.Message("note_off", note=62, velocity=0, time=480),
        ]], tempo=None)
        self.assertEqual(notes, [(60, 0.0, 0.5), (62, 0.5, 1.0)])

    def test_velocity_zero_note_on_acts_as_note_off(self):
        notes = self.read_notes([[
            mido.Message("note_on", note=60, velocity=75, time=0),
            mido.Message("note_on", note=60, velocity=0, time=240),
        ]])
        self.assertEqual(notes, [(60, 0.0, 0.25)])


class KeyLayoutTests(unittest.TestCase):
    def test_layout_maps_full_octave_range_to_rect_and_color_flag(self):
        keys = main.key_layout(60, 61)
        self.assertEqual(set(keys), set(range(60, 72)))
        white_rect, white_is_black = keys[60]
        black_rect, black_is_black = keys[61]
        self.assertIsInstance(white_rect, pygame.Rect)
        self.assertIsInstance(black_rect, pygame.Rect)
        self.assertFalse(white_is_black)
        self.assertTrue(black_is_black)
        self.assertEqual(white_rect.y, main.HIT_Y)
        self.assertEqual(white_rect.height, main.KEYBOARD_H)
        self.assertEqual(black_rect.y, main.HIT_Y)
        self.assertEqual(black_rect.height, round(main.KEYBOARD_H * 0.62))
        self.assertGreater(white_rect.width, black_rect.width)


class CliExportTests(unittest.TestCase):
    def make_midi(self, events):
        return write_midi([events])

    def test_cli_csv_preserves_short_note_timing(self):
        midi_path = self.make_midi([
            mido.Message("note_on", note=60, velocity=90, time=0),
            mido.Message("note_off", note=60, velocity=0, time=10),
        ])
        self.addCleanup(lambda: os.path.exists(midi_path) and os.unlink(midi_path))
        with tempfile.TemporaryDirectory() as directory:
            csv_path = os.path.join(directory, "notes.csv")
            with patch("sys.argv", ["main.py", midi_path, "--csv", csv_path, "--no-play"]):
                main.main()
            with open(csv_path, encoding="utf-8", newline="") as stream:
                self.assertEqual(stream.read(),
                                 "midi_note,start_seconds,duration_seconds\r\n60,0.000000,0.010417\r\n")

    def test_cli_refuses_to_overwrite_csv(self):
        midi_path = self.make_midi([
            mido.Message("note_on", note=60, velocity=90, time=0),
            mido.Message("note_off", note=60, velocity=0, time=120),
        ])
        self.addCleanup(lambda: os.path.exists(midi_path) and os.unlink(midi_path))
        with tempfile.TemporaryDirectory() as directory:
            csv_path = os.path.join(directory, "notes.csv")
            with open(csv_path, "w", encoding="utf-8") as stream:
                stream.write("existing output\n")
            with patch("sys.argv", ["main.py", midi_path, "--csv", csv_path, "--no-play"]):
                with self.assertRaises(SystemExit) as raised:
                    main.main()
            self.assertEqual(raised.exception.code, 2)
            with open(csv_path, encoding="utf-8") as stream:
                self.assertEqual(stream.read(), "existing output\n")

    def test_cancelled_picker_returns_without_preparing_media(self):
        with patch("sys.argv", ["main.py"]), \
                patch("main.pick_file", return_value=""), \
                patch("main.prepare") as prepare, \
                patch("main.parse_midi") as parse_midi:
            main.main()
        prepare.assert_not_called()
        parse_midi.assert_not_called()


if __name__ == "__main__":
    unittest.main()
