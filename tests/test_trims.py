import unittest
from contextlib import closing

from composition.trims import ADMISSION_BUNDLED, ADMISSION_SEPARATE, configure_admission_policy
from intake.transaction import open_database, write_transaction
from tests.support import EDGE, LEFT, RIGHT, WallCase, base, cell, formal, stroke


def trim_edit(case, station='甲', op_id='C', target='P', cells=None):
    if cells is None:
        cells = [LEFT]
    return case.post('/station/edit', round='R', station=station, id=op_id,
                     kind='trim', target=target, cells=cells)


class TrimValidationTests(WallCase):
    def setUp(self):
        super().setUp()
        self.initial = self.open_wall()
        self.take('甲', self.initial)
        self.paint = self.edit('甲', 'P', [LEFT, RIGHT], 'RED')['payload']

    def test_station_trim_registration_payload(self):
        result = trim_edit(self)
        self.assertEqual(result['sequence'], 2)
        payload = result['payload']
        self.assertEqual(payload['original'], self.paint)
        self.assertEqual(payload['target'], {'round': 'R', 'station': '甲', 'id': 'P'})
        self.assertEqual(payload['cells'], [LEFT])
        self.assertEqual(payload['kind'], 'trim')
        # frame: left reveals blue base, right keeps red P
        self.assertEqual(result['frame']['cells'][:2],
                         [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'RED', stroke('甲', 'P'))])
        # upload retrieval for both the trim and the original paint
        self.assertEqual(self.get('/station/upload', round='R', station='甲', id='C')['payload'], payload)
        self.assertEqual(self.get('/station/upload', round='R', station='甲', id='P')['payload'], self.paint)

    def test_replay_same_params_and_conflict(self):
        first = trim_edit(self)
        again = trim_edit(self)
        self.assertEqual(again, first)
        self.rejects('/station/edit', 409, 'parameter_conflict', round='R', station='甲', id='C',
                     kind='trim', target='P', cells=[RIGHT])

    def test_region_must_be_proper_nonempty_subset(self):
        self.rejects('/station/edit', 400, 'invalid_region', round='R', station='甲', id='C1',
                     kind='trim', target='P', cells=[LEFT, RIGHT])
        self.rejects('/station/edit', 400, 'invalid_region', round='R', station='甲', id='C2',
                     kind='trim', target='P', cells=[])
        self.rejects('/station/edit', 400, 'invalid_region', round='R', station='甲', id='C3',
                     kind='trim', target='P', cells=[EDGE])
        self.rejects('/station/edit', 400, 'invalid_region', round='R', station='甲', id='C4',
                     kind='trim', target='P', cells=[LEFT, LEFT])
        self.rejects('/station/edit', 400, 'invalid_region', round='R', station='甲', id='C5',
                     kind='trim', target='P', cells=['未登记'])
        # nothing registered
        self.get('/station/upload', status=404, round='R', station='甲', id='C1')

    def test_target_validation(self):
        # unknown target -> 404
        self.rejects('/station/edit', 404, 'edit_not_found', round='R', station='甲', id='C',
                     kind='trim', target='NOPE', cells=[LEFT])
        # target must be a paint, not an erase
        self.edit('甲', 'E', [LEFT])
        self.rejects('/station/edit', 409, 'trim_target_invalid', round='R', station='甲', id='C',
                     kind='trim', target='E', cells=[LEFT])
        # non-string target -> 400
        self.rejects('/station/edit', 400, 'invalid_target', round='R', station='甲', id='C',
                     kind='trim', target={'id': 'P'}, cells=[LEFT])

    def test_one_trim_per_paint(self):
        first = trim_edit(self, op_id='C1')
        self.assertEqual(first['payload']['id'], 'C1')
        self.rejects('/station/edit', 409, 'already_trimmed', round='R', station='甲', id='C2',
                     kind='trim', target='P', cells=[RIGHT])
        # replay of the first trim id still returns the same result
        again = trim_edit(self, op_id='C1')
        self.assertEqual(again, first)

    def test_trim_removes_layer_even_when_covered(self):
        # another paint covers left before the trim
        self.edit('甲', 'D', [LEFT], 'GREEN')
        result = trim_edit(self)
        self.assertEqual(result['frame']['cells'][0], cell(LEFT, 'GREEN', stroke('甲', 'D')))
        # erase after trim on left pops the green D, then blue base
        erase = self.edit('甲', 'E', [LEFT])['payload']
        self.assertEqual(erase['targets'], {LEFT: stroke('甲', 'D')})

    def test_trim_survives_local_erase_of_target_cell(self):
        self.edit('甲', 'E', [LEFT])
        result = trim_edit(self, op_id='C3', cells=[RIGHT])
        self.assertEqual(result['frame']['cells'][:2],
                         [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'BLUE', base(RIGHT))])
        later = self.edit('甲', 'E2', [RIGHT])['payload']
        self.assertEqual(later['targets'], {RIGHT: base(RIGHT)})

    def test_missing_fields_are_400(self):
        good = {'round': 'R', 'station': '甲', 'id': 'C', 'kind': 'trim',
                'target': 'P', 'cells': [LEFT]}
        for removed in ('target', 'cells'):
            data = dict(good)
            del data[removed]
            self.rejects('/station/edit', 400, 'invalid_fields', **data)

    def test_review_route_unknown_kind(self):
        self.rejects('/station/edit', 400, 'invalid_kind', round='R', station='甲', id='X',
                     kind='dance', target='P', cells=[LEFT])


