from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.parse import urlencode

from intake.http_api import WallRequestHandler, create_server

LEFT, RIGHT, EDGE = '左窗', '右窗', '边角'


def base(cell, round_id='R'):
    return {'kind': 'base', 'round': round_id, 'cell': cell}


def stroke(station, op_id, round_id='R'):
    return {'kind': 'station', 'round': round_id, 'station': station, 'id': op_id}


def formal(sequence, round_id='R'):
    return {'scope': 'formal', 'round': round_id, 'seq': sequence}


def cell(name, color, origin):
    return {'cell': name, 'color': color, 'origin': origin}


class QuietHandler(WallRequestHandler):
    def log_message(self, format, *args):
        pass


class WallCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / 'wall.sqlite3'
        self.server = None
        self.addCleanup(self.stop_server)
        self.start_server()

    def start_server(self):
        self.server = create_server(self.db_path, 0, QuietHandler)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        self.thread.start()

    def stop_server(self):
        if self.server is not None:
            self.server.shutdown()
            self.thread.join()
            self.server.server_close()
            self.server = None

    def reopen(self):
        self.stop_server()
        self.start_server()

    def request(self, method, path, *, data=None, query=None, status=200, discard=False):
        if query is not None:
            path += '?' + urlencode(query)
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            if data is None:
                connection.request(method, path)
            else:
                body = json.dumps(data, ensure_ascii=False).encode('utf-8')
                connection.request(method, path, body=body, headers={'Content-Type': 'application/json'})
            if discard:
                return None
            with connection.getresponse() as response:
                actual = json.loads(response.read())
                self.assertEqual(response.status, status, (method, path, actual))
                return actual
        finally:
            connection.close()

    def post(self, path, **data):
        return self.request('POST', path, data=data)

    def get(self, path, *, status=200, **query):
        return self.request('GET', path, query=query, status=status)

    def rejects(self, path, status, error, **data):
        self.assertEqual(self.request('POST', path, data=data, status=status), {'error': error})

    def sample(self):
        path = Path(__file__).resolve().parents[1] / 'samples' / 'open-round.json'
        return json.loads(path.read_text(encoding='utf-8'))

    def open_wall(self):
        return self.post('/round/open', **self.sample())['revision']

    def take(self, station, revision, round_id='R'):
        return self.post('/station/checkout', round=round_id, station=station, revision=revision)

    def edit(self, station, op_id, cells, color=None, round_id='R'):
        fields = {'round': round_id, 'station': station, 'id': op_id, 'cells': cells}
        if color is None:
            return self.post('/station/edit', kind='erase', **fields)
        return self.post('/station/edit', kind='paint', color=color, **fields)

    def upload(self, payload, *, status=200, discard=False):
        return self.request('POST', '/sync/upload', data={'round': payload['round'], 'payload': payload},
                            status=status, discard=discard)

    def receipt(self, station, op_id, *, status=200):
        return self.get('/sync/receipt', status=status, round='R', station=station, id=op_id)

    def current(self):
        return self.get('/wall/current', round='R')

    def local(self, station):
        return self.get('/station/view', round='R', station=station)

    def retract(self, op_id, station, eraser):
        return self.post('/wall/retract', round='R', id=op_id,
                         target={'round': 'R', 'station': station, 'id': eraser})

    def seal(self, op_id, revision):
        return self.post('/exhibit/seal', round='R', id=op_id, revision=revision)

    def retrieve(self, sample):
        return self.get('/exhibit/retrieve', sample=sample)
