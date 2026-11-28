"""原话版与勘正版的共源模型。

每个字都带一个来源记号（token）。同一次勘误改写后，未被触及的字在两版里
保留同一个记号，因此「同源」；勘误新写入的字只在勘正版出现，即使文字相同也
不与原话版共有。之后的共改新字同时写入两版并取得新的共有记号，所以仍可再选。
"""

from dataclasses import dataclass

from drafts.ranges import RangeError


class ContrastConflict(ValueError):
    """不可共改的选区、失效落点或过期版本。"""


class ContrastNotFound(LookupError):
    pass


class ContrastSelectionError(ValueError):
    """所选原卡不属于本次对照稿。"""


@dataclass(frozen=True)
class CardSide:
    text: str
    tokens: tuple[int, ...]


@dataclass(frozen=True)
class Contrast:
    contrast_id: int
    lesson_id: str
    proof_id: int
    pending_id: int
    left_id: int
    right_id: int
    version: int
    next_token: int
    original: tuple[CardSide, CardSide]
    corrected: tuple[CardSide, CardSide]

    def index_of(self, card_id: int) -> int:
        if card_id == self.left_id:
            return 0
        if card_id == self.right_id:
            return 1
        raise ContrastSelectionError(f'原卡 {card_id} 不在本次对照稿中')

    def card(self, side: str, card_id: int) -> CardSide:
        index = self.index_of(card_id)
        return (self.original if side == 'original' else self.corrected)[index]

    @property
    def card_ids(self) -> tuple[int, int]:
        return self.left_id, self.right_id


class _Counter:
    def __init__(self, start: int = 0):
        self.value = start

    def take(self) -> int:
        token = self.value
        self.value += 1
        return token


def _pair(o_text: str, start: int, end: int, replacement: str, counter: _Counter):
    """由确认前的正文与本次勘误区间，生成两版正文和逐字来源。"""
    if not 0 <= start <= end <= len(o_text):
        raise ContrastConflict('勘误区间超出原卡正文')
    original_tokens: list[int] = []
    corrected_tokens: list[int] = []
    for _ in range(start):
        token = counter.take()
        original_tokens.append(token)
        corrected_tokens.append(token)
    for _ in range(start, end):
        original_tokens.append(counter.take())
    for _ in replacement:
        corrected_tokens.append(counter.take())
    for _ in range(end, len(o_text)):
        token = counter.take()
        original_tokens.append(token)
        corrected_tokens.append(token)
    corrected_text = o_text[:start] + replacement + o_text[end:]
    return (CardSide(o_text, tuple(original_tokens)),
            CardSide(corrected_text, tuple(corrected_tokens)))


def new_contrast(
    *, lesson_id: str, proof_id: int, pending_id: int,
    left_id: int, right_id: int, specs: dict[int, tuple[str, int, int, str]],
) -> Contrast:
    """specs: card_id -> (确认前正文, 勘误起点, 勘误终点, 勘误替换)。"""
    if left_id == right_id:
        raise ContrastConflict('对照稿需要两张不同的原卡')
    counter = _Counter(0)
    original: list[CardSide] = []
    corrected: list[CardSide] = []
    for card_id in (left_id, right_id):
        o_text, start, end, replacement = specs[card_id]
        o_side, c_side = _pair(o_text, start, end, replacement, counter)
        original.append(o_side)
        corrected.append(c_side)
    return Contrast(0, lesson_id, proof_id, pending_id, left_id, right_id,
                    0, counter.value, tuple(original), tuple(corrected))


def _positions(tokens: tuple[int, ...]) -> dict[int, int]:
    return {token: index for index, token in enumerate(tokens)}


