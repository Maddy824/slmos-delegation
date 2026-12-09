# Tablet harness

The scripts that produced the trial logs in `data/`. Each runs a small stand-in app on the computer, forwards its port
to an Android tablet over adb, and drives the tablet's browser with real touches; the app's own log decides each
outcome. They need an Android tablet with USB debugging, adb, and a Chromium-based browser on the tablet with remote
debugging enabled. They are included so the procedure can be inspected and repeated; they are not needed for the tests.

| Script | Trial | Log |
|---|---|---|
| `race.py SERIAL TRIALS_PER_ARM [SEED [ARMS]]` | The record changes (stale cancels) | `stale-write-trials*.json` |
| `authority.py SERIAL TRIALS_PER_ARM [SEED]` | The person changes their mind; reserved steps | `change-of-mind-trials.json` |
| `permission_change.py SERIAL TRIALS_PER_CELL [SEED]` | The permission changes, and nothing else | `permission-change-trials.json` |
| `permission_change_stats.py RESULTS.json` | Counts and Wilson bounds for the last trial | |

`drive.py`, `reader.py` and `tablet.py` are the touch layer: locating elements on screen, touching them, and talking to
the browser's debugging channel. `race.py` and `authority.py` return the tab to a development page on port 8766 at the
end of a run; that page is not included and is not needed for the trial itself.
