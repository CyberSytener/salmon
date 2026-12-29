"""Literal dictionaries scoped to one request. No global cache of sensitive terms."""

import re
from unicodedata import category, normalize, name as unicode_name


def _fold(text):
    # Preserve offsets even when a letter expands, e.g. å or ß.
    chars, positions = [], []
    for index, char in enumerate(text):
        if char.isspace():
            if chars and chars[-1] == " ":
                continue
            char = " "
        elif char in "’ʼ":
            char = "'"
        for part in normalize("NFD", char.casefold()):
            chars.append(part)
            positions.append(index)
    positions.append(len(text))
    return "".join(chars), positions


def _word(char):
    return char.isalnum() or char == "_" or category(char).startswith("M")


def _inside_word(text, i):
    if not 0 < i < len(text):
        return False
    if _word(text[i - 1]) and _word(text[i]):
        return True
    # An internal apostrophe belongs to the word, unlike quotation marks.
    return (
        text[i] == "'"
        and i + 1 < len(text)
        and _word(text[i - 1])
        and _word(text[i + 1])
        or text[i - 1] == "'"
        and i >= 2
        and _word(text[i - 2])
        and _word(text[i])
    )


class PhraseIndex:
    def __init__(self, terms, exceptions):
        self.root = {}
        for entries, flag in ((terms, "find"), (exceptions, "skip")):
            for phrase in entries:
                node = self.root
                for char in _fold(phrase.strip())[0]:
                    node = node.setdefault(char, {})
                node[None] = flag

    def spans(self, original):
        text, pos = _fold(original)
        excluded_end = emitted_end = 0
        for start, char in enumerate(text):
            if char not in self.root or _inside_word(text, start):
                continue
            node = self.root
            longest = 0
            for at in range(start, len(text)):
                node = node.get(text[at])
                if node is None:
                    break
                end = at + 1
                if None not in node or _inside_word(text, end):
                    continue
                if node[None] == "skip":
                    excluded_end = max(excluded_end, end)
                else:
                    longest = end
            if longest > max(excluded_end, emitted_end):
                yield pos[start], pos[longest]
                emitted_end = longest


def compile_dictionaries(items, allowed, *, review_names=False):
    if not isinstance(items, dict) or not items.keys() <= allowed:
        raise ValueError("Неизвестная категория словаря.")
    result = []
    count = total = 0
    for kind, group in items.items():
        if not isinstance(group, dict) or set(group) != {"terms", "exceptions"}:
            raise ValueError("Неверный формат словаря.")
        for entries in group.values():
            if not isinstance(entries, list):
                raise ValueError("Ожидается список выражений.")
            count += len(entries)
            for term in entries:
                if (
                    not isinstance(term, str)
                    or not 1 <= len(term) <= 96
                    or not any(c.isalnum() for c in term)
                    or any(
                        category(c)[0] == "C" or category(c) in ("Zl", "Zp")
                        for c in term
                    )
                ):
                    raise ValueError(
                        "Проверьте выражения словаря. Допускается до 96 знаков в строке."
                    )
                total += len(term)
        if count > 256 or total > 8192:
            raise ValueError("В словарях допускается до 256 строк и 8192 знаков.")
        if group["terms"]:
            index = PhraseIndex(**group)
            if review_names and kind == "name":
                index.variants = NameVariants(**group)
            result.append(("", kind, index, "dictionary"))
    return result


# Restrict approximate matches to known visual substitutions or one local typo.
# No spelling is promoted to an identity or written back to the dictionary.
_NAME_WORD = re.compile(r"[^\W_]+(?:['’ʼ-][^\W_]+)*")
_CONFUSIONS = (
    "o0оø",
    "il1і",
    "aа",
    "cс",
    "eе",
    "pр",
    "xх",
    "yу",
    "bв",
    "kк",
    "mм",
    "tт",
    "s5",
    "z2",
    "g9",
)


def _name_key(text):
    return normalize("NFC", _fold(text)[0])


def _reason(a, b):
    if min(len(a), len(b)) < 3:
        return None
    if len(a) == len(b):
        errors = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        if len(errors) == 1:
            i = errors[0]
            x, y = a[i], b[i]
            if any(x in group and y in group for group in _CONFUSIONS):
                return "похожие символы"
            if normalize("NFD", x)[0] == normalize("NFD", y)[0]:
                return "диакритика"
        elif len(errors) == 2 and errors[1] == errors[0] + 1:
            i, j = errors
            if a[i] == b[j] and a[j] == b[i]:
                return "перестановка букв"
    elif abs(len(a) - len(b)) == 1:
        longer, shorter = sorted((a, b), key=len, reverse=True)
        for i in range(1, len(longer)):
            if longer[i] == longer[i - 1] and longer[:i] + longer[i + 1 :] == shorter:
                return "повтор буквы"
    return None


