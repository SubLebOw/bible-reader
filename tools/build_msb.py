#!/usr/bin/env python3
"""Generate data/msb/<BOOK>.json + catalog entries from Caleb's MSB txt.

Source: Majority Standard Bible (public domain), verse-per-line tab format
("Genesis 1:1\t<text>"), Windows-1252 encoding (curly quotes 0x93/0x94 etc).
Usage: python3 tools/build_msb.py [path-to-msb.txt]
Default source: ~/workspace/user/files/msb_3_kgj4.txt
"""
import json, os, re, sys
from collections import OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser(
    '~/workspace/user/files/msb_3_kgj4.txt')

BOOKS = [
    ('Genesis','GEN'),('Exodus','EXO'),('Leviticus','LEV'),('Numbers','NUM'),
    ('Deuteronomy','DEU'),('Joshua','JOS'),('Judges','JDG'),('Ruth','RUT'),
    ('1 Samuel','1SA'),('2 Samuel','2SA'),('1 Kings','1KI'),('2 Kings','2KI'),
    ('1 Chronicles','1CH'),('2 Chronicles','2CH'),('Ezra','EZR'),
    ('Nehemiah','NEH'),('Esther','EST'),('Job','JOB'),('Psalm','PSA'),
    ('Proverbs','PRO'),('Ecclesiastes','ECC'),('Song of Solomon','SNG'),
    ('Isaiah','ISA'),('Jeremiah','JER'),('Lamentations','LAM'),
    ('Ezekiel','EZK'),('Daniel','DAN'),('Hosea','HOS'),('Joel','JOL'),
    ('Amos','AMO'),('Obadiah','OBA'),('Jonah','JON'),('Micah','MIC'),
    ('Nahum','NAM'),('Habakkuk','HAB'),('Zephaniah','ZEP'),('Haggai','HAG'),
    ('Zechariah','ZEC'),('Malachi','MAL'),('Matthew','MAT'),('Mark','MRK'),
    ('Luke','LUK'),('John','JHN'),('Acts','ACT'),('Romans','ROM'),
    ('1 Corinthians','1CO'),('2 Corinthians','2CO'),('Galatians','GAL'),
    ('Ephesians','EPH'),('Philippians','PHP'),('Colossians','COL'),
    ('1 Thessalonians','1TH'),('2 Thessalonians','2TH'),('1 Timothy','1TI'),
    ('2 Timothy','2TI'),('Titus','TIT'),('Philemon','PHM'),('Hebrews','HEB'),
    ('James','JAS'),('1 Peter','1PE'),('2 Peter','2PE'),('1 John','1JN'),
    ('2 John','2JN'),('3 John','3JN'),('Jude','JUD'),('Revelation','REV'),
]
NAME2CODE = dict(BOOKS)

def main():
    text = open(SRC, encoding='cp1252').read()
    data = {code: OrderedDict() for _, code in BOOKS}
    skipped = []
    for line in text.splitlines():
        m = re.match(r'^(.+?) (\d+):(\d+)\t(.*)$', line)
        if not m:
            if line.strip() and not line.startswith(('The Holy Bible', 'This text', 'Verse\t')):
                skipped.append(line[:80])
            continue
        name, ch, v, t = m.group(1), m.group(2), m.group(3), m.group(4).strip()
        code = NAME2CODE.get(name)
        if not code:
            skipped.append(line[:80]); continue
        data[code].setdefault(ch, []).append([v, t])

    os.makedirs(os.path.join(ROOT, 'data', 'msb'), exist_ok=True)
    total_v = 0
    for name, code in BOOKS:
        chapters = [{'n': ch, 'v': vs} for ch, vs in data[code].items()]
        total_v += sum(len(c['v']) for c in chapters)
        with open(os.path.join(ROOT, 'data', 'msb', code + '.json'), 'w', encoding='utf-8') as f:
            json.dump({'c': chapters}, f, ensure_ascii=False, separators=(',', ':'))

    cat_path = os.path.join(ROOT, 'data', 'catalog.json')
    cat = json.load(open(cat_path, encoding='utf-8'))
    cat['translations']['msb'] = {
        'name': 'Majority Standard Bible', 'short': 'MSB',
        'license': 'Public domain (dedicated by the Berean Bible Translation Committee)',
        'src': 'MajorityBible.com (text file supplied by Caleb)',
    }
    pref = [p for p in cat['pref'] if p != 'msb']
    pref.insert(pref.index('bsb') + 1 if 'bsb' in pref else 2, 'msb')
    cat['pref'] = pref
    for name, code in BOOKS:
        cat['books'][code]['tr']['msb'] = list(data[code].keys())
    with open(cat_path, 'w', encoding='utf-8') as f:
        json.dump(cat, f, ensure_ascii=False, separators=(',', ':'))

    print(f'books={len(BOOKS)} verses={total_v} skipped={len(skipped)}')
    for s in skipped[:10]:
        print('skipped:', s)

if __name__ == '__main__':
    main()
