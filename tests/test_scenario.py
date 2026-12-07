import json
import unittest

from tests.support import EDGE, LEFT, RIGHT, WallCase, base, cell, formal, stroke


class ExhibitionDayTests(WallCase):
    def test_exhibition_day_from_initial_wall_to_reprints(self):
        initial = self.open_wall()
        self.assertEqual(initial, self.open_wall())
        self.take('甲', initial)
        self.take('乙', initial)
        a = self.upload(self.edit('甲', 'A', [LEFT], 'RED')['payload'])
        for station in ('甲', '乙'):
            self.assertEqual(self.take(station, a['revision'])['cells'][0], cell(LEFT, 'RED', stroke('甲', 'A')))
        e1 = self.edit('甲', 'E1', [LEFT])
        e2 = self.edit('乙', 'E2', [LEFT])
        for local in (e1, e2):
            self.assertEqual(local['frame']['cells'][0], cell(LEFT, 'BLUE', base(LEFT)))
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'RED', stroke('甲', 'A')))
        r1 = self.upload(e1['payload'])
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'BLUE', base(LEFT)))
        self.upload(self.edit('甲', 'C', [LEFT], 'RED')['payload'])
        r2 = self.upload(e2['payload'])
        shown_c = self.current()
        actual_late = {'targets': [r1['targets'][LEFT], r2['targets'][LEFT]], 'left': shown_c['cells'][0]}
        expected_late = {'targets': [stroke('甲', 'A'), stroke('甲', 'A')],
                         'left': cell(LEFT, 'RED', stroke('甲', 'C'))}
        self.assertEqual(actual_late, expected_late)
        self.assertEqual(shown_c['revision'], formal(4))
        sample_c = self.seal('午前样', shown_c['revision'])['sample']

        self.take('带班', shown_c['revision'])
        erase_c = self.upload(self.edit('带班', 'E3', [LEFT])['payload'])
        self.assertEqual(erase_c['targets'], {LEFT: stroke('甲', 'C')})
        self.retract('U1', '甲', 'E1')
        after_one = self.current()['cells'][0]
        self.assertEqual(after_one, cell(LEFT, 'BLUE', base(LEFT)))
        after_undo = self.retract('U2', '乙', 'E2')['revision']
        after_two = self.current()['cells'][0]
        self.assertEqual(after_two, cell(LEFT, 'RED', stroke('甲', 'A')))

        self.take('乙', after_undo)
        p = self.edit('乙', 'P', [RIGHT], 'RED')['payload']
        e4 = self.edit('乙', 'E4', [RIGHT, EDGE])['payload']
        before_waiting = self.current()
        waiting = self.upload(e4, status=202)
        self.assertEqual(self.receipt('乙', 'E4', status=202), waiting)
        self.assertEqual(self.current(), before_waiting)
        expected_wait = {'status': 'pending', 'missing': {RIGHT: stroke('乙', 'P')},
                         'unchanged': True, 'unrelated': 'accepted'}
        self.assertNotIn('revision', waiting)
        q = self.upload(self.edit('甲', 'Q', [LEFT], 'GREEN')['payload'])
        actual_wait = {'status': waiting['status'], 'missing': waiting['missing'],
                       'unchanged': before_waiting['revision'] == after_undo, 'unrelated': q['status']}
        self.assertEqual(actual_wait, expected_wait)
        self.upload(p)
        self.assertEqual(self.current()['cells'][1], cell(RIGHT, 'RED', stroke('乙', 'P')))
        self.upload(e4, discard=True)
        first_success = self.receipt('乙', 'E4')
        self.assertEqual(first_success['revision'], formal(10))
        self.reopen()
        resumed = self.upload(e4)
        self.assertEqual(resumed, first_success)
        self.rejects('/sync/upload', 409, 'parameter_conflict', round='R',
                     payload={**e4, 'cells': [RIGHT], 'targets': {RIGHT: stroke('乙', 'P')}})
        self.assertEqual(self.receipt('甲', 'E1'), r1)
        self.assertEqual(self.receipt('乙', 'E2'), r2)

        old = self.retrieve(sample_c)
        expected_old = [cell(LEFT, 'RED', stroke('甲', 'C')), cell(RIGHT, 'BLUE', base(RIGHT)),
                        cell(EDGE, None, None)]
        self.assertEqual(old['cells'], expected_old)
        self.assertEqual(old['revision'], formal(4))
        self.assertEqual(old['provenance']['revision'], formal(4))
        latest = self.current()
        new = self.retrieve(self.seal('午后样', latest['revision'])['sample'])
        expected_final = [cell(LEFT, 'GREEN', stroke('甲', 'Q')), cell(RIGHT, 'BLUE', base(RIGHT)),
                          cell(EDGE, None, None)]
        expected_resume = {'targets': {RIGHT: stroke('乙', 'P'), EDGE: None}, 'print': expected_final}
        actual_resume = {'targets': resumed['targets'], 'print': new['cells']}
        self.assertEqual(actual_resume, expected_resume)
        self.assertEqual(new['revision'], formal(10))
        self.assertEqual(latest['cells'], expected_final)

        self._record('v7', {'left_delivery': ['A', '甲/E1', 'C', '乙/E2', '带班/E3', 'U1', 'U2']},
                     expected_late, actual_late,
                     {'after_undo': [cell(LEFT, 'BLUE', base(LEFT)), cell(LEFT, 'RED', stroke('甲', 'A'))],
                      'old_print': expected_old, 'old_revision': formal(4)},
                     {'after_undo': [after_one, after_two], 'old_print': old['cells'],
                      'old_revision': old['revision']},
                     ['station/erase.py', 'intake/submit.py', 'composition/erasures.py',
                      'composition/retract.py', 'exhibit/retrieve.py'],
                     '逐笔手排左窗蓝底、A、C。E1 和 E2 各遮 A，E3 遮 C。封存取第四次推进的正式画面。')
        self._record('v5', {'right_edits': ['P', 'E4'], 'delivery': ['E4', 'Q', 'P', 'E4']},
                     expected_wait, actual_wait, expected_resume, actual_resume,
                     ['station/erase.py', 'intake/pending.py', 'intake/submit.py', 'exhibit/seal.py'],
                     '右窗 P 尚未正式到达时保留蓝底。Q 属左窗。续办只遮 P，边角一直空白。')

    def _record(self, case_id, inputs, expected, actual, downstream_expected, downstream_actual, paths, oracle):
        report = {'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
                  'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
                  'code_paths': paths, 'oracle': oracle}
        print('POINTWISE_SCENARIO ' + json.dumps(report, ensure_ascii=False, sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
