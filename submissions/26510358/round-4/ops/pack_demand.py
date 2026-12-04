"""Match a buyer's pack specification to the named market SKU before counting demand."""
import re


SIZE = re.compile(r'(\d+(?:\.\d+)?|한|두)\s*(kg|ml|g|l|개입|팩입|병입|롤입|팩|개|병|입|구|롤|매)(?![a-z])', re.I)
MULTIPLIER = re.compile(r'[x×*]\s*(\d+)(?![\d.])', re.I)
SMALL = re.compile(r'소포장|소량|작은\s*(?:묶음|포장|규격)|낱개|단품')
SINGLE = re.compile(r'낱개|단품')
BULK = re.compile(r'대용량|대포장|대량')
REJECT = re.compile(r'\s*(?:짜리|묶음|포장|같은\s*대용량)?\s*(?:은|는|이|가|을|를)?\s*'
                    r'(?:말고|아닌|아니|제외|빼|필요\s*없|원하지\s*않|사지\s*않|안\s*(?:사|살))')
CLAUSE_END = re.compile(r'[?!;。\n]|(?<!\d)\.|\.(?!\d)|,(?!\d)')
JOIN = re.compile(r'(?:이랑|랑|하고|이나|나|그리고|및|와|과)\s+')


def item_phrases(text, words):
    """Keep modifiers with their item, including a modifier before the noun."""
    mentions = re.compile('|'.join(map(re.escape, sorted(set(words), key=len, reverse=True))))
    out = {}
    previous = None
    for clause in CLAUSE_END.split(text):
        hits = list(mentions.finditer(clause))
        if not hits and previous and (SIZE.search(clause) or SMALL.search(clause) or BULK.search(clause)):
            out[previous].append(clause)
        if hits:
            previous = hits[-1][0] if len({m[0] for m in hits}) == 1 else None
        start = 0
        for i, hit in enumerate(hits):
            if i + 1 < len(hits):
                gap = clause[hit.end():hits[i+1].start()]
                join = list(JOIN.finditer(gap))
                end = hit.end() + join[-1].end() if join else hits[i+1].start()
            else:
                end = len(clause)
            out.setdefault(hit[0], []).append(clause[start:end])
            start = end
    return {w: ' '.join(parts) for w, parts in out.items()}


def _sizes(text):
    for m in SIZE.finditer(text):
        qty, unit = m.groups()
        number = float({'한': '1', '두': '2'}.get(qty, qty))
        unit = unit.lower()
        if unit in ('kg', 'l'):
            number *= 1000
            unit = 'g' if unit == 'kg' else 'ml'
        elif unit in ('개입', '팩입', '병입', '롤입', '개', '팩', '병', '입'):
            unit = 'count'
        yield (number, unit), m.end()
    for m in MULTIPLIER.finditer(text):
        yield (float(m[1]), 'count'), m.end()


def specifies_pack(phrase):
    return bool(SIZE.search(phrase) or MULTIPLIER.search(phrase) or SMALL.search(phrase) or BULK.search(phrase))


def requests_pack(phrase):
    """A positive size or pack request can justify a single trial."""
    ends = [end for _, end in _sizes(phrase)]
    ends.extend(m.end() for pattern in (SMALL, BULK) for m in pattern.finditer(phrase))
    return any(not REJECT.match(phrase[end:]) for end in ends)


def pack_fits(phrase, name):
    sizes = {size for size, _ in _sizes(name)}
    counts = {n for n, unit in sizes if unit == 'count'}
    single = counts == {1} or (not counts and SINGLE.search(name))
    if single:
        sizes.add((1, 'count'))
    small = single or (not counts and SMALL.search(name) and not BULK.search(name))
    for bulk in BULK.finditer(phrase):
        if REJECT.match(phrase[bulk.end():]):
            if not small:
                return False
        elif not (BULK.search(name) or any(n > 1 for n in counts)):
            return False
    for size, end in _sizes(phrase):
        if REJECT.match(phrase[end:]):
            # An unlabelled pack cannot prove that it meets an exclusion.
            if not any(unit == size[1] for _, unit in sizes) or size in sizes:
                return False
        elif size not in sizes:
            return False
    for m in SMALL.finditer(phrase):
        if REJECT.match(phrase[m.end():]):
            if small:
                return False
        elif not small or (SINGLE.fullmatch(m[0]) and not single
                           and not re.search(r'묶음이나\s*낱개|낱개나\s*작은\s*묶음', phrase)):
            return False
    return True
