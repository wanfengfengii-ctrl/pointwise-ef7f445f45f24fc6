from html import escape

from catalog.cues import Cue
from contrast.model import Contrast, allowed_origin_gaps
from contrast.service import ContrastIssue
from workspace.cards import action_form, hidden, notice


_GAP_SYMBOL = {' ': '␠', '\n': '↵', '\t': '⇥'}


def _numbered(text: str) -> str:
    positions = ''.join(
        f'<span><small>{index}</small>{escape(_GAP_SYMBOL.get(character, character))}</span>'
        for index, character in enumerate(text)
    )
    return (f'<div class="positions">{positions}'
            f'<span><small>{len(text)}</small>末尾</span></div>')


def _gap_table(contrast: Contrast, card_id: int) -> str:
    corrected = contrast.card('corrected', card_id)
    rows = []
    for gap in range(len(corrected.text) + 1):
        origins = allowed_origin_gaps(contrast, card_id, gap)
        label = '、'.join(str(origin) for origin in origins) if origins else '不可共插'
        rows.append(f'<li data-gap="{gap}" data-gap-card="{card_id}" '
                    f'data-origins="{",".join(map(str, origins))}">'
                    f'字缝 {gap}：原话可落 {escape(label)}</li>')
    return ('<p>共插落点（勘正版字缝 → 原话版可选位置）：</p>'
            f'<ul class="gaps">{"".join(rows)}</ul>')


def _version_column(title: str, side: str, cue: Cue, text: str) -> str:
    return (f'<section class="version" data-side="{side}" data-card="{cue.card_id}">'
            f'<h3>{escape(title)} · {escape(cue.name)} · 原卡 {cue.card_id}</h3>'
            f'<div class="body" data-contrast-text="{cue.card_id}" data-side="{side}">'
            f'{escape(text)}</div>{_numbered(text)}</section>')


def render_contrast_page(
    contrast: Contrast, cues: dict[int, Cue], message: str = '', signed: ContrastIssue | None = None,
) -> str:
    left, right = cues[contrast.left_id], cues[contrast.right_id]
    columns = []
    for cue in (left, right):
        columns.append(
            '<div class="pair">'
            + _version_column('原话版', 'original', cue, contrast.card('original', cue.card_id).text)
            + _version_column('勘正版', 'corrected', cue, contrast.card('corrected', cue.card_id).text)
            + '</div>'
        )
    cards = f'<div class="contrast">{"".join(columns)}</div>'
    header = (
        f'<h1 data-contrast="{contrast.contrast_id}" data-version="{contrast.version}">'
        f'对照稿 {contrast.contrast_id}</h1>{notice(message)}'
        f'<p data-provenance="{contrast.pending_id}">原卡顺序：{escape(left.name)}'
        f'（原卡 {left.card_id}）→ {escape(right.name)}'
        f'（原卡 {right.card_id}）。勘误出处：待归属改写 {contrast.pending_id}。'
        f'对照版本 {contrast.version}。</p>'
    )
    if signed is not None:
        return header + cards + _render_signed(signed)

    card_options = ''.join(
        f'<option value="{cue.card_id}">{escape(cue.name)} · 原卡 {cue.card_id}</option>'
        for cue in (left, right)
    )
    max_length = max(len(contrast.card('corrected', cue.card_id).text) for cue in (left, right))
    edit_fields = (
        hidden('contrast', contrast.contrast_id) + hidden('version', contrast.version)
        + f'<label>勘正版哪张卡 <select name="card">{card_options}</select></label>'
        + f'<label>起点 <input type="number" name="start" min="0" max="{max_length}" required></label>'
        + f'<label>终点（终点字符不计入选区） '
          f'<input type="number" name="end" min="0" max="{max_length}" required></label>'
        + f'<label>原话版落点（共插时填写；留空且唯一时自动采用） '
          f'<input type="number" name="origin" min="0" max="{max_length}"></label>'
        + '<label>替换文字（留空表示删除；共插须有文字） '
          '<textarea name="replacement" rows="3"></textarea></label>'
    )
    edit = action_form('contrast-edit', '/contrast-edit', edit_fields, '保存共改')
    gaps = _gap_table(contrast, left.card_id) + _gap_table(contrast, right.card_id)
    sign = action_form(
        'contrast-sign', '/contrast-sign',
        hidden('contrast', contrast.contrast_id) + hidden('version', contrast.version),
        '按所见稿签发两版',
    )
    return header + cards + gaps + edit + sign


def _render_signed(issue: ContrastIssue) -> str:
    return (
        '<section data-signed-pair="1">'
        f'<h2>已签发两版</h2>'
        f'<p>原话版领取号 <a data-number="{issue.original.number}" '
        f'href="/read?number={issue.original.number}">{issue.original.number}</a>，'
        f'勘正版领取号 <a data-number="{issue.corrected.number}" '
        f'href="/read?number={issue.corrected.number}">{issue.corrected.number}</a>。'
        '同一勘误出处。</p></section>'
    )