class NameVariants:
    """Index complete names by the exact tokens surrounding one variable word."""

    def __init__(self, terms, exceptions):
        self.index = {}
        self.sizes = set()
        self.exclusions = PhraseIndex(exceptions, [])
        self.exact = set()
        self.joined = {}
        self.literal = PhraseIndex(terms, [])
        reserved = {_name_key(t.strip()) for t in [*terms, *exceptions]}
        for term in terms:
            key = _name_key(term.strip())
            words = tuple(key.split())
            if key in self.exact or not 2 <= len(words) <= 5 or len(key) < 8:
                continue
            if any(
                not _NAME_WORD.fullmatch(w) or any(c.isdigit() for c in w)
                for w in words
            ):
                continue
            excluded = any(self.exclusions.spans(term))
            # Lost spaces are a separate case. Never combine this with a typo.
            if len(words) == 2 and min(map(len, words)) >= 3:
                joined = "".join(words)
                if joined in self.joined or joined in reserved or excluded:
                    self.joined[joined] = None
                else:
                    self.joined[joined] = term
            if excluded:
                continue
            self.exact.add(key)
            for i, word in enumerate(words):
                if not any(len(w) >= 3 for j, w in enumerate(words) if j != i):
                    continue
                self.sizes.add(len(words))
                signature = (i, words[:i] + words[i + 1 :])
                self.index.setdefault(signature, []).append((word, term))

    def has_latin_names(self):
        return any(
            all("LATIN" in unicode_name(c, "") for c in key if c.isalpha())
            for key in self.exact
        )

    def stacked(self, lines):
        """Two isolated, centered words on adjacent lines of a photograph."""
        previous = None
        for text, spans in lines.values():
            words = [
                (text[a:b], box)
                for a, b, box in spans
                if any(c.isalnum() for c in text[a:b])
            ]
            if not words:
                continue
            current = words[0] if len(words) == 1 else None
            if current and previous:
                first, (x0, y0, x1, y1) = previous
                second, (a, b, c, d) = current
                height = min(y1 - y0, d - b)
                width = min(x1 - x0, c - a)
                name = first + " " + second
                if (
                    min(len(first), len(second)) >= 3
                    and first.isalpha()
                    and second.isalpha()
                    and 0 <= b - y1 <= height
                    and abs(x0 + x1 - a - c) <= width * 0.5
                    and _name_key(name) in self.exact
                ):
                    yield name, (min(x0, a), y0, max(x1, c), d), height
            previous = current

    def form_variants(self, text):
        """Conservative extra candidates after removing form rules."""
        if "@" in text or "://" in text:
            return
        for start, stop, term, reason in self.spans(text):
            if reason == "диакритика":
                yield start, stop, term
        # OCR sometimes replaces the single space between two names with a colon.
        if ":" not in text:
            return
        blocked = list(self.exclusions.spans(text)) + list(self.literal.spans(text))
        for match in re.finditer(
            r"(?<![\w./:-])([^\W\d_]{3,}):([^\W\d_]{3,})(?![\w./:-])", text
        ):
            start, stop = match.span()
            name = " ".join(match.groups())
            if _name_key(name) in self.exact and not any(
                start < b and a < stop for a, b in blocked
            ):
                yield start, stop, name

    def candidates(self, text):
        tokens = list(_NAME_WORD.finditer(text))
        keys = [_name_key(t[0]) for t in tokens]
        for i, t in enumerate(tokens):
            for n in sorted(self.sizes, reverse=True):
                if i + n > len(tokens):
                    continue
                a, b = t.start(), tokens[i + n - 1].end()
                if b - a > 110 or _inside_word(text, a) or _inside_word(text, b):
                    continue
                words = tuple(keys[i : i + n])
                if " ".join(words) != _name_key(text[a:b]):
                    continue
                yield a, b, words

    def spans(self, text):
        blocked = list(self.exclusions.spans(text))
        proposals = []
        for token in _NAME_WORD.finditer(text):
            term = self.joined.get(_name_key(token[0]))
            if not term:
                continue
            a, b = token.span()
            # Scanned forms sometimes attach the end of a blank line to the name.
            left = a
            while left and text[left - 1] == "_":
                left -= 1
            if a - left == 1 or _inside_word(text, left) or _inside_word(text, b):
                continue
            if (left and text[left - 1] == "@") or text[b : b + 1] == "@":
                continue
            proposals.append((a, b, term, "пропущен пробел"))
        if proposals:
            blocked.extend(self.literal.spans(text))
        for a, b, words in self.candidates(text):
            if " ".join(words) in self.exact:
                blocked.append((a, b))
                continue
            hits = []
            for i, word in enumerate(words):
                for ref, term in self.index.get((i, words[:i] + words[i + 1 :]), ()):
                    reason = _reason(word, ref)
                    if reason:
                        hits.append((term, reason))
            if len(hits) == 1:
                proposals.append((a, b, *hits[0]))
            elif hits:
                blocked.append((a, b))
        for a, b, term, reason in proposals:
            if not any(a < y and x < b for x, y in blocked) and not any(
                (x, y) != (a, b) and a < y and x < b for x, y, _, _ in proposals
            ):
                yield a, b, term, reason
