import json
import unittest

from tests.loopback import ROOT, WebCase


class DayTest(WebCase):
    def test_classroom_day(self):
        sample = json.loads((ROOT / 'samples' / 'forms.json').read_text(encoding='utf-8'))
        guide = self.browser.submit(self.home, 'guide', **sample['guide'])
        self.assertEqual(guide.status, 200)
        ids = dict(zip(sample['guide']['keys'].split(), guide.order, strict=True))
        before = self.browser.submit(self.browser.get('/issue'), 'issue', cards=[ids['jia'], ids['yi']])
        self.assertEqual(before.status, 200)
        pair = {field: ids[key] for field, key in sample['pair'].items()}
        proof = self.browser.submit(guide, 'pair', **pair)
        self.assertEqual((proof.status, proof.proof_text, proof.boundary), (200, '先 慢读 后', 3))
        edited_proof = self.browser.submit(proof, 'proof-edit', **sample['proof_edit'])
        self.assertEqual((edited_proof.status, edited_proof.proof_text), (200, '先轻声 后'))
        separated = self.browser.submit(edited_proof, 'separate')
        self.assertEqual(separated.status, 200)
        self.assertEqual(list(separated.replacements.values()), ['轻声'])
        self.assertEqual(separated.ready, {ids['jia']: False, ids['yi']: False})
        issue_selection = [ids[key] for key in sample['issue']['cards']]
        blocked = self.browser.submit(self.browser.get('/issue'), 'issue', cards=issue_selection)
        self.assertEqual((blocked.status, blocked.number, self.count('issued_sets')), (409, None, 1))
        edit_fields = dict(sample['card_edit'])
        card = self.browser.get('/card', card=ids[edit_fields.pop('card')])
        changed = self.browser.submit(card, 'card-edit', **edit_fields)
        self.assertEqual((changed.status, changed.drafts), (200, {ids['jia']: '现在请 慢'}))
        target = ids[sample['resolve']['target']]
        decided = self.browser.submit(separated, 'resolve', target=target)
        expected = {ids['jia']: '现在请', ids['yi']: '轻声 后'}
        self.assertEqual((decided.status, decided.drafts, decided.confirmed), (200, expected, target))
        self.assertEqual(decided.ready, {ids['jia']: True, ids['yi']: True})
        accepted = self.count('draft_revisions')
        self.assertEqual(self.browser.submit(separated, 'resolve', target=target).status, 409)
        self.assertEqual(self.count('draft_revisions'), accepted)
        issued = self.browser.submit(self.browser.get('/issue'), 'issue', cards=issue_selection)
        self.assertEqual(issued.status, 200)
        frozen = self.browser.get('/read', number=issued.number)
        frozen_expected = [(ids['jia'], 1, '现在请'), (ids['yi'], 2, '轻声 后')]
        self.assertEqual((frozen.status, frozen.issued), (200, frozen_expected))
        old = self.browser.get('/read', number=before.number)
        self.assertEqual(old.issued, [(ids['jia'], 1, '先 慢'), (ids['yi'], 2, '读 后')])
        evidence = {
            'case_id': 'v8.longer_independent_edit',
            'input': {'left': '先 慢', 'right': '读 后', **sample},
            'expected': expected,
            'actual': decided.drafts,
            'downstream_expected': frozen_expected,
            'downstream_actual': frozen.issued,
            'code_paths': ['workspace/proof_page.py', 'workspace/forms.py', 'proofs/projection.py',
                           'proofs/separation.py', 'proofs/resolution.py', 'issue/batches.py',
                           'issue/issued_cards.py'],
            'oracle': '手算 [1,4) 覆盖甲的空格、慢和乙的读。甲的新前缀留存，整笔轻声归乙。签件按编排顺序列甲、乙。',
        }
        print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False), flush=True)

    def test_contrast_reading_day(self):
        """对照领读：跨卡勘误后开对照稿，选字缝共插，成对签出并在网页按号读回。"""
        proof = self.browser.submit(self.home, 'pair', left=self.jia, right=self.yi)
        self.assertEqual((proof.proof_text, proof.boundary), ('先 慢读 后', 3))
        crossed = self.browser.submit(proof, 'proof-edit', start=1, end=4, replacement='轻声')
        separated = self.browser.submit(crossed, 'separate')
        contrast = self.browser.submit(separated, 'resolve', target=self.jia, contrast='1')
        self.assertEqual(contrast.status, 200)
        self.assertEqual(contrast.contrast_text[('original', self.jia)], '先 慢')
        self.assertEqual(contrast.contrast_text[('corrected', self.jia)], '先轻声')
        self.assertEqual(contrast.contrast_text[('original', self.yi)], '读 后')
        self.assertEqual(contrast.contrast_text[('corrected', self.yi)], ' 后')
        self.assertEqual(contrast.gaps[(self.yi, 0)], (0, 1))
        chosen = self.browser.submit(contrast, 'contrast-edit', card=self.yi, start=0, end=0,
                                     replacement='请', origin=1)
        self.assertEqual(chosen.contrast_text[('original', self.yi)], '读请 后')
        self.assertEqual(chosen.contrast_text[('corrected', self.yi)], '请 后')
        signed = self.browser.submit(chosen, 'contrast-sign')
        self.assertEqual(signed.status, 200)
        self.assertEqual(len(signed.numbers), 2)
        original_number, corrected_number = signed.numbers
        original = self.browser.get('/read', number=original_number)
        corrected = self.browser.get('/read', number=corrected_number)
        expected_original = [(self.jia, 1, '先 慢'), (self.yi, 2, '读请 后')]
        expected_corrected = [(self.jia, 1, '先轻声'), (self.yi, 2, '请 后')]
        self.assertEqual(original.issued, expected_original)
        self.assertEqual(corrected.issued, expected_corrected)
        self.assertEqual((original.issued_side, corrected.issued_side), ('original', 'corrected'))
        self.assertEqual(original.provenance, corrected.provenance)
        evidence = {
            'case_id': 'v8.contrast_reading',
            'input': {'left': '先 慢', 'right': '读 后', 'proof_edit': '[1,4)→轻声',
                      'gap_choice': '乙字缝0 → 原话落点1 → 共插请'},
            'contrast_original': {'jia': contrast.contrast_text[('original', self.jia)],
                                  'yi': chosen.contrast_text[('original', self.yi)]},
            'contrast_corrected': {'jia': contrast.contrast_text[('corrected', self.jia)],
                                   'yi': chosen.contrast_text[('corrected', self.yi)]},
            'original_issued': original.issued,
            'corrected_issued': corrected.issued,
            'numbers': [original_number, corrected_number],
            'provenance': original.provenance,
            'code_paths': ['contrast/model.py', 'contrast/store.py', 'contrast/service.py',
                           'proofs/resolution.py', 'workspace/contrast_page.py',
                           'workspace/teacher_actions.py', 'workspace/issue_page.py'],
            'oracle': '勘误 [1,4) 归甲；乙原话「读 后」勘正「 后」。乙字缝0可落原话0或1，选1把请插在读后。'
                      '两版按各自号码签发，同一勘误出处。',
        }
        print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
