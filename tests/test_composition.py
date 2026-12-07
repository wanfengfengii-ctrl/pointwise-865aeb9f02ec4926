from tests.support import EDGE, LEFT, RIGHT, WallCase, base, cell, stroke


class CompositionTests(WallCase):
    def test_v3_online_paint_and_erase_reveal_blue(self):
        self.take('甲', self.open_wall())
        painted = self.upload(self.edit('甲', 'A', [LEFT], 'RED')['payload'])
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'RED', stroke('甲', 'A')))
        self.take('甲', painted['revision'])
        erased = self.upload(self.edit('甲', 'E', [LEFT])['payload'])
        self.assertEqual(erased['targets'], {LEFT: stroke('甲', 'A')})
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'BLUE', base(LEFT)))

    def _late_pair(self):
        self.take('甲', self.open_wall())
        shared = self.upload(self.edit('甲', 'A', [LEFT], 'RED')['payload'])['revision']
        self.take('甲', shared)
        self.take('乙', shared)
        first = self.edit('甲', 'E', [LEFT])
        second = self.edit('乙', 'E', [LEFT])
        self.assertEqual(second['frame']['cells'][0], cell(LEFT, 'BLUE', base(LEFT)))
        accepted_first = self.upload(first['payload'])
        new_paint = self.upload(self.edit('甲', 'C', [LEFT], 'RED')['payload'])
        return second, accepted_first, new_paint

    def test_v7_station_witness_survives_late_delivery(self):
        second, _, _ = self._late_pair()
        outgoing = self.get('/station/upload', round='R', station='乙', id='E')['payload']
        self.assertEqual(outgoing, second['payload'])
        self.assertEqual(outgoing.get('targets'), {LEFT: stroke('甲', 'A')})
        late = self.upload(outgoing)
        self.assertEqual(late['targets'], {LEFT: stroke('甲', 'A')})
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'RED', stroke('甲', 'C')))

    def test_v7_shared_erasers_and_independent_retractions(self):
        second, received_first, new_paint = self._late_pair()
        self.take('带班', new_paint['revision'])
        erase_c = self.edit('带班', 'hide-C', [LEFT])['payload']
        received_second = self.upload(second['payload'])
        expected = {LEFT: stroke('甲', 'A')}
        self.assertEqual((received_first['targets'], received_second['targets']), (expected, expected))
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'RED', stroke('甲', 'C')))
        retained_c = self.seal('C-样', received_second['revision'])['sample']
        self.assertEqual(self.upload(erase_c)['targets'], {LEFT: stroke('甲', 'C')})
        undo_one = self.retract('undo-1', '甲', 'E')
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'BLUE', base(LEFT)))
        retained_blue = self.seal('蓝样', undo_one['revision'])['sample']
        undo_two = self.retract('undo-2', '乙', 'E')
        self.assertEqual(self.current()['revision'], undo_two['revision'])
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'RED', stroke('甲', 'A')))
        retained_a = self.seal('A-样', undo_two['revision'])['sample']
        self.assertEqual(self.retract('undo-1', '甲', 'E'), undo_one)
        self.rejects('/wall/retract', 409, 'parameter_conflict', round='R', id='undo-1',
                     target={'round': 'R', 'station': '乙', 'id': 'E'})
        self.rejects('/wall/retract', 409, 'already_retracted', round='R', id='redundant',
                     target={'round': 'R', 'station': '甲', 'id': 'E'})
        self.assertEqual(self.receipt('甲', 'E'), received_first)
        self.assertEqual(self.receipt('乙', 'E'), received_second)
        self.assertEqual([self.retrieve(sample)['cells'][0] for sample in (retained_c, retained_blue, retained_a)],
                         [cell(LEFT, 'RED', stroke('甲', 'C')), cell(LEFT, 'BLUE', base(LEFT)),
                          cell(LEFT, 'RED', stroke('甲', 'A'))])

    def test_v9_region_contains_empty_cell(self):
        self.take('甲', self.open_wall())
        erased = self.upload(self.edit('甲', 'E', [EDGE, LEFT])['payload'])
        self.assertEqual(erased['targets'], {EDGE: None, LEFT: base(LEFT)})
        self.assertEqual(self.current()['cells'], [cell(LEFT, None, None), cell(RIGHT, 'BLUE', base(RIGHT)),
                                                   cell(EDGE, None, None)])
        empty = self.upload(self.edit('甲', 'empty', [EDGE])['payload'])
        self.assertEqual(empty['targets'], {EDGE: None})
        self.assertEqual(self.current()['cells'][2], cell(EDGE, None, None))
