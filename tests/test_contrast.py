from pathlib import Path

from catalog.intake import load_lesson_packet
from tests.loopback import WebCase, rows, running_app
from workspace.application import create_app

ROOT = Path(__file__).resolve().parent.parent


def resolve_contrast(browser, home, jia, yi, target, replacement='轻声'):
    proof = browser.submit(home, 'pair', left=jia, right=yi)
    edited = browser.submit(proof, 'proof-edit', start=1, end=4, replacement=replacement)
    separated = browser.submit(edited, 'separate')
    return browser.submit(separated, 'resolve', target=target, contrast='1')


def edit(browser, page, card, start, end, replacement, origin=None):
    overrides = {'card': card, 'start': start, 'end': end, 'replacement': replacement}
    if origin is not None:
        overrides['origin'] = origin
    return browser.submit(page, 'contrast-edit', **overrides)


class ContrastCase(WebCase):
    def open_contrast(self, browser=None, home=None, jia=None, yi=None, target=None):
        browser = browser or self.browser
        home = home or self.home
        jia = self.jia if jia is None else jia
        yi = self.yi if yi is None else yi
        target = jia if target is None else target
        return resolve_contrast(browser, home, jia, yi, target)


class ContrastModelTest(ContrastCase):
    def test_versions_take_before_and_after(self):
        page = self.open_contrast()
        self.assertEqual(page.status, 200)
        self.assertEqual(page.contrast_version, 0)
        self.assertEqual(page.contrast_text[('original', self.jia)], '先 慢')
        self.assertEqual(page.contrast_text[('corrected', self.jia)], '先轻声')
        self.assertEqual(page.contrast_text[('original', self.yi)], '读 后')
        self.assertEqual(page.contrast_text[('corrected', self.yi)], ' 后')
        self.assertEqual(page.provenance,
                         rows(self.db, 'SELECT pending_id FROM pending_replacements')[0][0])

    def test_gap_lists_endpoints(self):
        page = self.open_contrast()
        self.assertEqual(page.gaps[(self.yi, 0)], (0, 1))
        self.assertEqual(page.gaps[(self.jia, 1)], ())
        self.assertEqual(page.gaps[(self.jia, 2)], ())

    def test_common_insert_two_landings(self):
        for origin, expected in ((0, '请读 后'), (1, '读请 后')):
            with self.subTest(origin=origin):
                path = Path(self.folder / f'landing-{origin}.sqlite3')
                with running_app(path) as browser:
                    home = browser.get('/')
                    jia, yi, _ = home.order
                    page = resolve_contrast(browser, home, jia, yi, jia)
                    inserted = edit(browser, page, yi, 0, 0, '请', origin=origin)
                    self.assertEqual(inserted.status, 200)
                    self.assertEqual(inserted.contrast_text[('original', yi)], expected)
                    self.assertEqual(inserted.contrast_text[('corrected', yi)], '请 后')

    def test_common_insert_auto_single_landing(self):
        page = self.open_contrast()
        single = edit(self.browser, page, self.yi, 1, 1, '呀')
        self.assertEqual(single.status, 200)
        self.assertEqual(single.contrast_text[('original', self.yi)], '读 呀后')
        self.assertEqual(single.contrast_text[('corrected', self.yi)], ' 呀后')

    def test_common_replace_shared_sequence_then_reuse(self):
        page = self.open_contrast()
        inserted = edit(self.browser, page, self.yi, 0, 0, '请', origin=1)
        self.assertEqual(inserted.contrast_text[('original', self.yi)], '读请 后')
        changed = edit(self.browser, inserted, self.yi, 0, 1, '再请')
        self.assertEqual(changed.status, 200)
        self.assertEqual(changed.contrast_text[('original', self.yi)], '读再请 后')
        self.assertEqual(changed.contrast_text[('corrected', self.yi)], '再请 后')
        again = edit(self.browser, changed, self.yi, 0, 2, '劳驾')
        self.assertEqual(again.status, 200)
        self.assertEqual(again.contrast_text[('original', self.yi)], '读劳驾 后')
        self.assertEqual(again.contrast_text[('corrected', self.yi)], '劳驾 后')

    def test_correction_new_char_split_is_409(self):
        page = self.open_contrast()
        inserted = edit(self.browser, page, self.yi, 0, 0, '请', origin=0)
        self.assertEqual(inserted.contrast_text[('original', self.yi)], '请读 后')
        # 勘正版 [0,2) 为「请 」，原话里被「读」隔开 → 409，两版保留
        bad = edit(self.browser, inserted, self.yi, 0, 2, '错')
        self.assertEqual(bad.status, 409)
        self.assertEqual(bad.contrast_text[('original', self.yi)], '请读 后')
        self.assertEqual(bad.contrast_text[('corrected', self.yi)], '请 后')

    def test_invalid_origin_is_409(self):
        page = self.open_contrast()
        bad = edit(self.browser, page, self.yi, 0, 0, '请', origin=2)
        self.assertEqual(bad.status, 409)
        self.assertEqual(bad.contrast_text[('original', self.yi)], '读 后')

    def test_malformed_selection_is_400(self):
        page = self.open_contrast()
        out_of_range = edit(self.browser, page, self.yi, 0, 9, 'x')
        self.assertEqual(out_of_range.status, 400)
        self.assertEqual(out_of_range.contrast_text[('original', self.yi)], '读 后')
        other_card = edit(self.browser, page, self.bing, 0, 0, 'x', origin=0)
        self.assertEqual(other_card.status, 400)
        self.assertEqual(other_card.contrast_text[('original', self.yi)], '读 后')
        missing = self.browser.get('/contrast', contrast=9999)
        self.assertEqual(missing.status, 404)

    def test_empty_replace_deletes_both(self):
        page = self.open_contrast()
        removed = edit(self.browser, page, self.jia, 0, 1, '')
        self.assertEqual(removed.status, 200)
        self.assertEqual(removed.contrast_text[('original', self.jia)], ' 慢')
        self.assertEqual(removed.contrast_text[('corrected', self.jia)], '轻声')

    def test_stale_version_is_409_and_keeps_versions(self):
        page = self.open_contrast()
        first = edit(self.browser, page, self.yi, 0, 0, '请', origin=1)
        self.assertEqual(first.contrast_version, 1)
        stale = edit(self.browser, page, self.yi, 0, 0, '呀', origin=0)
        self.assertEqual(stale.status, 409)
        self.assertEqual(stale.contrast_text[('original', self.yi)], '读请 后')
        self.assertEqual(stale.contrast_text[('corrected', self.yi)], '请 后')

    def test_ordinary_edit_independent_of_contrast(self):
        page = self.open_contrast()
        card = self.browser.get('/card', card=self.jia)
        edited = self.browser.submit(card, 'card-edit', start=0, end=1, replacement='再')
        self.assertEqual(edited.drafts, {self.jia: '再轻声'})
        reopened = self.browser.get('/contrast', contrast=page.contrast)
        self.assertEqual(reopened.contrast_text[('corrected', self.jia)], '先轻声')
        self.assertEqual(reopened.contrast_text[('original', self.jia)], '先 慢')


