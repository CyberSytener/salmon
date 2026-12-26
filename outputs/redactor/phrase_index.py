"""Literal dictionaries scoped to one request. No global cache of sensitive terms."""

from unicodedata import category, normalize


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


def compile_dictionaries(items, allowed):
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
            result.append(("", kind, PhraseIndex(**group), "dictionary"))
    return result
