import json
import sqlite3

from contrast.model import CardSide, Contrast, ContrastConflict, ContrastNotFound


_SIDE_COLUMNS = 'left_text, right_text, left_tokens, right_tokens'


def _side(row: tuple) -> CardSide:
    text = row[0]
    tokens = tuple(json.loads(row[1]))
    if len(tokens) != len(text):
        raise ContrastConflict('对照稿字位与正文不一致')
    return CardSide(text, tokens)


def _load(connection: sqlite3.Connection, contrast_id: int) -> Contrast:
    row = connection.execute(
        'SELECT contrast_id, lesson_id, proof_id, pending_id, left_id, right_id, version, '
        f'next_token FROM contrast_drafts WHERE contrast_id = ?', (contrast_id,),
    ).fetchone()
    if row is None:
        raise ContrastNotFound(f'对照稿 {contrast_id} 未找到')
    sides = {}
    for side, left_text, right_text, left_tokens, right_tokens in connection.execute(
        f'SELECT side, {_SIDE_COLUMNS} FROM contrast_sides WHERE contrast_id = ?', (contrast_id,)
    ):
        sides[side] = (
            _side((left_text, left_tokens)),
            _side((right_text, right_tokens)),
        )
    if set(sides) != {'original', 'corrected'}:
        raise ContrastConflict('对照稿缺少版本正文')
    return Contrast(*row, sides['original'], sides['corrected'])


class ContrastStore:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def create(self, contrast: Contrast) -> Contrast:
        cursor = self.connection.execute(
            'INSERT INTO contrast_drafts(lesson_id, proof_id, pending_id, left_id, right_id, '
            'version, next_token) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (contrast.lesson_id, contrast.proof_id, contrast.pending_id, contrast.left_id,
             contrast.right_id, contrast.version, contrast.next_token),
        )
        contrast_id = cursor.lastrowid
        for side, cards in (('original', contrast.original), ('corrected', contrast.corrected)):
            self.connection.execute(
                'INSERT INTO contrast_sides(contrast_id, side, left_text, right_text, '
                'left_tokens, right_tokens) VALUES (?, ?, ?, ?, ?, ?)',
                (contrast_id, side, cards[0].text, cards[1].text,
                 json.dumps(list(cards[0].tokens)), json.dumps(list(cards[1].tokens))),
            )
        return self.get(contrast_id)

    def get(self, contrast_id: int) -> Contrast:
        return _load(self.connection, contrast_id)

    def save(self, contrast: Contrast, expected_version: int) -> Contrast:
        cursor = self.connection.execute(
            'UPDATE contrast_drafts SET version = ?, next_token = ? '
            'WHERE contrast_id = ? AND version = ?',
            (contrast.version, contrast.next_token, contrast.contrast_id, expected_version),
        )
        if cursor.rowcount != 1:
            raise ContrastConflict('对照稿已改变，请核对现稿')
        for side, cards in (('original', contrast.original), ('corrected', contrast.corrected)):
            self.connection.execute(
                'UPDATE contrast_sides SET left_text = ?, right_text = ?, left_tokens = ?, '
                'right_tokens = ? WHERE contrast_id = ? AND side = ?',
                (cards[0].text, cards[1].text, json.dumps(list(cards[0].tokens)),
                 json.dumps(list(cards[1].tokens)), contrast.contrast_id, side),
            )
        return self.get(contrast.contrast_id)

    def for_proof(self, proof_id: int) -> Contrast | None:
        row = self.connection.execute(
            'SELECT contrast_id FROM contrast_drafts WHERE proof_id = ?', (proof_id,)
        ).fetchone()
        return None if row is None else self.get(row[0])

    def list_for_lesson(self, lesson_id: str) -> tuple[Contrast, ...]:
        rows = self.connection.execute(
            'SELECT contrast_id FROM contrast_drafts WHERE lesson_id = ? ORDER BY contrast_id',
            (lesson_id,),
        )
        return tuple(self.get(contrast_id) for (contrast_id,) in rows)


class ContrastIssueStore:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def record(self, number: int, contrast: Contrast, side: str) -> None:
        if side not in {'original', 'corrected'}:
            raise ContrastConflict('版别无效')
        self.connection.execute(
            'INSERT INTO contrast_issued(number, contrast_id, side, provenance_pending_id) '
            'VALUES (?, ?, ?, ?)',
            (number, contrast.contrast_id, side, contrast.pending_id),
        )

    def get(self, number: int) -> tuple[Contrast, str] | None:
        row = self.connection.execute(
            'SELECT contrast_id, side FROM contrast_issued WHERE number = ?', (number,)
        ).fetchone()
        if row is None:
            return None
        return _load(self.connection, row[0]), row[1]
