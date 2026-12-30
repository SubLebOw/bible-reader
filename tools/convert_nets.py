#!/usr/bin/env python3
"""Convert a plain-text NETS Septuagint extraction to bible-app JSON.

Usage:
    python3 convert_nets.py <nets.txt> <out.json>

Output shape:
    {"translation": "nets", "name": "NETS Septuagint",
     "books": {CODE: {"c": [{"n": chapter_label,
                              "v": [[verse_label, text], ...]}, ...]}}}

NETS is (c) Oxford University Press.  This script contains no NETS text
beyond book-name mappings; it only transforms a text file the user
supplies.  Do not commit or publish the converted output.

Input format (as extracted from the NETS PDF to wrapped plain text):
  * Book headings in Greek form on their own lines (GENESIS, LEUITIKON,
    IESOUS, PSALMS, ESAIAS, THE TWELVE PROPHETS with sub-books, Reigns,
    Supplements, Esdras, ...), each preceded by a translator's
    introduction beginning "EDITION OF THE GREEK TEXT" (the introduction
    belongs to the *following* book, so a book's text ends where the
    next introduction starts).
  * Chapter numbers on their own lines; verse numbers inline in the
    wrapped text, sometimes glued to the following word ("5and ..."),
    sometimes dual-numbered ("2(1) ..." = LXX 2, MT 1), sometimes with
    letter suffixes for pluses ("35a", "35b", ...), occasionally with
    spaced digits ("1 1(10)" = verse 11).
  * Running page headers ("Genesis 1-3 7", "1026 bel and the dragon")
    and footnote lines (glued marker letter: "aOr ... bI.e. ...").
  * Dual-version books printed in two columns per page (Judges A/B,
    Esther Old Greek/Alpha, Tobit GII/GI, Susanna/Daniel/Bel Old
    Greek/Theodotion).  Extraction concatenates the two columns of each
    page, and the column order alternates page by page.  One version
    is selected per book (see DUAL below): Judges B, Esther Old Greek,
    Tobit GII, Susanna Theodotion, Daniel Old Greek, Bel Theodotion.
    (Daniel Old Greek is what the existing app data contains: e.g.
    Dan 2:1 is the twelfth year, Dan 3 has the Song of the Three
    inline as vv. 24-90+.)
  * Combined books: Reigns = 1-4 Reigns (1SA 2SA 1KI 2KI, split at
    chapter-1 restarts, version switching OG/Kaige mid-book),
    Supplements = 1-2 Chronicles, 2 Esdras = Ezra (ch. 1-10) +
    Nehemiah (ch. 11-23, renumbered 1-13).
  * Psalms in LXX numbering via "Psalm N(M)" headings, 151 psalms,
    then the Prayer of Manasses as its own book (MAN).
  * Sirach Prologue as a "Prologue" chapter; Letter of Ieremias as
    Baruch chapter 6; Esther additions D and F as letter chapters
    (A, B, C, E stay inline in their chapters); Proverbs in LXX order
    (repeated chapter headings 24/30/31 are merged into one chapter
    each, in first-occurrence order); Malachi 4 chapters.

Known imperfections (inherited from the extraction, not hidden):
footnote continuations that wrap onto a second line can survive into
verse text, inline footnote marker letters stay glued to words, and
a digit in the text that happens to equal the next verse number can
split a verse early.  Verse counts land close to, not exactly on,
the previously produced app data.
"""

import json
import re
import sys

