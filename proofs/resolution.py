from dataclasses import dataclass

from catalog.cues import CueCatalog
from contrast.model import Contrast, new_contrast
from contrast.store import ContrastStore
from drafts.cards import DraftCard, DraftStore
from drafts.edits import EditCommand, commit_card_edits
from drafts.ranges import TextRange, validate_range
from drafts.revisions import RevisionStore
from proofs.pending import PendingReplacement, PendingSpan, PendingStore, ResolutionConflict


@dataclass(frozen=True)
class ResolutionResult:
    pending: PendingReplacement
    cards: tuple[DraftCard, ...]
    contrast: Contrast | None = None


def locate_pending_span(
    origin: PendingSpan, current: DraftCard, revisions: RevisionStore
) -> TextRange:
    span = origin.span
    version = origin.revision
    for change in revisions.changes_after(origin.card_id, version):
        if change.version != version + 1:
            raise ResolutionConflict('原卡的修订链不连续')
        if change.span.end <= span.start:
            span = span.shifted(len(change.replacement) - change.span.length)
        elif change.span.start < span.end:
            raise ResolutionConflict('已有修订与待归属范围相交')
        version = change.version
    if current.card_id != origin.card_id or current.revision != version:
        raise ResolutionConflict('当前稿与待归属范围无法对应')
    return validate_range(current.text, span)


def _plan(
    pending: PendingStore, drafts: DraftStore, revisions: RevisionStore,
    pending_id: int, target_id: int,
) -> tuple[PendingReplacement, list[tuple[DraftCard, TextRange, str]]]:
    item = pending.get(pending_id)
    if item.target_id is not None:
        raise ResolutionConflict('该改写已结清，请打开拆回结果查看去向')
    if target_id not in item.candidates:
        raise ResolutionConflict('请选择本次改写的候选原卡')
    edits = []
    for origin in item.spans:
        card = drafts.get_current(origin.card_id)
        span = locate_pending_span(origin, card, revisions)
        replacement = item.replacement if card.card_id == target_id else ''
        edits.append((card, span, replacement))
    return item, edits


def resolve_replacement(
    pending: PendingStore, drafts: DraftStore, revisions: RevisionStore,
    pending_id: int, target_id: int,
) -> ResolutionResult:
    item, plan = _plan(pending, drafts, revisions, pending_id, target_id)
    cards = commit_card_edits(
        drafts, revisions, [(card, EditCommand(span, text)) for card, span, text in plan],
        f'resolution:{pending_id}',
    )
    return ResolutionResult(pending.mark_resolved(pending_id, target_id), cards)


def resolve_with_contrast(
    pending: PendingStore, drafts: DraftStore, revisions: RevisionStore,
    contrasts: ContrastStore, catalog: CueCatalog, pending_id: int, target_id: int,
) -> ResolutionResult:
    """确认归属，同时以确认紧前的两张工作卡生成原话版与勘正版。"""
    item, plan = _plan(pending, drafts, revisions, pending_id, target_id)
    specs = {card.card_id: (card.text, span.start, span.end, text) for card, span, text in plan}
    card_ids = (item.left.card_id, item.right.card_id)
    lesson_id = catalog.get(card_ids[0]).lesson_id
    contrast = new_contrast(
        lesson_id=lesson_id, proof_id=item.proof_id, pending_id=item.pending_id,
        left_id=card_ids[0], right_id=card_ids[1], specs=specs,
    )
    cards = commit_card_edits(
        drafts, revisions, [(card, EditCommand(span, text)) for card, span, text in plan],
        f'resolution:{pending_id}',
    )
    resolved = pending.mark_resolved(pending_id, target_id)
    stored = contrasts.create(contrast)
    return ResolutionResult(resolved, cards, stored)
