#!/usr/bin/env python3
"""Build data/quotes.json: direct quotations of one book by another.

Source: UBS Paratext Parallel Passages Database (ParallelPassages.xml from
github.com/ubsicap/ubs-open-license), (c) 2023 United Bible Societies,
CC BY-SA 4.0. Only mixed OT/NT groups are used: those are the OT
quotations in the NT (249 groups). OT-only and NT-only parallels
(synoptics, Chronicles//Samuel, etc.) are deliberately excluded: they are
parallels, not quotations, and Caleb asked for quote links only.

UBS references for the OT side follow Hebrew (Masoretic) versification in
the places where it differs from English Bibles. CONVERT below maps those
to the English numbering the app's texts (BSB/WEB/KJV/LSB) use. Psalm
offsets are per-psalm: only psalms whose superscription is its own verse
in the Hebrew text shift by one (Ps 51 by two); in the rest the title is
part of verse 1 or absent, so numbering already matches.

Output format: {"HEB": {"1.5": "PSA.2.7,2SA.7.14", "1.9": ""}, ...}
Key present = that verse contains (part of) a direct quotation, so its
quoted span is set in small caps. Value = comma-separated source
passage(s) to link, shown on the first verse of the quotation; "" for
continuation verses of a multi-verse quote (no repeated link).

Usage: python3 tools/build_quotes.py /path/to/ParallelPassages.xml
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict

# Psalms where Hebrew verse = English verse + 1 (superscription is its
# own Hebrew verse), among psalms actually quoted in the dataset.
PSALM_OFFSET_1 = {4, 5, 8, 19, 22, 31, 34, 36, 40, 41, 44, 45, 53, 68,
                  69, 89, 102, 140}
PSALM_OFFSET_2 = {51}


def convert(book, ch, v):
    """Hebrew versification -> English, for refs occurring in the data."""
    if book == 'PSA':
        if ch in PSALM_OFFSET_2:
            return book, ch, v - 2
        if ch in PSALM_OFFSET_1:
            return book, ch, v - 1
    elif book == 'EXO' and ch == 22 and v >= 27:
        return book, ch, v + 1            # Heb 22:27 = Eng 22:28
    elif book == 'ISA' and (ch, v) == (8, 23):
        return book, 9, 1                 # Heb 8:23 = Eng 9:1
    elif book == 'ISA' and ch == 9:
        return book, ch, v + 1            # Heb 9:1 = Eng 9:2
    elif book == 'ISA' and ch == 64:
        return book, ch, v + 1            # Heb 64:3 = Eng 64:4
    elif book == 'JER' and ch == 9:
        return book, ch, v + 1            # Heb 9:23 = Eng 9:24
    elif book == 'HOS' and ch == 2 and v <= 2:
        return book, 1, v + 9             # Heb 2:1-2 = Eng 1:10-11
    elif book == 'HOS' and ch == 2:
        return book, ch, v - 2            # Heb 2:25 = Eng 2:23
    elif book == 'JOL' and ch == 3:
        return book, 2, v + 27            # Heb 3:1-5 = Eng 2:28-32
    elif book == 'JON' and (ch, v) == (2, 1):
        return book, 1, 17                # Heb 2:1 = Eng 1:17
    elif book == 'MIC' and ch == 5:
        return book, ch, v + 1            # Heb 5:1 = Eng 5:2
    elif book == 'JOB' and ch == 41:
        return book, ch, v + 8            # Heb 41:3 = Eng 41:11
    return book, ch, v


REF = re.compile(r'^([A-Z0-9]+) (\d+):(\d+)(?:-(\d+))?$')


def parse_ref(text):
    m = REF.match(text)
    if not m:
        raise ValueError('unparsed ref: ' + text)
    book, ch, v, vend = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)
    return book, ch, v, int(vend) if vend else v


def source_label(book, ch, v, vend):
    b, c, vv = convert(book, ch, v)
    if vend != v:
        _, _, ve = convert(book, ch, vend)
        return f'{b}.{c}.{vv}-{ve}'
    return f'{b}.{c}.{vv}'


# Embedded quotations with no BSB quotation marks (Heb 6:20, Phil 2:10-11,
# 1 Pet 2:9, ...) cannot be styled from quote marks; their quoted spans are
# hand-marked in EMBEDDED_SPANS in app.js. This script only builds the
# verse list and source links.

# Direct quotations the UBS mixed groups miss, added by hand.
# (NT book, chapter, first verse, last verse, [source labels])
MANUAL = [
    # Jude quotes 1 Enoch 1:9 verbatim (Enoch is in the app: ENO).
    ('JUD', 1, 14, 15, ['ENO.1.9']),
    # Jude 9: "The Lord rebuke you" = Zechariah 3:2 (the surrounding
    # Assumption of Moses narrative is not in the app, so no link for it).
    ('JUD', 1, 9, 9, ['ZEC.3.2']),
    # Hebrews 1:6 = Deuteronomy 32:43 (Septuagint wording).
    ('HEB', 1, 6, 6, ['DEU.32.43']),
    # Hebrews 10:8-9 repeats the Psalm 40 quotation of 10:5-7.
    ('HEB', 10, 8, 9, ['PSA.40.6-8']),
    # Hebrews 13:5 = Deuteronomy 31:6 (cf. Joshua 1:5).
    ('HEB', 13, 5, 5, ['DEU.31.6']),
]
# Not added: Acts 17:28 (Aratus/Epimenides), 1 Cor 15:33 (Menander),
# Titus 1:12 (Epimenides) - sources are not books in the app, so there
# is no passage to link to.


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else '/tmp/pp.xml'
    root = ET.parse(src).getroot()
    quotes = {}   # book -> {(ch, v): [source labels in order]}

    def add(book, ch, v, labels):
        slot = quotes.setdefault(book, {}).setdefault((ch, v), [])
        for lab in labels:
            if lab not in slot:
                slot.append(lab)

    groups = 0
    for passage in root.findall('Passage'):
        verses = [(list(v.attrib)[0], v.text.strip())
                  for v in passage.findall('Verse')]
        ot = [t for a, t in verses if a == 'HEB']
        nt = [t for a, t in verses if a == 'GRK']
        if not ot or not nt:
            continue
        groups += 1
        labels = [source_label(*parse_ref(t)) for t in ot]
        for t in nt:
            book, ch, v, vend = parse_ref(t)
            add(book, ch, v, labels)                 # link on first verse
            for vv in range(v + 1, vend + 1):
                add(book, ch, vv, [])                # continuation: style only

    for book, ch, v, vend, labels in MANUAL:
        add(book, ch, v, labels)
        for vv in range(v + 1, vend + 1):
            add(book, ch, vv, [])

    out = OrderedDict()
    for book in sorted(quotes):
        out[book] = OrderedDict(
            (f'{ch}.{v}', ','.join(labels))
            for (ch, v), labels in sorted(quotes[book].items()))
    path = os.path.join(os.path.dirname(__file__), '..', 'data', 'quotes.json')
    with open(path, 'w') as f:
        json.dump(out, f, separators=(',', ':'), ensure_ascii=False)
        f.write('\n')
    total = sum(len(v) for v in out.values())
    links = sum(len(s.split(',')) for v in out.values()
                for s in v.values() if s)
    print(f'{groups} UBS quotation groups; {total} quotation verses in '
          f'{len(out)} books; {links} source links; '
          f'{os.path.getsize(path)} bytes -> {path}')
    for book in out:
        print(f'  {book}: {len(out[book])} verses')


if __name__ == '__main__':
    main()
