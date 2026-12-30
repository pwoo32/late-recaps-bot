"""Fast offline checks of the bot's pure logic: no network, no API keys, no models, no ffmpeg (except where marked).

Run from the repo root:  python -m unittest discover -s tests -v
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import channel_builder as cb  # noqa: E402
import free_writer  # noqa: E402
import originality  # noqa: E402
import tuner  # noqa: E402


def words(*spans):
    """[(word, start, end), ...] -> whisper-style word dicts."""
    return [{"word": f" {w}", "start": s, "end": e} for w, s, e in spans]


class TunerTest(unittest.TestCase):
    def test_default_recipe_has_every_setting(self):
        self.assertEqual(set(tuner.default_recipe()), set(tuner.PARAMS))

    def test_first_clip_gets_best_others_test_one_change_each(self):
        state = {}
        out = tuner.recipes(state, 3, "2026-12-30")
        self.assertIsNone(out[0]["test"])
        best = tuner.best_recipe(state)
        for r in out[1:]:
            changed = [k for k in tuner.PARAMS if r[k] != best[k]]
            self.assertEqual(changed, [r["test"]])
        self.assertNotEqual(out[1]["test"], out[2]["test"])

    def test_least_tried_setting_is_tested_first(self):
        state = {}
        for i in range(5):  # every alternative but cold_open's has been tried a lot
            for k, (d, opts) in tuner.PARAMS.items():
                if k != "cold_open":
                    tuner.credit(state, f"v{k}{i}", dict(tuner.default_recipe(), **{k: [o for o in opts if o != d][0]}), 0.0)
        self.assertEqual(tuner.recipes(state, 2, "x")[1]["test"], "cold_open")

    def test_setting_wins_only_after_enough_clips(self):
        state = {}
        good = dict(tuner.default_recipe(), cold_open=1.5)
        for i in range(tuner.MIN_TRIES):
            tuner.credit(state, f"d{i}", tuner.default_recipe(), -1.0)
            self.assertEqual(tuner.best_recipe(state)["cold_open"], 0)
            tuner.credit(state, f"g{i}", good, 1.0)
        self.assertEqual(tuner.best_recipe(state)["cold_open"], 1.5)

    def test_each_video_scored_once(self):
        state = {}
        self.assertTrue(tuner.credit(state, "a", tuner.default_recipe(), 1.0))
        self.assertFalse(tuner.credit(state, "a", tuner.default_recipe(), 1.0))


class EditTest(unittest.TestCase):
    def test_dead_air_cuts_long_silences_only(self):
        w = words(("a", 0.0, 0.5), ("b", 0.6, 1.0), ("c", 3.0, 3.5))
        keep = cb.dead_air(w, 5.0, gap=0.6, pad=0.15)
        self.assertEqual(keep, [(0.0, 1.15), (2.85, 5.0)])
        self.assertAlmostEqual(cb.retime(3.0, keep), 1.15 + 0.15)

    def test_find_phrase_tolerates_misquoted_start(self):
        w = words(("he", 0, 0.2), ("said", 0.2, 0.4), ("no", 0.4, 0.6), ("way", 0.6, 0.8), ("bro", 0.8, 1.0))
        self.assertEqual(cb.find_phrase(w, "he said no way bro"), 4)
        self.assertEqual(cb.find_phrase(w, "she says no way bro"), 4)
        self.assertIsNone(cb.find_phrase(w, "not in here"))

    def test_cold_open_picks_loudest_stretch_in_window(self):
        levels = [1.0] * 100
        levels[60:75] = [50.0] * 15  # 6.0-7.5s is the reaction
        levels[5:10] = [99.0] * 5     # loud, but inside the opening line
        self.assertEqual(cb.cold_open_at(levels, 1.5, 2.0, 9.5), 6.0)

    def test_cold_open_avoids_freeze_and_gives_up_without_room(self):
        levels = [1.0] * 100
        levels[60:75] = [50.0] * 15
        at = cb.cold_open_at(levels, 1.5, 2.0, 9.5, skip=[(5.5, 8.0)])
        self.assertTrue(at + 1.5 <= 5.5 or at >= 8.0)
        self.assertIsNone(cb.cold_open_at(levels, 1.5, 9.0, 9.5))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
    def test_add_cold_open_prepends_the_moment(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=270x480:rate=30:duration=6",
                            "-f", "lavfi", "-i", "sine=f=440:d=6", "-filter_complex",
                            "[1:a]volume='if(between(t,4,5),1,0.05)':eval=frame[a]", "-map", "0:v", "-map", "[a]",
                            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(p)], check=True)
            at = cb.cold_open_at(cb.loudness(p), 1.0, 1.0, 5.8)
            self.assertAlmostEqual(at, 4.0, delta=0.15)
            cb.add_cold_open(p, at, 1.0)
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                        str(p)], capture_output=True, text=True).stdout)
            self.assertAlmostEqual(dur, 7.0, delta=0.2)


class ScheduleTest(unittest.TestCase):
    def test_post_slots_are_spread_three_hours_apart(self):
        pb = {"top_hours": [[23, 2.0], [0, 1.9], [1, 1.8], [17, 1.5], [12, 1.2]]}
        state = {"slot_weight": {}}
        slots = cb.post_slots(pb, state, 3, datetime(2026, 12, 30, 15, tzinfo=timezone.utc), within_h=12)
        self.assertEqual(len(slots), 3)
        for a in slots:
            for b in slots:
                if a != b:
                    self.assertGreaterEqual(min(abs(a - b), 24 - abs(a - b)), 3)


class GateTest(unittest.TestCase):
    """The originality and content gates must keep holding the clips they hold (see AGENTS.md: don't weaken them)."""

    def test_risky_text_is_caught(self):
        self.assertTrue(free_writer.risky("Speed Robs A Store"))
        self.assertFalse(free_writer.risky("Speed Meets Carmen In Korea"))

    def test_speech_share(self):
        self.assertAlmostEqual(originality.speech_share(words(("a", 0, 5), ("b", 5, 10)), 20), 0.5, places=2)


if __name__ == "__main__":
    unittest.main()