class TrimCentralTests(WallCase):
    policy = ADMISSION_SEPARATE

    def setUp(self):
        super().setUp()
        with closing(open_database(self.db_path)) as db, write_transaction(db):
            configure_admission_policy(db, 'R', self.policy)
        self.initial = self.open_wall()
        self.take('甲', self.initial)
        self.take('乙', self.initial)
        self.paint = self.edit('甲', 'P', [LEFT, RIGHT], 'RED')['payload']
        self.cut = trim_edit(self)['payload']

    def test_central_acceptance_separate(self):
        receipt = self.upload(self.cut)
        self.assertEqual(receipt['status'], 'accepted')
        self.assertEqual(receipt['kind'], 'trim')
        self.assertEqual(receipt['cells'], [LEFT])
        self.assertEqual(receipt['target'], {'round': 'R', 'station': '甲', 'id': 'P'})
        self.assertIs(receipt['admitted_original'], False)
        self.assertEqual(receipt['revision'], formal(1))
        # receipt lookup
        self.assertEqual(self.receipt('甲', 'C'), receipt)
        # paint not admitted yet
        self.receipt('甲', 'P', status=404)
        # wall keeps blue on both windows since P is not admitted
        frame = self.current()
        self.assertEqual(frame['revision'], formal(1))
        self.assertEqual(frame['cells'][:2],
                         [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'BLUE', base(RIGHT))])

    def test_replay_after_reopen(self):
        receipt = self.upload(self.cut)
        self.reopen()
        self.assertEqual(self.upload(self.cut), receipt)
        self.assertEqual(self.receipt('甲', 'C'), receipt)

    def test_second_trim_id_on_same_paint_rejected_centrally(self):
        self.upload(self.cut)
        other = {**self.cut, 'id': 'C2', 'cells': [RIGHT]}
        self.upload(other, status=409)
        # the first trim is unaffected and replays
        self.assertEqual(self.upload(self.cut), self.receipt('甲', 'C'))

    def test_trim_replay_with_changed_params_rejected(self):
        self.upload(self.cut)
        changed = {**self.cut, 'cells': [RIGHT]}
        self.upload(changed, status=409)

    def test_embedded_original_mismatch_rejected(self):
        forged = {**self.cut, 'original': {**self.paint, 'color': 'GREEN'}}
        self.upload(forged, status=409)
        # no receipt created
        self.receipt('甲', 'C', status=404)

    def test_late_paint_must_match_trim_original(self):
        self.upload(self.cut)
        self.upload({**self.paint, 'color': 'GREEN'}, status=409)
        receipt = self.upload(self.paint)
        # paint receipt keeps full original region
        self.assertEqual(receipt['cells'], [LEFT, RIGHT])
        # left still trimmed
        frame = self.current()
        self.assertEqual(frame['cells'][:2],
                         [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'RED', stroke('甲', 'P'))])

    def test_paint_first_then_trim_admitted_flag_false(self):
        first = self.upload(self.paint)
        receipt = self.upload(self.cut)
        self.assertIs(receipt['admitted_original'], False)
        self.assertGreater(receipt['revision']['seq'], first['revision']['seq'])
        self.assertEqual(self.receipt('甲', 'P'), first)

    def test_old_erase_pending_then_trim_then_paint(self):
        # station 乙 paints its own P2 and registers an erase referencing it before delivery
        self.edit('乙', 'P2', [LEFT, RIGHT], 'GREEN')
        erase = self.edit('乙', 'E', [LEFT, RIGHT])['payload']
        self.assertEqual(erase['targets'],
                         {LEFT: stroke('乙', 'P2'), RIGHT: stroke('乙', 'P2')})
        pending = self.upload(erase, status=202)
        self.assertEqual(pending['missing'],
                         {LEFT: stroke('乙', 'P2'), RIGHT: stroke('乙', 'P2')})
        self.upload(self.cut)
        # the missing paint arrives -> erasure still pending until re-submitted
        p2 = self.edit('乙', 'P2', [LEFT, RIGHT], 'GREEN')['payload']
        self.upload(p2)
        self.assertEqual(self.receipt('乙', 'E', status=202), pending)
        accepted = self.upload(erase)
        self.assertEqual(accepted['targets'],
                         {LEFT: stroke('乙', 'P2'), RIGHT: stroke('乙', 'P2')})
        frame = self.current()
        # P2 masked on both windows; under bundled policy 甲's P still shows red on the right
        self.assertEqual(frame['cells'][0]['color'], 'BLUE')
        self.assertEqual(frame['cells'][1]['color'],
                         'RED' if self.policy == ADMISSION_BUNDLED else 'BLUE')
        self.assertEqual(frame['cells'][1]['origin'],
                         stroke('甲', 'P') if self.policy == ADMISSION_BUNDLED else base(RIGHT))

    def test_trim_then_erase_on_retained_cell_and_retract(self):
        self.upload(self.cut)
        self.upload(self.paint)
        erase = self.edit('乙', 'E', [LEFT, RIGHT])['payload']
        self.upload(erase)
        self.current()
        self.retract('U', '乙', 'E')
        frame = self.current()
        # retraction does not restore the trimmed left
        self.assertEqual(frame['cells'][:2],
                         [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'RED', stroke('甲', 'P'))])

    def test_trim_references_other_station_rejected(self):
        foreign = {**self.cut,
                   'target': {'round': 'R', 'station': '乙', 'id': 'P'},
                   'original': {**self.paint, 'station': '乙'}}
        self.upload(foreign, status=409)

    def test_trim_wrong_round_rejected(self):
        self.rejects('/sync/upload', 400, 'wrong_round', round='S', payload=self.cut)

    def test_invalid_trim_payload_shapes(self):
        base = dict(self.cut)
        bad_original = {**base, 'original': {**self.paint, 'kind': 'erase'}}
        self.upload(bad_original, status=400)
        bad_target = {**base, 'target': {'round': 'R', 'station': '甲'}}
        self.upload(bad_target, status=400)
        empty_cells = {**base, 'cells': []}
        self.upload(empty_cells, status=400)
        full_cells = {**base, 'cells': [LEFT, RIGHT]}
        self.upload(full_cells, status=400)

    def test_frozen_revision_and_sample_unchanged(self):
        first = self.upload(self.paint)
        sample = self.seal('OLD', first['revision'])['sample']
        saved = self.retrieve(sample)
        self.upload(self.cut)
        self.assertEqual(self.retrieve(sample), saved)

    def test_recheckout_same_revision_keeps_local_trim_payloads(self):
        self.upload(self.cut, discard=True)
        again = self.take('甲', self.initial)
        self.assertEqual(again['cells'][:2],
                         [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'RED', stroke('甲', 'P'))])
        self.assertEqual(self.get('/station/upload', round='R', station='甲', id='C')['payload'], self.cut)

    def test_foreign_station_cannot_trim_foreign_paint(self):
        self.rejects('/station/edit', 404, 'edit_not_found', round='R', station='乙', id='C',
                     kind='trim', target='P', cells=[LEFT])

    def test_central_unknown_reference_is_404(self):
        ghost = {**self.cut, 'id': 'CG',
                 'target': {'round': 'R', 'station': '甲', 'id': 'GHOST'},
                 'original': {**self.paint, 'id': 'GHOST'}}
        self.upload(ghost, status=404)