# ---------------------------------------------------------------- sections
# (heading line, [book codes], kind)
# kind: "normal", "psalms", "dual:<header>:<first-page chosen column>",
#       "split1" (split at chapter-1 restarts), "esdras2"
SECTIONS = [
    ("GENESIS", ["GEN"], "normal"),
    ("EXODUS", ["EXO"], "normal"),
    ("LEUITIKON", ["LEV"], "normal"),
    ("NUMBERS", ["NUM"], "normal"),
    ("DEUTERONOMION", ["DEU"], "normal"),
    ("IESOUS", ["JOS"], "normal"),
    ("JUDGES", ["JDG"], "dual:Judges A Judges B:1"),      # choose B
    ("ROUTH", ["RUT"], "normal"),
    ("REIGNS", ["1SA", "2SA", "1KI", "2KI"], "split1"),   # 1-4 Reigns
    ("1 AND 2 SUPPLEMENTS", ["1CH", "2CH"], "split1"),
    ("1 ESDRAS", ["1ES"], "normal"),
    ("2 ESDRAS", ["EZR", "NEH"], "esdras2"),
    ("ESTHER", ["ESG"], "dual:OLD GREEK ALPHA:0"),        # Old Greek
    ("IOUDITH", ["JDT"], "normal"),
    ("TOBIT", ["TOB"], "dual:GII GI:1"),                  # GII
    ("1 MAKKABEES", ["1MA"], "normal"),
    ("2 MAKKABEES", ["2MA"], "normal"),
    ("3 MAKKABEES", ["3MA"], "normal"),
    ("4 MAKKABEES", ["4MA"], "normal"),
    ("PSALMS", ["PSA", "MAN"], "psalms"),
    ("PROVERBS", ["PRO"], "normal"),
    ("ECCLESIAST", ["ECC"], "normal"),
    ("SONG OF SONGS", ["SNG"], "normal"),
    ("IOB", ["JOB"], "normal"),
    ("WISDOM OF SALOMON", ["WIS"], "normal"),
    ("SIRACH", ["SIR"], "normal"),
    ("PSALMS OF SALOMON", ["PSS"], "psalms"),
    ("THE TWELVE PROPHETS", ["HOS"], "normal"),
    ("AMOS", ["AMO"], "normal"),
    ("MICHAIAS", ["MIC"], "normal"),
    ("IOEL", ["JOL"], "normal"),
    ("OF ABDIAS", ["OBA"], "normal"),
    ("IONAS", ["JON"], "normal"),
    ("NAOUM", ["NAM"], "normal"),
    ("HABBAKOUM", ["HAB"], "normal"),
    ("SOPHONIAS", ["ZEP"], "normal"),
    ("HAGGAIOS", ["HAG"], "normal"),
    ("ZACHARIAS", ["ZEC"], "normal"),
    ("MALACHIAS", ["MAL"], "normal"),
    ("ESAIAS", ["ISA"], "normal"),
    ("IEREMIAS", ["JER"], "normal"),
    ("BAROUCH", ["BAR"], "normal"),
    ("LAMENTATIONS", ["LAM"], "normal"),
    ("LETTER OF IEREMIAS", ["BAR6"], "letter"),
    ("IEZEKIEL", ["EZK"], "normal"),
    ("SOUSANNA", ["SUS"], "dual:OLD GREEK THEODOTION:0"),  # Theodotion
    ("DANIEL", ["DAN"], "dual:OLD GREEK THEODOTION:0"),    # Old Greek
    ("BEL AND THE DRAGON", ["BEL"], "dual:OLD GREEK THEODOTION:0"),
]

# Words that may appear in a running page header.
HEADER_WORDS = set(
    "genesis exodus leuitikon numbers deuteronomion iesous judges routh "
    "reigns supplements esdras esther ioudith tobit makkabees psalms psalm "
    "proverbs ecclesiast song songs iob wisdom salomon sirach twelve "
    "prophets hosee amos michaias ioel abdias ionas naoum habbakoum "
    "sophonias haggaios zacharias malachias esaias ieremias barouch "
    "lamentations letter iezekiel sousanna daniel bel dragon prayer "
    "manasses of and the old greek kaige to reader a b".split()
)

FOOTNOTE_START = re.compile(
    r"^[a-z](Or|I\.e\.|Heb|Possibly|Perhaps|Lacking|Gk|Antecedent|Lit\.|"
    r"Cf\.|Pr|Tr|Om|MT|\+|=|\()"
)
FOOTNOTE_MARKER = re.compile(
    r"\b[a-z](Or|I\.e\.|Heb|Possibly|Perhaps|Lacking|Gk|Antecedent)\b"
    r"|= (Weed|Ra|Ha|Zi|Mu)\b"
)


