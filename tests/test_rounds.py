from tests.support import EDGE, LEFT, RIGHT, WallCase, base, cell, formal, stroke


class RoundTests(WallCase):
    def test_v1_repeat_open_and_two_checkouts(self):
        initial = self.open_wall()
        self.assertEqual(initial, formal(0))
        self.assertEqual(self.open_wall(), initial)
        expected = [cell(LEFT, 'BLUE', base(LEFT)), cell(RIGHT, 'BLUE', base(RIGHT)),
                    cell(EDGE, None, None)]
        for station in ('甲', '乙'):
            checkout = self.take(station, initial)
            self.assertEqual(checkout['source_revision'], initial)
            self.assertEqual(checkout['cells'], expected)
        erased = self.edit('甲', 'base-erase', [LEFT])
        self.assertEqual(erased['frame']['cells'][0], cell(LEFT, None, None))
        self.assertEqual(self.current()['cells'], expected)

    def test_v1_reopen_keeps_initial(self):
        initial = self.open_wall()
        self.take('甲', initial)
        accepted = self.upload(self.edit('甲', 'A', [LEFT], 'RED')['payload'])
        self.reopen()
        self.assertEqual(self.open_wall(), initial)
        omitted_empty = self.sample()
        del omitted_empty['base'][EDGE]
        self.assertEqual(self.post('/round/open', **omitted_empty), {'revision': initial})
        self.assertEqual(self.current()['revision'], accepted['revision'])
        self.assertEqual(self.current()['cells'][0], cell(LEFT, 'RED', stroke('甲', 'A')))
        self.assertEqual(self.take('乙', initial)['cells'][0], cell(LEFT, 'BLUE', base(LEFT)))
        altered = self.sample()
        altered['cells'] = [RIGHT, LEFT, EDGE]
        self.rejects('/round/open', 409, 'parameter_conflict', **altered)
        self.assertEqual(self.current()['revision'], accepted['revision'])

    def test_v2_wrong_round_keeps_working_copy(self):
        self.take('甲', self.open_wall())
        edited = self.edit('甲', 'local', [LEFT], 'GREEN')
        other = self.post('/round/open', round='S', cells=['后墙'], base={'后墙': 'RED'})['revision']
        self.rejects('/station/checkout', 400, 'wrong_round', round='R', station='甲', revision=other)
        self.rejects('/station/checkout', 404, 'revision_not_found', round='R', station='甲',
                     revision=formal(99))
        self.assertEqual(self.local('甲'), edited['frame'])
        self.assertEqual(self.get('/station/upload', round='R', station='甲', id='local')['payload'],
                         edited['payload'])

    def test_invalid_initialization_creates_no_round(self):
        self.rejects('/round/open', 400, 'invalid_base', round='R', cells=[LEFT], base={EDGE: 'BLUE'})
        self.assertEqual(self.get('/wall/current', round='R', status=404), {'error': 'round_not_found'})
        self.assertEqual(self.open_wall(), formal(0))