class TrimBundledTests(TrimCentralTests):
    policy = ADMISSION_BUNDLED

    @unittest.skip('separate-admission semantics do not apply under bundled policy')
    def test_central_acceptance_separate(self):
        pass

    def test_central_acceptance_bundled(self):
        receipt = self.upload(self.cut)
        self.assertIs(receipt['admitted_original'], True)
        # paint admitted in the same revision
        paint_receipt = self.receipt('甲', 'P')
        self.assertEqual(paint_receipt['revision'], receipt['revision'])
        self.assertEqual(paint_receipt['cells'], [LEFT, RIGHT])
        frame = self.current()
        self.assertEqual(frame['cells'][:2],
                         [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'RED', stroke('甲', 'P'))])

    def test_late_paint_replays_bundled_receipt(self):
        receipt = self.upload(self.cut)
        paint_receipt = self.receipt('甲', 'P')
        late = self.upload(self.paint)
        self.assertEqual(late, paint_receipt)
        self.reopen()
        self.assertEqual(self.upload(self.cut), receipt)
        self.assertEqual(self.upload(self.paint), paint_receipt)

    def test_bundled_then_intervening_paint_ordering(self):
        cut_receipt = self.upload(self.cut)
        q = self.upload(self.edit('乙', 'Q', [RIGHT], 'GREEN')['payload'])
        original = self.upload(self.paint)
        self.assertEqual(original['revision'], cut_receipt['revision'])
        self.assertEqual(self.current()['revision'], q['revision'])
        self.assertEqual(self.current()['cells'][:2],
                         [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'GREEN', stroke('乙', 'Q'))])


if __name__ == '__main__':
    unittest.main(verbosity=2)
