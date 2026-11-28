from collections.abc import Sequence
from html import escape

from catalog.lessons import Lesson
from issue.eligibility import IssueEligibility
from issue.issued_cards import IssuedSet
from issue.reader import Reading
from workspace.cards import action_form, hidden, notice


def render_issue_page(lesson: Lesson, states: Sequence[IssueEligibility], message: str = '') -> str:
    choices = []
    for state in states:
        cue = state.card.cue
        ready = 'yes' if state.ready else 'no'
        status = '可签发' if state.ready else '待归属 · 暂不可签发'
        disabled = '' if state.ready else ' disabled'
        choices.append(
            f'<label data-card-status="{cue.card_id}" data-ready="{ready}">'
            f'<input type="checkbox" name="cards" value="{cue.card_id}"{disabled}> '
            f'{escape(cue.name)} · 原卡 {cue.card_id} · {status}</label>'
        )
    form = action_form('issue', '/issue', hidden('lesson', lesson.lesson_id) + ''.join(choices), '签发所选原卡')
    return f'<h1>签发 · {escape(lesson.title)}</h1>{notice(message)}{form}'


def render_issue_result(issued: IssuedSet) -> str:
    return (f'<h1>签发成功</h1><p>领取号 <a data-number="{issued.number}" '
            f'href="/read?number={issued.number}">{issued.number}</a></p>')


def render_reader_page(issued: IssuedSet | Reading | None = None) -> str:
    field = '<label>领取号 <input name="number" type="number" min="1" required></label>'
    lookup = f'<form id="read" action="/read" method="get">{field}<button>领取</button></form>'
    if issued is None:
        return '<h1>按号领取领读卡</h1>' + lookup
    reading = issued if isinstance(issued, Reading) else Reading(issued)
    snapshot = reading.issued
    side_label = {'original': '原话版', 'corrected': '勘正版'}.get(reading.side or '')
    meta = ''
    if side_label:
        meta = (f'<p data-version-side="{escape(reading.side)}">版别：{escape(side_label)}；'
                f'勘误出处：待归属改写 <span data-provenance="{reading.pending_id}">'
                f'{reading.pending_id}</span>。</p>')
    cards = ''.join(
        f'<section><h2>{card.position}. {escape(card.name)} · 原卡 {card.card_id}</h2>'
        f'<div class="body" data-issued="{card.card_id}" data-position="{card.position}">'
        f'{escape(card.text)}</div></section>'
        for card in snapshot.cards
    )
    kind = (f'<p data-issued-kind="{escape(reading.side)}">{escape(side_label)}签件</p>'
            if side_label else '')
    return (f'<h1>领读签件 {snapshot.number}</h1><p>班次 {escape(snapshot.lesson_id)}</p>'
            f'{meta}{kind}{cards}{lookup}')
