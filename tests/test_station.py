from tests.support import LEFT, RIGHT, WallCase, cell, stroke


class StationTests(WallCase):
    def test_v4_invalid_edit_leaves_view_and_uploads_unchanged(self):
        before = self.take('甲', self.open_wall())
        self.rejects('/station/edit', 400, 'invalid_region', round='R', station='甲', id='bad',
                     kind='erase', cells=['未登记'])
        self.rejects('/station/edit', 400, 'invalid_color', round='R', station='甲', id='bad',
                     kind='paint', cells=[LEFT], color='PINK')
        self.assertEqual(self.local('甲'), before)
        self.assertEqual(self.get('/station/upload', status=404, round='R', station='甲', id='bad'),
                         {'error': 'edit_not_found'})

    def test_v4_atomic_region_does_not_consume_sequence(self):
        before = self.take('甲', self.open_wall())
        self.rejects('/station/edit', 400, 'invalid_region', round='R', station='甲', id='multi',
                     kind='paint', cells=[LEFT, '未登记'], color='RED')
        self.assertEqual(self.local('甲'), before)
        self.assertEqual(self.get('/station/upload', status=404, round='R', station='甲', id='multi'),
                         {'error': 'edit_not_found'})
        valid = self.edit('甲', 'multi', [LEFT, RIGHT], 'RED')
        self.assertEqual(valid['sequence'], 1)
        self.assertEqual(valid['frame']['cells'][:2],
                         [cell(name, 'RED', stroke('甲', 'multi')) for name in (LEFT, RIGHT)])
        self.assertEqual(self.current()['revision'], before['source_revision'])

    def test_original_edit_survives_new_checkout(self):
        initial = self.open_wall()
        self.take('甲', initial)
        old_edit = self.edit('甲', 'old', [LEFT], 'RED')
        self.take('乙', initial)
        latest = self.upload(self.edit('乙', 'formal', [RIGHT], 'GREEN')['payload'])['revision']
        new_copy = self.take('甲', latest)
        self.assertEqual(self.local('甲'), new_copy)
        self.assertEqual(self.get('/station/upload', round='R', station='甲', id='old')['payload'],
                         old_edit['payload'])
        self.assertEqual(self.edit('甲', 'old', [LEFT], 'RED'), old_edit)
        self.assertEqual(self.local('甲'), new_copy)
        self.assertEqual(self.edit('甲', 'new', [LEFT], 'GREEN')['sequence'], 2)
