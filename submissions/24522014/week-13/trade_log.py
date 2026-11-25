"""append-only 거래 기록 (JSONL). 줄마다 앞줄의 SHA-256을 담는다.

앞줄 해시는 강의에 없고 우리가 더한 것이다. 중간을 고치거나 빼면 드러나지만, 파일
전체를 처음부터 다시 쓰거나 끝의 줄을 통째로 빼는 것은 이것만으로 알 수 없다.

한 줄: {"seq","prev","type","contract_id","data"} 를 contract.canonical로 쓴 것.
prev는 앞줄의 바이트(줄바꿈 제외)의 SHA-256이고 첫 줄은 0 64개다.
"""
import hashlib
import json
import os

import contract

KEYS = {"seq", "prev", "type", "contract_id", "data"}
TYPES = ("evidence", "negotiation", "contract", "event", "routing", "ledger")
FIRST_PREV = "0" * 64


class LogError(Exception):
    """기록을 거부한 이유를 문장으로 담는다."""


def _line_hash(line):
    return hashlib.sha256(line).hexdigest()


def parse(raw):
    """바이트 전체를 확인하고 (레코드 목록, 마지막 줄의 해시)를 돌려준다."""
    records, prev = [], FIRST_PREV
    if not raw:
        return records, prev
    lines = raw.split(b"\n")
    if lines.pop() != b"":
        raise LogError(f"log line {len(lines) + 1}: incomplete last line")
    for number, line in enumerate(lines, 1):
        where = f"log line {number}"
        try:
            record = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            raise LogError(f"{where}: not valid JSON") from None
        try:
            contract._keys(record, KEYS, where)
            contract._text(record["contract_id"], f"{where}: contract_id")
        except contract.ContractError as error:
            raise LogError(str(error)) from None
        if type(record["seq"]) is not int or record["seq"] != number:
            raise LogError(f"{where}: seq is not {number}")
        if record["prev"] != prev:
            raise LogError(f"{where}: prev is not the hash of the line before")
        if type(record["type"]) is not str or record["type"] not in TYPES:
            raise LogError(f"{where}: unknown type")
        if type(record["data"]) is not dict:
            raise LogError(f"{where}: data is not an object")
        try:
            same = contract.canonical(record) == line
        except (ValueError, RecursionError):
            same = False
        if not same:  # 중복 키, 공백, CR, NaN 표기 차이 등
            raise LogError(f"{where}: not in canonical form")
        records.append(record)
        prev = _line_hash(line)
    return records, prev


def load(path):
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except FileNotFoundError:
        raw = b""
    return parse(raw)[0]


class TradeLog:
    """with TradeLog(path) as log: 안에서만 덧붙인다.

    동시에 둘이 쓰지 못하게 <기록>.lock 파일을 새로 만들 수 있을 때만 연다.
    프로세스가 잠근 채 죽으면 .lock 파일이 남고 다음 실행은 거부된다. 자동으로
    지우지 않는다: 그 안의 pid가 정말 끝났는지 사람이 확인하고 .lock만 지운다.
    """

    def __init__(self, path):
        self.path = os.fspath(path)
        self.lock_path = self.path + ".lock"
        self._open = False

    def __enter__(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        try:
            handle = os.open(self.lock_path,
                             os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise LogError(f"log is locked: {self.lock_path} exists. Another "
                           "run is writing, or a run died; check the pid "
                           "inside before removing it") from None
        try:
            os.write(handle, str(os.getpid()).encode("ascii"))
        finally:
            os.close(handle)
        try:
            raw = b""
            if os.path.exists(self.path):
                with open(self.path, "rb") as source:
                    raw = source.read()
            self.records, self._prev = parse(raw)
            self._size = len(raw)
        except BaseException:
            os.remove(self.lock_path)
            raise
        self._open = True
        return self

    def __exit__(self, *_):
        self._open = False
        os.remove(self.lock_path)

    def append(self, kind, contract_id, data):
        if not self._open:
            raise LogError("log is not open")
        record = {"seq": len(self.records) + 1, "prev": self._prev,
                  "type": kind, "contract_id": contract_id, "data": data}
        try:
            line = contract.canonical(record)
        except (ValueError, TypeError, RecursionError):
            raise LogError("log: the record cannot be written as JSON") \
                from None
        # 쓰기 전에 읽을 때와 같은 검사를 한다
        parsed, prev = self._parse_one(line)
        with open(self.path, "ab") as handle:
            if handle.tell() != self._size:
                raise LogError("log: the file changed while it was open")
            handle.write(line + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.records.append(parsed)
        self._prev = prev
        self._size += len(line) + 1
        return parsed

    def _parse_one(self, line):
        record = json.loads(line.decode("utf-8"))
        if type(record["type"]) is not str or record["type"] not in TYPES:
            raise LogError("log: unknown type")
        if type(record["data"]) is not dict:
            raise LogError("log: data is not an object")
        try:
            contract._text(record["contract_id"], "log: contract_id")
        except contract.ContractError as error:
            raise LogError(str(error)) from None
        if contract.canonical(record) != line:
            raise LogError("log: the record does not survive JSON")
        return record, _line_hash(line)