BOOK_WORDS = HEADER_WORDS - {"of", "and", "the", "to", "reader", "a", "b"}


def is_running_header(s):
    """e.g. 'Genesis 1-3 7', '1026 bel and the dragon', '720 sirach 1'."""
    if len(s) > 70 or not any(c.isdigit() for c in s):
        return False
    if re.match(r"^Psalm \d", s):
        return False  # psalm heading, not a header
    words = re.findall(r"[A-Za-z]+", s)
    if not words:
        return False
    if not all(w.lower() in HEADER_WORDS or w in ("KAIGE",)
               or re.fullmatch(r"[A-F]", w) for w in words):
        return False
    if not any(w.lower() in BOOK_WORDS for w in words):
        return False  # e.g. a verse line '22 And' is not a header
    # Must look like a header, not a sentence: no sentence punctuation,
    # and a page/chapter number at one end.
    if any(p in s for p in ".,;:!?\"“”"):
        # allow the ';' in '620 psalm 151; prayer of manasses'
        if ";" not in s or any(p in s for p in ".,:!?\"“”"):
            return False
    return bool(re.match(r"^\d", s) or re.search(r"\d$", s))


def is_footnote_line(s):
    if FOOTNOTE_START.match(s):
        return True
    # Glued marker + capital, with a second footnote marker in the line.
    if re.match(r"^[a-z][A-Z]", s) and FOOTNOTE_MARKER.search(s):
        return True
    # Wrapped footnote continuation carrying an edition siglum.
    if re.match(r"^[a-z]", s) and re.search(r"= (Weed|Ra|Ha|Zi|Mu)\b", s):
        return True
    return False


DROP_LINES = {
    "(KAIGE)", "(OLD GREEK)", "3 REIGNS", "4 REIGNS", "2 SUPPLEMENTS",
    "BOOK I", "BOOK II", "BOOK III", "BOOK IV", "BOOK V",
    "(Rahlfs Ode 12)", "Judges A Judges B", "OLD GREEK ALPHA",
    "OLD GREEK THEODOTION", "GII GI",
}


def clean_lines(raw):
    """Drop blanks, running headers, footnotes, stray sub-headings."""
    out = []
    i = 0
    while i < len(raw):
        s = raw[i].strip()
        i += 1
        if not s:
            continue
        # Intro page inserted after the first text page (Genesis, Job):
        # skip until the running header that resumes the text.
        if re.match(r"^\d+ (TO THE READER OF|to the reader of) ", s):
            while i < len(raw) and not is_running_header(raw[i].strip()):
                i += 1
            i += 1  # drop the resuming header too
            continue
        if s in DROP_LINES or is_running_header(s) or is_footnote_line(s):
            continue
        if re.fullmatch(r"\(Psalms [^)]*\)", s):
            continue
        # All-caps sub-headings inside a book (Sirach etc.).  Book
        # headings themselves never reach here (sections are cut first),
        # and PROLOGUE is handled by the chapter splitter.
        if s != "PROLOGUE" and re.fullmatch(r"[A-Z][A-Z ]{2,40}", s):
            continue
        out.append(s)
    return out


# ------------------------------------------------------------------- verses
# Verse numbers may be glued straight onto the following word
# ("5and ...", "10king ...").
MARKER = re.compile(
    r"(?<![\d\w(])"
    r"(?:"
    r"(?P<spaced>\d) (?P<spaced2>\d)(?=\(\d| [A-Z“])"  # 1 1(10) -> 11
    r"|(?P<range>\d{1,3})-(?P<range2>\d{1,3})(?=[\sA-Z“])"
    r"|(?P<num>\d{1,3})(?P<suffix>[a-z])?(?=\s|[A-Z“\"'(\[])"
    r"|(?P<gnum>\d{1,3})(?=[a-z]{2,}\b)"
    r"|(?P<snum>\d{1,3})(?P<ssuffix>[a-z])(?=[A-Z“])"  # 35aAnd
    r")"
    r"(?P<paren>\(\d[\d .]*\))?"                        # dual numbering
)


