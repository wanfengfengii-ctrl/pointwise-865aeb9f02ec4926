from dataclasses import dataclass
import json

from composition.layers import PaintOrigin
from intake.transaction import BusinessError


def canonical_json(document):
    return json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def require_fields(document, *fields):
    if not isinstance(document, dict) or set(document) != set(fields):
        raise BusinessError('invalid_fields')
    return document


def checked_id(value):
    if not isinstance(value, str) or not value or value != value.strip():
        raise BusinessError('invalid_identifier')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise BusinessError('invalid_identifier') from exc
    return value


@dataclass(frozen=True)
class UploadKey:
    round_id: str
    station: str
    op_id: str

    def sql_values(self):
        return self.round_id, self.station, self.op_id

    def as_dict(self):
        return {'round': self.round_id, 'station': self.station, 'id': self.op_id}


def read_key(data):
    return UploadKey(checked_id(data['round']), checked_id(data['station']), checked_id(data['id']))


@dataclass(frozen=True)
class UploadEnvelope:
    key: UploadKey
    kind: str
    cells: tuple[str, ...]
    color: str | None
    targets: dict[str, PaintOrigin | None]

    def as_dict(self):
        doc = {**self.key.as_dict(), 'kind': self.kind, 'cells': list(self.cells)}
        if self.kind == 'paint':
            doc['color'] = self.color
        else:
            doc['targets'] = targets_document(self.targets)
        return doc


def targets_document(targets):
    return {cell: None if origin is None else origin.as_dict() for cell, origin in targets.items()}


def _read_origin(value):
    if value is None:
        return None
    origin = PaintOrigin.from_dict(value)
    checked_id(origin.round_id)
    checked_id(origin.name)
    if origin.kind == 'station':
        checked_id(origin.station)
    return origin


def parse_upload(data):
    base_fields = ('round', 'station', 'id', 'kind', 'cells')
    kind = data.get('kind') if isinstance(data, dict) else None
    if kind == 'paint':
        require_fields(data, *base_fields, 'color')
    elif kind == 'erase':
        require_fields(data, *base_fields, 'targets')
    else:
        raise BusinessError('invalid_kind')
    key = read_key(data)
    if not isinstance(data['cells'], list) or not data['cells']:
        raise BusinessError('invalid_region')
    cells = tuple(checked_id(cell) for cell in data['cells'])
    if kind == 'paint':
        if not isinstance(data['color'], str):
            raise BusinessError('invalid_color')
        return UploadEnvelope(key, kind, cells, data['color'], {})
    require_fields(data['targets'], *cells)
    targets = {cell: _read_origin(data['targets'][cell]) for cell in cells}
    return UploadEnvelope(key, kind, cells, None, targets)


def upload_fingerprint(upload):
    return canonical_json(upload.as_dict())