class ContrastSignTest(ContrastCase):
    def test_sign_pair_then_read_versions(self):
        page = self.open_contrast()
        signed = self.browser.submit(page, 'contrast-sign')
        self.assertEqual(signed.status, 200)
        self.assertEqual(len(signed.numbers), 2)
        original_number, corrected_number = signed.numbers
        original = self.browser.get('/read', number=original_number)
        corrected = self.browser.get('/read', number=corrected_number)
        self.assertEqual(original.issued_side, 'original')
        self.assertEqual(corrected.issued_side, 'corrected')
        self.assertEqual(original.issued, [(self.jia, 1, '先 慢'), (self.yi, 2, '读 后')])
        self.assertEqual(corrected.issued, [(self.jia, 1, '先轻声'), (self.yi, 2, ' 后')])
        provenance = rows(self.db, 'SELECT pending_id FROM pending_replacements')[0][0]
        self.assertEqual(original.provenance, provenance)
        self.assertEqual(corrected.provenance, provenance)

    def test_stale_sign_is_409_and_issues_nothing(self):
        page = self.open_contrast()
        edit(self.browser, page, self.yi, 0, 0, '请', origin=1)
        before = self.count('issued_sets')
        stale = self.browser.submit(page, 'contrast-sign')
        self.assertEqual(stale.status, 409)
        self.assertEqual(self.count('issued_sets'), before)
        self.assertEqual(self.count('issued_cards'), 0)
        stale_edit = edit(self.browser, page, self.yi, 0, 0, '呀', origin=0)
        self.assertEqual(stale_edit.status, 409)

    def test_sign_uses_seen_version(self):
        page = self.open_contrast()
        changed = edit(self.browser, page, self.yi, 0, 0, '请', origin=1)
        signed = self.browser.submit(changed, 'contrast-sign')
        self.assertEqual(signed.status, 200)
        original_number, corrected_number = signed.numbers
        self.assertEqual(self.browser.get('/read', number=original_number).issued,
                         [(self.jia, 1, '先 慢'), (self.yi, 2, '读请 后')])
        self.assertEqual(self.browser.get('/read', number=corrected_number).issued,
                         [(self.jia, 1, '先轻声'), (self.yi, 2, '请 后')])

    def test_restart_keeps_signed_contrast_and_ordinary(self):
        page = self.open_contrast()
        signed = self.browser.submit(page, 'contrast-sign')
        original_number, corrected_number = signed.numbers
        ordinary = self.browser.submit(self.browser.get('/issue'), 'issue', cards=[self.bing])
        self.assertEqual(ordinary.status, 200)
        create_app(self.db)
        with running_app(self.db) as restarted:
            self.assertEqual(restarted.get('/read', number=original_number).issued_side, 'original')
            self.assertEqual(restarted.get('/read', number=corrected_number).issued_side, 'corrected')
            self.assertEqual(restarted.get('/read', number=original_number).issued,
                             [(self.jia, 1, '先 慢'), (self.yi, 2, '读 后')])
            self.assertEqual(restarted.get('/read', number=ordinary.number).issued,
                             [(self.bing, 3, '合读')])
            self.assertIsNone(restarted.get('/read', number=ordinary.number).issued_side)