def _marker_value(m):
    if m.group("spaced"):
        return int(m.group("spaced") + m.group("spaced2")), ""
    if m.group("range"):
        return int(m.group("range")), "-" + m.group("range2")
    if m.group("num"):
        return int(m.group("num")), m.group("suffix") or ""
    if m.group("gnum"):
        return int(m.group("gnum")), ""
    return int(m.group("snum")), m.group("ssuffix")


def split_verses(text):
    """Split one chapter's joined text into verse segments.

    Returns a list of segments, each [[label, text], ...]; normally
    one segment, but a verse-numbering restart after verse 12+ starts
    a new segment (a chapter whose heading was lost, e.g. in the
    discarded column of a dual-version book).

    Verse markers are accepted sequentially: the next marker must be
    the next verse number (allowing skips, letter-suffix pluses and
    ranges), which keeps digits inside the text from splitting verses
    in most cases.
    """
    candidates = list(MARKER.finditer(text))
    accepted = []  # (start, end, value, suffix, chapter_break)
    prev_val, prev_suffix = None, ""
    for m in candidates:
        val, suffix = _marker_value(m)
        chapter_break = False
        if prev_val is not None and val <= 2 and not suffix \
                and prev_val >= 12:
            # Verse numbering restarts: a chapter heading was lost
            # (e.g. in the discarded column of a dual-version book).
            chapter_break = True
        elif prev_val is None:
            # First marker: a chapter may start above 1 (Dan 4, Esth 5),
            # but a large first number is a digit in the text.
            if val > 12:
                continue
        elif val == prev_val and suffix and suffix > prev_suffix:
            pass  # 35 -> 35a -> 35b ...
        elif val == prev_val + 1:
            pass
        elif prev_val + 1 < val <= prev_val + 8 and not suffix.startswith("-"):
            pass  # verses absent in the Greek / skipped numbering
        elif suffix.startswith("-") and val == prev_val + 1:
            pass
        else:
            continue
        accepted.append((m.start(), m.end(), val, suffix,
                         chapter_break))
        prev_val, prev_suffix = val, suffix.lstrip("-").split("-")[0] \
            if not suffix.startswith("-") else ""
        if suffix.startswith("-"):
            prev_val = int(suffix[1:])
    if not accepted:
        text = " ".join(text.split())
        return [[["1", text]]] if text else []
    segments = [[]]
    head = " ".join(text[:accepted[0][0]].split())
    first_val = accepted[0][2]
    if head:
        # Unnumbered opening: verse 1 if numbering starts at 2+,
        # a superscription (label 0) if it starts at 1.
        segments[0].append(["1" if first_val > 1 else "0", head])
    for idx, (start, end, val, suffix, chapter_break) in \
            enumerate(accepted):
        stop = accepted[idx + 1][0] if idx + 1 < len(accepted) \
            else len(text)
        body = " ".join(text[end:stop].split())
        if chapter_break:
            segments.append([])
            if val == 2 and segments[-2]:
                # The new chapter's unnumbered verse 1 is the tail of
                # the previous verse's text, after its last sentence.
                prev_body = segments[-2][-1][1]
                cut = max(prev_body.rfind(". "),
                          prev_body.rfind(".” "))
                if cut > 0 and len(prev_body) - cut > 20:
                    segments[-2][-1][1] = prev_body[:cut + 1]
                    segments[-1].append(
                        ["1", prev_body[cut + 2:].strip()])
        segments[-1].append([str(val) + suffix, body])
    return [seg for seg in segments if seg]


def join_lines(lines):
    text = ""
    for line in lines:
        if not text:
            text = line
        elif text.endswith("-") and line[:1].islower():
            text = text[:-1] + line  # hyphenated wrap
        else:
            text += " " + line
    return text


# ----------------------------------------------------------------- chapters
PSALM_HEADING = re.compile(r"^Psalm (\d[\d ]*?)(?:\(|$)")


