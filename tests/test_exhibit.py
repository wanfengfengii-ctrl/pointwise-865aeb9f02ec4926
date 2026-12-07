from hashlib import sha256
import json

from tests.support import EDGE, LEFT, RIGHT, WallCase, base, cell, formal, stroke


class ExhibitTests(WallCase):
    def test_v8_fixed_print_survives_new_edits_and_reopen(self):
        revision = self.post('/round/open', round='R', cells=['z', 'a'], base={'z': 'BLUE'})['revision']
        self.take('甲', revision)
        marked = self.upload(self.edit('甲', 'A', ['z'], 'RED')['payload'])
        issued = self.seal('S', marked['revision'])
        old = self.retrieve(issued['sample'])
        self.assertEqual(old['cells'], [cell('z', 'RED', stroke('甲', 'A')), cell('a', None, None)])
        self.assertEqual(old['revision'], formal(1))
        self.upload(self.edit('甲', 'C', ['z', 'a'], 'GREEN')['payload'])
        self.reopen()
        self.assertEqual(self.retrieve(issued['sample']), old)
        self.assertEqual(self.seal('S', marked['revision']), issued)
        latest = self.current()['revision']
        self.rejects('/exhibit/seal', 409, 'parameter_conflict', round='R', id='S', revision=latest)
        self.assertEqual(self.retrieve(issued['sample']), old)
        self.assertNotEqual(self.seal('T', latest)['sample'], issued['sample'])
        self.assertEqual(self.get('/exhibit/retrieve', status=404, sample='9999'), {'error': 'sample_not_found'})

    def test_v8_source_and_order_include_same_color_replacement(self):
        initial = self.post('/round/open', round='R', cells=['z', 'm', 'a'], base={'z': 'BLUE'})['revision']
        self.take('甲', initial)
        first = self.upload(self.edit('甲', 'A', ['m'], 'RED')['payload'])
        old_sample = self.seal('old', first['revision'])['sample']
        second = self.upload(self.edit('甲', 'C', ['m'], 'RED')['payload'])
        new_sample = self.seal('new', second['revision'])['sample']
        expected_old = [cell('z', 'BLUE', base('z')), cell('m', 'RED', stroke('甲', 'A')),
                        cell('a', None, None)]
        old = self.retrieve(old_sample)
        new = self.retrieve(new_sample)
        self.assertEqual(old['cells'], expected_old)
        self.assertEqual(new['cells'][1], cell('m', 'RED', stroke('甲', 'C')))
        basis = {'revision': formal(1), 'cells': expected_old}
        expected_digest = sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True,
                                            separators=(',', ':')).encode('utf-8')).hexdigest()
        self.assertEqual(old['provenance'], {'revision': formal(1), 'sha256': expected_digest})
        self.assertNotEqual(old['provenance'], new['provenance'])

    def test_v10_only_confirmed_revision_can_be_sealed(self):
        revision = self.open_wall()
        self.take('甲', revision)
        old_sample = self.seal('old', revision)['sample']
        local = self.edit('甲', 'unsubmitted', [EDGE], 'GREEN')['frame']['revision']
        self.rejects('/exhibit/seal', 400, 'formal_revision_required', round='R', id='attempt', revision=local)
        self.rejects('/exhibit/seal', 404, 'revision_not_found', round='R', id='attempt', revision=formal(1))
        self.assertEqual(self.retrieve(old_sample)['cells'][2], cell(EDGE, None, None))
        self.assertEqual(self.get('/exhibit/retrieve', status=404, sample=str(int(old_sample) + 1)),
                         {'error': 'sample_not_found'})

    def test_v10_local_revision_scope_with_matching_formal_sequence(self):
        revision = self.open_wall()
        self.take('甲', revision)
        self.take('乙', revision)
        local = self.edit('甲', 'local-only', [LEFT], 'GREEN')['frame']['revision']
        formal_result = self.upload(self.edit('乙', 'public', [RIGHT], 'RED')['payload'])['revision']
        self.assertEqual(local['seq'], formal_result['seq'])
        old = self.seal('old', formal_result)['sample']
        self.rejects('/exhibit/seal', 400, 'formal_revision_required', round='R', id='attempt', revision=local)
        self.assertEqual(self.get('/exhibit/retrieve', status=404, sample=str(int(old) + 1)),
                         {'error': 'sample_not_found'})
        self.assertEqual(self.retrieve(old)['cells'], [cell(LEFT, 'BLUE', base(LEFT)),
                                                      cell(RIGHT, 'RED', stroke('乙', 'public')),
                                                      cell(EDGE, None, None)])
        self.assertEqual(self.seal('attempt', formal_result)['revision'], formal_result)
