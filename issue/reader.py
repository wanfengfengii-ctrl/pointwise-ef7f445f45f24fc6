"""按领取号读回签件，含对照稿两版的版别与勘误出处。"""
from dataclasses import dataclass

from contrast.store import ContrastIssueStore
from issue.issued_cards import IssuedCardStore, IssuedSet


class IssuedSetNotFound(LookupError):
    pass


@dataclass(frozen=True)
class Reading:
    issued: IssuedSet
    side: str | None = None
    pending_id: int | None = None


def read_reading(store: IssuedCardStore, numbers: ContrastIssueStore, number: int) -> Reading:
    snapshot = store.load_snapshot(number)
    if snapshot is None:
        raise IssuedSetNotFound(f'领取号 {number} 未找到')
    record = numbers.get(number)
    if record is None:
        return Reading(snapshot)
    contrast, side = record
    return Reading(snapshot, side, contrast.pending_id)


def read_issued_set(store: IssuedCardStore, number: int) -> IssuedSet:
    snapshot = store.load_snapshot(number)
    if snapshot is None:
        raise IssuedSetNotFound(f'领取号 {number} 未找到')
    return snapshot
