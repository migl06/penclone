"""Opt-in switch for experimental features (issue #67), the Python side of lib/experimental.js.

PENCLONE_EXPERIMENTAL=1 (or --experimental on the penclone command line, which sets it for the run) turns them on."""
import os
import re

FEATURES = {
    'scan-import': ('scanned sample import',
                    'print handwriting only, centre lines are approximate, and a scan has no timing, pressure or tilt'),
    'notes-import': ('import of your own notes',
                     'print handwriting from a tablet with a text of what you wrote; lines that do not fit the text are skipped, '
                     'and it has not been tested with real notes yet'),
}


def enabled():
    return re.fullmatch(r'1|true|yes|on', os.environ.get('PENCLONE_EXPERIMENTAL', '').strip(), re.I) is not None


def require(key, found=''):
    """Stop with one line, before anything is changed, unless the opt-in switch is on. `found`: what led here, said first."""
    if enabled():
        return
    name, limits = FEATURES[key]
    raise SystemExit(f'{found}{name} is experimental and off by default ({limits}). '
                     'To use it anyway, set PENCLONE_EXPERIMENTAL=1 (or add --experimental to the command).')