def parse_book(lines, kind="normal"):
    """Cleaned lines -> [{'n': label, 'v': [[label, text], ...]}, ...]."""
    chapters = []          # [label, [lines]]
    current = None

    def start(label):
        nonlocal current
        current = [label, []]
        chapters.append(current)

    def looks_like_chapter(idx, nxt):
        """Lookahead for a lone number: a new chapter's text reaches
        verse 2 (or 1) before it reaches verse nxt+1; a wrapped verse
        number (Eccl 2:24) is followed by verse nxt+1."""
        seen = []
        for line in lines[idx + 1:idx + 14]:
            if re.fullmatch(r"\d{1,3}", line):
                break
            for m in MARKER.finditer(line):
                val, _ = _marker_value(m)
                if val <= 200:
                    seen.append(val)
            if len(seen) >= 4:
                break
        if not seen:
            return True
        if seen[0] in (1, 2, 3):
            return True
        return nxt + 1 not in seen[:3]

    for idx, line in enumerate(lines):
        m = PSALM_HEADING.match(line) if kind == "psalms" else None
        inline = re.match(r"^(\d{1,2})\(\d{1,2}\)\s+(.*)$", line)
        if m:
            start(str(int(m.group(1).replace(" ", ""))))
        elif line == "PROLOGUE":
            start("Prologue")
        elif line == "Prayer of Manasses":
            start("MAN")  # split out by caller
        elif inline and current is not None and current[0].isdigit() \
                and int(inline.group(1)) == int(current[0]) + 1 \
                and int(inline.group(1)) >= 15 \
                and len(current[1]) > 40:
            # Inline chapter heading, e.g. 3 Reigns 20(21) / 21(20):
            # chapter number with MT chapter in parentheses, verse 1
            # unnumbered after it.  (A dual-numbered verse such as
            # Deut 14:20(21) does not equal prev_chapter + 1.)
            start(inline.group(1))
            current[1].append(inline.group(2))
        elif re.fullmatch(r"\d{1,3}", line):
            # A lone verse number at a chapter's start (Prov 1) repeats
            # the chapter number; ignore it.
            if current is not None and not current[1] \
                    and line == current[0]:
                continue
            if current is not None and current[0].isdigit():
                prev = int(current[0])
                nxt = int(line)
                if not (nxt == prev + 1 or nxt == 1
                        or (kind == "proverbs" and 24 <= nxt <= 31)
                        or (nxt > prev and looks_like_chapter(idx, nxt))):
                    # Verse number wrapped onto its own line.
                    current[1].append(line)
                    continue
            start(line)
        elif kind == "esther" and re.fullmatch(r"[A-F]", line):
            if line in ("D", "F"):
                start(line)
            else:
                # Additions A, B, C, E stay inline: mark a restart so
                # their verse numbering is parsed as its own segment.
                start("+" + line)
        else:
            if current is None:
                start("1")
            current[1].append(line)

    # Merge repeated chapter labels (Proverbs 24/30/31 in LXX order,
    # inline Esther additions) into the first occurrence.
    def verses_of(body):
        text = join_lines(body)
        if kind == "job":
            # Bracketed asterisk passages are Theodotion supplements
            # to the Old Greek text; the app data carries the OG only.
            text = re.sub(r"\[[^\]]*\*[^\]]*\]", " ", text)
        return split_verses(text)

    merged = {}
    order = []

    def add(label, verses):
        if label not in merged:
            merged[label] = []
            order.append(label)
        merged[label].extend(verses)

    for label, body in chapters:
        segments = verses_of(body)
        if label.startswith("+"):
            # Inline addition: append its verses to the previous chapter.
            target = order[-1] if order else label[1:]
            for segment in segments:
                add(target, segment)
            continue
        for offset, segment in enumerate(segments):
            # Later segments are chapters whose heading was lost;
            # they follow the labelled chapter in sequence.
            seg_label = label if offset == 0 or not label.isdigit() \
                else str(int(label) + offset)
            add(seg_label, segment)
    return [{"n": label, "v": merged[label]} for label in order
            if merged[label]]


# ---------------------------------------------------------------- dual books
def _page_markers(page_lines):
    """[(line_index, chapter_or_None, verse)] for plausible markers."""
    marks = []
    chapter = None
    for idx, line in enumerate(page_lines):
        if re.fullmatch(r"\d{1,3}", line):
            chapter = int(line)
            marks.append((idx, chapter, 0))
            continue
        if re.fullmatch(r"[A-F]", line):
            chapter = None  # Esther addition: numbering restarts legally
            continue
        for m in MARKER.finditer(line):
            val, _ = _marker_value(m)
            if val <= 200:
                marks.append((idx, chapter, val))
    return marks


