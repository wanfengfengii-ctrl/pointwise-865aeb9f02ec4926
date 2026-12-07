import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from urllib.parse import parse_qs, urlsplit

from composition.erasures import install_erase_store
from composition.layers import install_layer_store
from composition.retract import install_retraction_store, retract_erasure
from composition.revisions import get_current_wall, install_revision_store
from composition.trims import install_policy_store, install_trim_store
from exhibit.retrieve import retrieve_exhibit
from exhibit.seal import install_seal_store, seal_exhibit
from exhibit.snapshot import install_snapshot_store
from intake.identity import checked_id, read_key, require_fields
from intake.pending import install_pending_store
from intake.receipts import install_receipt_store, lookup_receipt
from intake.submit import submit_upload
from intake.transaction import BusinessError, open_database, read_transaction, write_transaction
from station.checkout import checkout
from station.erase import erase
from station.journal import get_checkout, get_upload_payload, install_station_store
from station.paint import paint
from station.trim import trim as trim_edit
from station.view import render_station_view
from wall.layout import install_layout_store
from wall.releases import install_release_store
from wall.rounds import install_round_store, open_round


def initialize_database(path):
    installers = (install_round_store, install_layout_store, install_release_store,
                  install_layer_store, install_erase_store, install_revision_store,
                  install_station_store, install_pending_store, install_receipt_store,
                  install_retraction_store, install_snapshot_store, install_seal_store,
                  install_policy_store, install_trim_store)
    with closing(open_database(path)) as db, write_transaction(db):
        for install in installers:
            install(db)


def _dispatch_write(db, path, data):
    if path == '/round/open':
        require_fields(data, 'round', 'cells', 'base')
        return open_round(db, data['round'], data['cells'], data['base'])
    if path == '/station/checkout':
        require_fields(data, 'round', 'station', 'revision')
        return checkout(db, data['round'], data['station'], data['revision'])
    if path == '/station/edit':
        fields = ('round', 'station', 'id', 'cells', 'kind')
        kind = data.get('kind')
        if kind == 'paint':
            require_fields(data, *fields, 'color')
            return paint(db, data['round'], data['station'], data['id'], data['cells'], data['color'])
        if kind == 'erase':
            require_fields(data, *fields)
            return erase(db, data['round'], data['station'], data['id'], data['cells'])
        if kind == 'trim':
            require_fields(data, *fields, 'target')
            target = data['target']
            if not isinstance(target, str):
                raise BusinessError('invalid_target')
            return trim_edit(db, data['round'], data['station'], data['id'], target, data['cells'])
        raise BusinessError('invalid_kind')
    if path == '/sync/upload':
        require_fields(data, 'round', 'payload')
        return submit_upload(db, data['round'], data['payload'])
    if path == '/wall/retract':
        require_fields(data, 'round', 'id', 'target')
        target = read_key(require_fields(data['target'], 'round', 'station', 'id'))
        return retract_erasure(db, data['round'], data['id'], target)
    if path == '/exhibit/seal':
        require_fields(data, 'round', 'id', 'revision')
        return seal_exhibit(db, data['round'], data['id'], data['revision'])
    raise BusinessError('route_not_found', 404)


def _dispatch_read(db, path, data):
    if path == '/station/view':
        require_fields(data, 'round', 'station')
        work = get_checkout(db, checked_id(data['round']), checked_id(data['station']))
        return render_station_view(db, work).as_dict()
    if path == '/station/upload':
        key = read_key(require_fields(data, 'round', 'station', 'id'))
        payload = get_upload_payload(db, *key.sql_values())
        return {'payload': payload}
    if path == '/sync/receipt':
        return lookup_receipt(db, read_key(require_fields(data, 'round', 'station', 'id')))
    if path == '/wall/current':
        require_fields(data, 'round')
        return get_current_wall(db, checked_id(data['round']))
    if path == '/exhibit/retrieve':
        require_fields(data, 'sample')
        return retrieve_exhibit(db, data['sample'])
    raise BusinessError('route_not_found', 404)


def dispatch_request(db, method, path, data):
    if not isinstance(data, dict):
        raise BusinessError('invalid_fields')
    if method == 'GET':
        with read_transaction(db):
            result = _dispatch_read(db, path, data)
    elif method == 'POST':
        result = _dispatch_write(db, path, data)
    else:
        raise BusinessError('method_not_allowed', 405)
    return (202 if result.get('status') == 'pending' else 200), result


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BusinessError('duplicate_json_key')
        result[key] = value
    return result


class WallRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._serve_json('GET')

    def do_POST(self):
        self._serve_json('POST')

    def _read_data(self, method, query):
        if method == 'GET':
            try:
                pairs = parse_qs(query, keep_blank_values=True, strict_parsing=True, errors='strict')
            except ValueError as exc:
                raise BusinessError('invalid_query') from exc
            if any(len(values) != 1 for values in pairs.values()):
                raise BusinessError('invalid_query')
            return {key: values[0] for key, values in pairs.items()}
        if query:
            raise BusinessError('invalid_query')
        if self.headers.get_content_type() != 'application/json':
            raise BusinessError('json_required', 415)
        raw_length = self.headers.get('Content-Length', '')
        if not raw_length.isascii() or not raw_length.isdecimal() or len(raw_length) > 16:
            raise BusinessError('content_length_required', 411)
        length = int(raw_length)
        if length > 1_048_576:
            raise BusinessError('body_too_large', 413)
        try:
            raw = self.rfile.read(length).decode('utf-8')
            return json.loads(raw, object_pairs_hook=_unique_object)
        except (UnicodeError, ValueError, RecursionError) as exc:
            raise BusinessError('invalid_json') from exc

    def _serve_json(self, method):
        try:
            try:
                url = urlsplit(self.path)
            except ValueError as exc:
                raise BusinessError('invalid_path') from exc
            data = self._read_data(method, url.query)
            with closing(open_database(self.server.database_path)) as db:
                status, document = dispatch_request(db, method, url.path, data)
        except BusinessError as exc:
            status, document = exc.status, {'error': exc.code}
        body = json.dumps(document, ensure_ascii=False).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True


def create_server(path, port, handler=WallRequestHandler):
    initialize_database(path)
    server = HTTPServer(('127.0.0.1', port), handler)
    server.database_path = path
    return server


def main():
    parser = argparse.ArgumentParser(description='栖桥社区艺术馆共绘墙服务')
    parser.add_argument('--db', default='mural.sqlite3')
    parser.add_argument('--port', default=8000, type=int)
    args = parser.parse_args()
    with create_server(args.db, args.port) as server:
        print(f'Listening on 127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
