from tests.support import EDGE, LEFT, RIGHT, WallCase, base, cell, formal, stroke


class SyncTests(WallCase):
    def test_v5_wait_then_retry_without_blocking_unrelated_paint(self):
        initial = self.open_wall()
        self.take('乙', initial)
        self.take('甲', initial)
        paint = self.edit('乙', 'P', [RIGHT], 'RED')['payload']
        erase = self.edit('乙', 'E', [RIGHT, EDGE])['payload']
        original_wall = self.current()
        pending = self.upload(erase, status=202)
        self.assertEqual(pending, {'status': 'pending', 'round': 'R', 'station': '乙', 'id': 'E',
                                   'missing': {RIGHT: stroke('乙', 'P')}})
        self.assertEqual(self.receipt('乙', 'E', status=202), pending)
        self.assertEqual(self.current(), original_wall)
        self.rejects('/wall/retract', 409, 'target_pending', round='R', id='undo',
                     target={'round': 'R', 'station': '乙', 'id': 'E'})
        other = self.upload(self.edit('甲', 'Q', [LEFT], 'GREEN')['payload'])
        self.assertEqual(other['revision'], formal(1))
        self.assertEqual(self.current()['cells'][1], cell(RIGHT, 'BLUE', base(RIGHT)))
        self.upload(paint)
        self.assertEqual(self.current()['cells'][1], cell(RIGHT, 'RED', stroke('乙', 'P')))
        self.assertEqual(self.receipt('乙', 'E', status=202), pending)
        accepted = self.upload(erase)
        self.assertEqual(accepted['revision'], formal(3))
        self.assertEqual(accepted['targets'], {RIGHT: stroke('乙', 'P'), EDGE: None})
        self.assertEqual(self.receipt('乙', 'E'), accepted)
        self.assertEqual(self.current()['cells'], [cell(LEFT, 'GREEN', stroke('甲', 'Q')),
                                                   cell(RIGHT, 'BLUE', base(RIGHT)), cell(EDGE, None, None)])

    def test_v5_wait_all_targets(self):
        initial = self.open_wall()
        self.take('乙', initial)
        left = self.edit('乙', 'L', [LEFT], 'RED')['payload']
        right = self.edit('乙', 'R1', [RIGHT], 'GREEN')['payload']
        erase = self.edit('乙', 'E', [LEFT, RIGHT])['payload']
        pending = self.upload(erase, status=202)
        self.assertEqual(pending['missing'], {LEFT: stroke('乙', 'L'), RIGHT: stroke('乙', 'R1')})
        changed = {**erase, 'cells': [LEFT], 'targets': {LEFT: stroke('乙', 'L')}}
        self.rejects('/sync/upload', 409, 'parameter_conflict', round='R', payload=changed)
        self.assertEqual(self.receipt('乙', 'E', status=202), pending)
        self.upload(right)
        self.take('甲', initial)
        unrelated = self.upload(self.edit('甲', 'U', [EDGE], 'RED')['payload'])
        self.reopen()
        pending = self.upload(erase, status=202)
        self.assertEqual(pending['missing'], {LEFT: stroke('乙', 'L')})
        self.assertEqual(self.current()['revision'], unrelated['revision'])
        self.assertEqual(self.current()['cells'][1], cell(RIGHT, 'GREEN', stroke('乙', 'R1')))
        self.upload(left)
        self.assertEqual(self.upload(erase)['targets'],
                         {LEFT: stroke('乙', 'L'), RIGHT: stroke('乙', 'R1')})
        self.assertEqual(self.current()['cells'], [cell(LEFT, 'BLUE', base(LEFT)),
                                                   cell(RIGHT, 'BLUE', base(RIGHT)),
                                                   cell(EDGE, 'RED', stroke('甲', 'U'))])

    def test_v5_foreign_short_id(self):
        revision = self.open_wall()
        for station in ('甲', '乙'):
            self.take(station, revision)
        own = self.edit('乙', 'P', [RIGHT], 'RED')['payload']
        erase = self.edit('乙', 'E', [RIGHT])['payload']
        self.upload(self.edit('甲', 'P', [RIGHT], 'RED')['payload'])
        pending = self.upload(erase, status=202)
        self.assertEqual(pending['missing'], {RIGHT: stroke('乙', 'P')})
        self.assertEqual(self.current()['cells'][1], cell(RIGHT, 'RED', stroke('甲', 'P')))
        self.upload(own)
        self.assertEqual(self.upload(erase)['targets'], {RIGHT: stroke('乙', 'P')})
        self.assertEqual(self.current()['cells'][1], cell(RIGHT, 'RED', stroke('甲', 'P')))

    def test_v6_lost_response_reopen_and_changed_retry(self):
        self.take('乙', self.open_wall())
        self.upload(self.edit('乙', 'P', [RIGHT], 'RED')['payload'])
        erase = self.edit('乙', 'E', [RIGHT])['payload']
        self.upload(erase, discard=True)
        first = self.receipt('乙', 'E')
        self.assertEqual(first, {'status': 'accepted', 'round': 'R', 'station': '乙', 'id': 'E',
                                 'kind': 'erase', 'cells': [RIGHT], 'revision': formal(2),
                                 'targets': {RIGHT: stroke('乙', 'P')}})
        before = self.current()
        self.reopen()
        self.assertEqual(self.receipt('乙', 'E'), first)
        self.assertEqual(self.upload(erase), first)
        changed = {**erase, 'targets': {RIGHT: base(RIGHT)}}
        self.rejects('/sync/upload', 409, 'parameter_conflict', round='R', payload=changed)
        self.assertEqual(self.current(), before)
        self.assertEqual(self.receipt('乙', 'E'), first)

    def test_known_wrong_cell_is_rejected_before_any_effect(self):
        self.take('乙', self.open_wall())
        self.upload(self.edit('乙', 'P', [LEFT], 'RED')['payload'])
        before = self.current()
        proposal = {'round': 'R', 'station': '乙', 'id': 'E', 'kind': 'erase', 'cells': [LEFT, RIGHT],
                    'targets': {LEFT: stroke('乙', 'P'), RIGHT: stroke('乙', 'P')}}
        self.rejects('/sync/upload', 400, 'invalid_target', round='R', payload=proposal)
        self.rejects('/sync/upload', 400, 'wrong_round', round='S', payload=proposal)
        self.assertEqual(self.receipt('乙', 'E', status=404), {'error': 'receipt_not_found'})
        self.assertEqual(self.current(), before)