class ContrastSameFormTest(ContrastCase):
    def test_same_form_char_not_shared(self):
        proof = self.browser.submit(self.home, 'pair', left=self.jia, right=self.yi)
        edited = self.browser.submit(proof, 'proof-edit', start=2, end=4, replacement='慢')
        separated = self.browser.submit(edited, 'separate')
        page = self.browser.submit(separated, 'resolve', target=self.jia, contrast='1')
        self.assertEqual(page.contrast_text[('original', self.jia)], '先 慢')
        self.assertEqual(page.contrast_text[('corrected', self.jia)], '先 慢')
        bad = edit(self.browser, page, self.jia, 2, 3, '换')
        self.assertEqual(bad.status, 409)
        self.assertEqual(bad.contrast_text[('original', self.jia)], '先 慢')
        self.assertEqual(bad.contrast_text[('corrected', self.jia)], '先 慢')


class ContrastGapPacketTest(WebCase):
    def setUp(self):
        super().setUp()
        packet = load_lesson_packet(ROOT / 'samples' / 'contrast-gap.json')
        self.gap = self.enterContext(running_app(Path(self.folder / 'gap.sqlite3'), packet))
        self.gap_home = self.gap.get('/')
        self.jia, self.yi, self.bing = self.gap_home.order

    def test_gap_packet_flow(self):
        proof = self.gap.submit(self.gap_home, 'pair', left=self.jia, right=self.yi)
        self.assertEqual(proof.proof_text, '先 慢细读 后')
        edited = self.gap.submit(proof, 'proof-edit', start=1, end=5, replacement='轻声')
        separated = self.gap.submit(edited, 'separate')
        card = self.gap.get('/card', card=self.jia)
        self.gap.submit(card, 'card-edit', start=0, end=1, replacement='现在请')
        page = self.gap.submit(separated, 'resolve', target=self.jia, contrast='1')
        self.assertEqual(page.contrast_text[('original', self.jia)], '现在请 慢')
        self.assertEqual(page.contrast_text[('corrected', self.jia)], '现在请轻声')
        self.assertEqual(page.gaps[(self.yi, 0)], (0, 1, 2))
        inserted = edit(self.gap, page, self.yi, 0, 0, '请', origin=1)
        self.assertEqual(inserted.contrast_text[('original', self.yi)], '细请读 后')
        self.assertEqual(inserted.contrast_text[('corrected', self.yi)], '请 后')