def allowed_origin_gaps(contrast: Contrast, card_id: int, gap: int) -> tuple[int, ...]:
    """勘正版某个字缝在原话版可落的选择，含首尾。不可共插返回空元组。"""
    original = contrast.card('original', card_id)
    corrected = contrast.card('corrected', card_id)
    if not 0 <= gap <= len(corrected.text):
        return ()
    where = _positions(original.tokens)
    left = corrected.tokens[gap - 1] if gap > 0 else None
    right = corrected.tokens[gap] if gap < len(corrected.text) else None
    if left is not None and left not in where:
        return ()
    if right is not None and right not in where:
        return ()
    low = where[left] + 1 if left is not None else 0
    high = where[right] if right is not None else len(original.text)
    return tuple(range(low, high + 1)) if low <= high else ()


def _contiguous_origin(original: CardSide, selection: tuple[int, ...]) -> int:
    """原话版中与选区逐字同源且连续的唯一位置。"""
    where = _positions(original.tokens)
    if any(token not in where for token in selection):
        raise ContrastConflict('选区含勘误新字，与原话版不共有')
    length = len(selection)
    start = where[selection[0]]
    if original.tokens[start:start + length] != selection:
        raise ContrastConflict('选区在原话版不同序或不连续')
    return start


def edit_contrast(
    contrast: Contrast, card_id: int, start: int, end: int, replacement: str,
    origin_start: int | None = None,
) -> Contrast:
    """从勘正版选区共改；替换同时写入两版，新字取得两版共有的记号。"""
    index = contrast.index_of(card_id)
    original = contrast.original[index]
    corrected = contrast.corrected[index]
    if not 0 <= start <= end <= len(corrected.text):
        raise RangeError(f'选区须满足 0 ≤ 起点 ≤ 终点 ≤ {len(corrected.text)}')

    if start < end:
        origin_begin = _contiguous_origin(original, corrected.tokens[start:end])
        if origin_start is not None and origin_start != origin_begin:
            raise ContrastConflict('原话版落点与勘正版选区不对应')
        origin_end = origin_begin + (end - start)
        new_original_text = original.text[:origin_begin] + replacement + original.text[origin_end:]
        new_corrected_text = corrected.text[:start] + replacement + corrected.text[end:]
        fresh = tuple(range(contrast.next_token, contrast.next_token + len(replacement)))
        new_original_tokens = (original.tokens[:origin_begin] + fresh
                               + original.tokens[origin_end:])
        new_corrected_tokens = (corrected.tokens[:start] + fresh
                                + corrected.tokens[end:])
        next_token = contrast.next_token + len(replacement)
    else:
        gaps = allowed_origin_gaps(contrast, card_id, start)
        if not gaps:
            raise ContrastConflict('该字缝两侧须紧邻勘正版共有字，不能共插')
        if origin_start is None:
            if len(gaps) != 1:
                raise ContrastConflict('该字缝在原话版有多个落点，请选择其中之一')
            origin_start = gaps[0]
        if origin_start not in gaps:
            raise ContrastConflict('所选原话版落点不在该字缝的可选范围内')
        if replacement == '':
            raise RangeError('共插须有替换文字')
        fresh = tuple(range(contrast.next_token, contrast.next_token + len(replacement)))
        new_original_text = original.text[:origin_start] + replacement + original.text[origin_start:]
        new_corrected_text = corrected.text[:start] + replacement + corrected.text[start:]
        new_original_tokens = (original.tokens[:origin_start] + fresh
                               + original.tokens[origin_start:])
        new_corrected_tokens = (corrected.tokens[:start] + fresh
                                + corrected.tokens[start:])
        next_token = contrast.next_token + len(replacement)

    original_sides = list(contrast.original)
    corrected_sides = list(contrast.corrected)
    original_sides[index] = CardSide(new_original_text, tuple(new_original_tokens))
    corrected_sides[index] = CardSide(new_corrected_text, tuple(new_corrected_tokens))
    return Contrast(
        contrast.contrast_id, contrast.lesson_id, contrast.proof_id,
        contrast.pending_id, contrast.left_id, contrast.right_id,
        contrast.version + 1, next_token, tuple(original_sides), tuple(corrected_sides),
    )