def split_columns(page_lines):
    """Split one dual-version page into its two column line-lists.

    The columns cover roughly the same verse range and are roughly
    equal in length, so the break is near the middle of the page,
    where the verse sequence restarts at (or below) the range the
    first column reached.  The break is at the start of the line
    carrying the restarting marker, since a column may begin
    mid-verse.  Returns one column if no convincing break exists
    (e.g. the single-column first page of Susanna/Bel).
    """
    n = len(page_lines)
    if n < 24:
        return [page_lines]
    marks = _page_markers(page_lines)
    if len(marks) < 6:
        return [page_lines]
    best = None  # (score, line_index)
    for idx in range(int(n * 0.28), int(n * 0.72) + 1):
        before = [m for m in marks if m[0] < idx]
        after = [m for m in marks if m[0] >= idx]
        if len(before) < 3 or len(after) < 3:
            continue
        # The break line itself should carry (or immediately precede)
        # the restarting marker.
        if after[0][0] > idx + 1:
            continue
        _, ch_before, v_before = before[-1]
        _, ch_after, v_after = after[0]
        # Markers before the second column's first chapter heading
        # belong to the chapter before that heading, not to the
        # first column's last chapter (Dan 1:13 after Dan 2:10).
        if v_after > 3:
            for _, ch, v in after:
                if v == 0 and ch is not None:
                    if ch_before is not None and ch <= ch_before:
                        ch_after = ch - 1
                    break
        # Restart quality: second column starts at or below where the
        # first column ended, in chapter terms first.
        if ch_after is not None and ch_before is not None:
            if ch_after > ch_before:
                continue
            restart = 2.0 if ch_after < ch_before else \
                (1.0 if v_after <= v_before else 0.0)
        else:
            restart = 1.0 if v_after <= v_before else 0.0
        if restart == 0.0:
            continue
        # The second column's markers should then rise.
        following = [v for _, _, v in after[:6] if v]
        if len(following) >= 3 and following[-1] <= following[0]:
            continue
        balance = 1.0 - abs(idx - n / 2) / (n / 2)
        score = restart + balance
        # Prefer a break at a chapter heading / verse-1 line.
        if re.fullmatch(r"\d{1,3}", page_lines[idx].strip()):
            score += 0.3
        if best is None or score > best[0]:
            best = (score, idx)
    if best is None:
        return [page_lines]
    idx = best[1]
    return [page_lines[:idx], page_lines[idx:]]


def dual_select(raw_lines, header, first_chosen):
    """Keep one version's column from each page of a dual-version book.

    Pages are delimited by the column-header line; column order
    alternates page by page, so the chosen column index alternates
    too, starting at `first_chosen` on the first page.  A first page
    with a single column (Susanna, Bel) is that version alone.
    """
    pages = [[]]
    for line in raw_lines:
        if line.strip() == header:
            pages.append([])
        else:
            pages[-1].append(line)
    chosen = []
    for page_no, page in enumerate(pages):
        cleaned = clean_lines(page)
        if not cleaned:
            continue
        columns = split_columns(cleaned)
        if len(columns) == 1:
            chosen.extend(columns[0])
        else:
            idx = first_chosen if page_no % 2 == 0 else 1 - first_chosen
            chosen.extend(columns[idx])
    return chosen


