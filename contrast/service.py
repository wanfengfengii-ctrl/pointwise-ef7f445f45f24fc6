from dataclasses import dataclass

from catalog.cues import CueCatalog
from contrast.model import Contrast, ContrastConflict, ContrastSelectionError, edit_contrast
from contrast.store import ContrastIssueStore, ContrastStore
from issue.issued_cards import IssuedCard, IssuedCardStore, IssuedSet


@dataclass(frozen=True)
class ContrastIssue:
    contrast: Contrast
    original: IssuedSet
    corrected: IssuedSet


def common_edit(
    store: ContrastStore, contrast_id: int, version: int, card_id: int,
    start: int, end: int, replacement: str, origin: int | None,
) -> Contrast:
    contrast = store.get(contrast_id)
    if contrast.version != version:
        raise ContrastConflict('所见对照稿已改变，请核对现稿')
    if card_id not in contrast.card_ids:
        raise ContrastSelectionError('所选原卡不在本次对照稿中')
    success = edit_contrast(contrast, card_id, start, end, replacement, origin)
    return store.save(success, expected_version=version)


def _issued_cards(
    contrast: Contrast, side: str, catalog: CueCatalog
) -> tuple[IssuedCard, ...]:
    cards = (
        contrast.card(side, contrast.left_id),
        contrast.card(side, contrast.right_id),
    )
    issued = []
    for position, (card_id, contents) in enumerate(zip(contrast.card_ids, cards), 1):
        cue = catalog.get(card_id)
        issued.append(IssuedCard(card_id, position, cue.name, contents.text))
    return tuple(issued)


def sign_pair(
    store: ContrastStore, records: ContrastIssueStore, issuer: IssuedCardStore,
    catalog: CueCatalog, contrast_id: int, version: int,
) -> ContrastIssue:
    contrast = store.get(contrast_id)
    if contrast.version != version:
        raise ContrastConflict('所见对照稿已改变，请核对现稿')
    original = issuer.save_snapshot(
        contrast.lesson_id, _issued_cards(contrast, 'original', catalog))
    corrected = issuer.save_snapshot(
        contrast.lesson_id, _issued_cards(contrast, 'corrected', catalog))
    records.record(original.number, contrast, 'original')
    records.record(corrected.number, contrast, 'corrected')
    return ContrastIssue(contrast, original, corrected)
