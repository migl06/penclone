"""Choose the sentences of the next guided sheet from what a profile still lacks (issue #64).

Used by `make_sheet.py --next PROFILE_DIR`. Deterministic: the same profile always gives the same sheet.

1. Count the variants of every common character that the profile has after the build, so after the agreement gate: the cuts of
   the written sentences (glyphs-v2.json) and of the character sheets (glyphs-chars.json). The alphabet sheet v1 does not count:
   its three careful letters per character are what the guided sheets are meant to replace.
2. Compare the cuts with what was written (the manifests of the sheets). Their ratio is the yield of a character: a letter
   that this writer's gate often rejects is asked for more often.
3. Greedy choice as in Haines et al. 2016: take the sentence that fills the largest part of the open need per character to
   write, until the time is used up or nothing is left to fill. Frequent letter pairs and words count a little too.

A character that the gate keeps rejecting although it was written often (`stuck`) gets no more sentences: writing more would not
help. status recommends a character sheet for it instead.

The aims, the weights and the writing speed are assumptions. A character is `thin` below MIN; the sheets aim higher (AIM),
because some cuts are lost. FREQUENT and COMMON belong to the language of the sentences. lib/commands.js (status) holds the same
characters, MIN and STUCK; a test compares them.
"""
import json
import os
from collections import Counter

import sentences_de
import sentences_en

SETS = {'de': sentences_de, 'en': sentences_en}    # languages with further sentences
FREQUENT = {'de': sentences_de.FREQ, 'en': sentences_en.FREQ + sentences_en.LESS_FREQ}
_SHARED = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;!?-()\'"/%&+=@'
COMMON = {'de': _SHARED + 'äöüßÄÖÜ„“€§', 'en': _SHARED + '$'}      # the set of each language is an assumption
MIN = {True: 6, False: 3}                         # variants a frequent / any other character needs
AIM = {True: 8, False: 5}
MINUTES = 15                                      # length of one guided sheet
CHARS_PER_MINUTE = 62                             # with reading and moving on: the first sheet, 1859 characters, in 30 minutes
STUCK = (12, 0.15)                                # written at least this often, and at most this share became variants
SMOOTH = 4                                        # written characters that the average yield of the profile counts for
MIN_YIELD = 0.2                                   # never ask for more than five times the open need
SIDE_AIM, SIDE_WEIGHT = 8, 0.1                    # letter pairs and words, next to 1 for a character
REPEAT = 0.5                                      # a sentence that was written before is worth half as much


def minutes(texts):
    """Estimated writing time in whole minutes."""
    return max(1, round(sum(len(t) for t in texts) / CHARS_PER_MINUTE))


def _read(*path):
    fn = os.path.join(*path)
    if not os.path.isfile(fn):
        return {}
    with open(fn, encoding='utf-8') as f:
        return json.load(f)


def profile_state(folder):
    """(cuts from sentences, cuts from character sheets, written lines) of a profile folder."""
    lines = []
    for s in _read(folder, 'profile.json').get('sources', []):
        if s.get('sheet', s['id']) == 'sample-v2':
            lines += [ln['text'] for ln in _read(folder, 'samples', s['id'], 'sheet.json').get('lines', [])]
    count = lambda fn: Counter({c: len(v) for c, v in _read(folder, fn).items()})
    return count('glyphs-v2.json'), count('glyphs-chars.json'), lines


def thin(have, lang='de'):
    """The common characters with too few variants."""
    return ''.join(c for c in COMMON[lang] if have[c] < MIN[c in FREQUENT[lang]])


def stuck(cuts, written, lang='de'):
    """The common characters that were written often but are nearly always rejected."""
    asked = Counter(c for t in written for c in t)
    return ''.join(c for c in COMMON[lang] if cuts[c] < MIN[c in FREQUENT[lang]] and asked[c] >= STUCK[0] and cuts[c] < STUCK[1] * asked[c])


def _side(text, mod):
    c = Counter({p: n for p in mod.PAIRS if (n := text.count(p))})
    words = Counter(w.strip('.,:;!?„“"()') for w in text.split())
    c.update({' ' + w: words[w] for w in mod.WORDS if words[w]})
    return c


def choose(cuts, extra=(), written=(), lang='de', limit=MINUTES):
    """Sentences of the next sheet, best first. cuts: variants per character from sentences; extra: from character sheets;
    written: sentences written so far. Empty when no sentence can fill a need any more."""
    mod, common, frequent = SETS[lang], COMMON[lang], FREQUENT[lang]
    cuts, have = Counter(cuts), Counter(cuts) + Counter(extra)
    asked = Counter(c for t in written for c in t)
    mean = min(1.0, sum(cuts[c] for c in common) / max(1, sum(asked[c] for c in common))) if written else 1.0
    gives = {c: min(1.0, max(MIN_YIELD, (cuts[c] + SMOOTH * mean) / (asked[c] + SMOOTH))) for c in common}
    side = Counter()
    for t in written:
        side.update(_side(t, mod))
    pool = {t: (Counter(c for c in t if c in gives), _side(t, mod)) for t in mod.POOL + mod.MORE}
    worth = {t: REPEAT if t in set(written) else 1.0 for t in pool}
    lost = stuck(cuts, written, lang)
    have = {c: float(have[c]) for c in common}
    aim = {c: AIM[c in frequent] for c in common}
    have.update({c: float(aim[c]) for c in lost})

    def gain(t):
        chars, extras = pool[t]
        need = sum(max(0.0, min(n * gives[c], aim[c] - have[c])) / aim[c] for c, n in chars.items())
        if need < 1e-9:
            return 0.0
        more = sum(max(0, min(n, SIDE_AIM - side[k])) for k, n in extras.items()) / SIDE_AIM
        return (need + SIDE_WEIGHT * more) * worth[t] / len(t)

    chosen, size = [], 0
    while True:
        fits = [t for t in pool if not chosen or size + len(t) <= limit * CHARS_PER_MINUTE]
        best = max(fits, key=gain, default=None)
        if best is None or gain(best) <= 0:
            return chosen
        chars, extras = pool.pop(best)
        chosen.append(best)
        size += len(best)
        for c, n in chars.items():
            have[c] += n * gives[c]
        side.update(extras)