# -------------------------------------------------------------------- main
def find_sections(lines):
    """Locate each section heading in order; cut at the next heading
    and at the next book's introduction ('EDITION OF ...')."""
    starts = []
    pos = 0
    for heading, codes, kind in SECTIONS:
        found = None
        for i in range(pos, len(lines)):
            if lines[i].strip() == heading:
                found = i
                break
        if found is None:
            raise SystemExit(f"heading not found: {heading}")
        starts.append(found)
        pos = found + 1
    sections = []
    for n, (heading, codes, kind) in enumerate(SECTIONS):
        begin = starts[n] + 1
        end = starts[n + 1] if n + 1 < len(SECTIONS) else len(lines)
        # The next book's introduction sits between this book's text
        # and the next heading; it starts with EDITION OF ...  Cut at
        # the last such line: Reigns also contains the Kaige
        # introduction mid-book, before 2 Reigns.
        for i in range(end - 1, begin - 1, -1):
            if lines[i].strip().startswith("EDITION OF"):
                end = i
                break
        body = lines[begin:end]
        # Drop any remaining introduction block (the Kaige intro
        # inside Reigns): EDITION OF ... up to its book heading.
        cleaned_body = []
        i = 0
        while i < len(body):
            if body[i].strip().startswith("EDITION OF"):
                headings = {h for h, _, _ in SECTIONS} | {"(KAIGE)"}
                i += 1
                while i < len(body) and body[i].strip() not in headings:
                    i += 1
                i += 1  # drop the heading line too (e.g. REIGNS)
                continue
            cleaned_body.append(body[i])
            i += 1
        sections.append((codes, kind, cleaned_body))
    return sections


def split_at_chapter_one(lines, count):
    """Split combined-book lines at chapter-'1' restarts."""
    parts = [[]]
    for line in lines:
        if line == "1" and parts[-1] and len(parts) < count:
            parts.append([])
        parts[-1].append(line)
    return parts


def convert(text):
    lines = text.splitlines()
    books = {}
    for codes, kind, raw in find_sections(lines):
        if kind.startswith("dual:"):
            _, header, first = kind.split(":")
            cleaned = dual_select(raw, header, int(first))
            book_kind = "esther" if codes == ["ESG"] else "normal"
            books[codes[0]] = {"c": parse_book(cleaned, book_kind)}
        elif kind == "split1":
            cleaned = clean_lines(raw)
            for code, part in zip(codes,
                                  split_at_chapter_one(cleaned,
                                                       len(codes))):
                books[code] = {"c": parse_book(part)}
        elif kind == "esdras2":
            cleaned = clean_lines(raw)
            chapters = parse_book(cleaned)
            ezr = [c for c in chapters if c["n"].isdigit()
                   and int(c["n"]) <= 10]
            neh = [{"n": str(int(c["n"]) - 10), "v": c["v"]}
                   for c in chapters if c["n"].isdigit()
                   and int(c["n"]) > 10]
            books["EZR"] = {"c": ezr}
            books["NEH"] = {"c": neh}
        elif kind == "psalms" and codes == ["PSA", "MAN"]:
            chapters = parse_book(clean_lines(raw), "psalms")
            man_at = next((i for i, c in enumerate(chapters)
                           if c["n"] == "MAN"), None)
            if man_at is None:
                books["PSA"] = {"c": chapters}
            else:
                books["PSA"] = {"c": chapters[:man_at]}
                man = chapters[man_at]
                books["MAN"] = {"c": [{"n": "1", "v": man["v"]}]}
        elif kind == "letter":
            chapters = parse_book(clean_lines(raw))
            verses = [v for c in chapters for v in c["v"]]
            books["BAR"]["c"].append({"n": "6", "v": verses})
        else:
            book_kind = kind if kind == "psalms" else {
                "PRO": "proverbs", "JOB": "job"}.get(codes[0], "normal")
            books[codes[0]] = {
                "c": parse_book(clean_lines(raw), book_kind)
            }
    # Order books as in SECTIONS (BAR6 already folded into BAR).
    ordered = {}
    for _, codes, _ in SECTIONS:
        for code in codes:
            if code in books and code not in ordered:
                ordered[code] = books[code]
    return {"translation": "nets", "name": "NETS Septuagint",
            "books": ordered}


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8-sig", errors="replace") as fh:
        data = convert(fh.read())
    with open(argv[2], "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    books = data["books"]
    chapters = sum(len(b["c"]) for b in books.values())
    verses = sum(len(c["v"]) for b in books.values() for c in b["c"])
    print(f"{len(books)} books, {chapters} chapters, {verses} verses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
