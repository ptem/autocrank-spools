#!/usr/bin/env python3
"""Minimal stdlib-only PostgreSQL v3 wire-protocol client with SSL + SCRAM-SHA-256.

Intended strictly for polite, single-connection read-only exports from LMFDB's public
read-only mirror (devmirror.lmfdb.xyz:5432, dbname=lmfdb, user=lmfdb, password=lmfdb)
documented at https://www.lmfdb.org/api/options and Postgres_FAQ.md.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import socket
import ssl
import struct
from typing import Any


def _hi(password: bytes, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password, salt, iterations)


def _hmac_sha256(key: bytes, msg: bytes) -> bytes:
    return hmac.new(key, msg, hashlib.sha256).digest()


def _xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


class PgClient:
    def __init__(
        self,
        host: str = "devmirror.lmfdb.xyz",
        port: int = 5432,
        user: str = "lmfdb",
        password: str = "lmfdb",
        dbname: str = "lmfdb",
        timeout: float = 60.0,
        use_ssl: bool = True,
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.dbname = dbname
        self.timeout = timeout
        self.use_ssl = use_ssl
        self.sock: socket.socket | ssl.SSLSocket | None = None
        self._buf = bytearray()

    def __enter__(self) -> PgClient:
        self.connect()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self.sock is not None:
            try:
                self._send_msg(b"X", b"")
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def _recv_exact(self, n: int) -> bytes:
        assert self.sock is not None
        while len(self._buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self._buf)))
            if not chunk:
                raise ConnectionError("Unexpected EOF from PostgreSQL server")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _recv_msg(self) -> tuple[bytes, bytes]:
        hdr = self._recv_exact(5)
        mtype = hdr[:1]
        mlen = struct.unpack("!I", hdr[1:5])[0]
        body = self._recv_exact(mlen - 4)
        return mtype, body

    def _send_msg(self, mtype: bytes, body: bytes) -> None:
        assert self.sock is not None
        self.sock.sendall(mtype + struct.pack("!I", 4 + len(body)) + body)

    def connect(self) -> None:
        raw = socket.create_connection((self.host, self.port), timeout=self.timeout)
        raw.settimeout(self.timeout)
        if self.use_ssl:
            raw.sendall(struct.pack("!II", 8, 80877103))
            resp = raw.recv(1)
            if resp == b"S":
                ctx = ssl.create_default_context()
                # devmirror uses a self-signed or campus cert in some deployments
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                raw = ctx.wrap_socket(raw, server_hostname=self.host)
        self.sock = raw

        params = (
            f"user\x00{self.user}\x00database\x00{self.dbname}\x00"
            f"client_encoding\x00UTF8\x00"
            f"application_name\x00autocrank-lmfdb-spool\x00\x00"
        ).encode("utf-8")
        self.sock.sendall(struct.pack("!II", 8 + len(params), 196608) + params)

        self._handle_auth()
        # Drain until ReadyForQuery ('Z')
        while True:
            mtype, body = self._recv_msg()
            if mtype == b"Z":
                break
            if mtype == b"E":
                raise RuntimeError(f"PostgreSQL startup error: {self._parse_error(body)}")

        # Keep queries polite and bounded; ensure read-only session.
        self.query("SET statement_timeout = '45s'")
        self.query("SET default_transaction_read_only = on")

    def _handle_auth(self) -> None:
        while True:
            mtype, body = self._recv_msg()
            if mtype == b"E":
                raise RuntimeError(f"PostgreSQL auth error: {self._parse_error(body)}")
            if mtype != b"R":
                raise RuntimeError(f"Unexpected message during auth: {mtype!r}")
            code = struct.unpack("!I", body[:4])[0]
            if code == 0:
                return
            if code == 3:
                self._send_msg(b"p", self.password.encode("utf-8") + b"\x00")
            elif code == 5:
                salt = body[4:8]
                inner = hashlib.md5((self.password + self.user).encode("utf-8")).hexdigest()
                outer = hashlib.md5(inner.encode("ascii") + salt).hexdigest()
                self._send_msg(b"p", b"md5" + outer.encode("ascii") + b"\x00")
            elif code == 10:
                # AuthenticationSASL: pick SCRAM-SHA-256
                mechs = [m.decode("ascii") for m in body[4:].split(b"\x00") if m]
                if "SCRAM-SHA-256" not in mechs:
                    raise RuntimeError(f"Unsupported SASL mechanisms: {mechs}")
                self._scram_sha256()
            else:
                raise RuntimeError(f"Unsupported PostgreSQL auth code: {code}")

    def _scram_sha256(self) -> None:
        client_nonce = base64.b64encode(os.urandom(18)).decode("ascii")
        client_first_bare = f"n=,r={client_nonce}"
        client_first = f"n,,{client_first_bare}".encode("utf-8")
        mech = b"SCRAM-SHA-256\x00"
        self._send_msg(b"p", mech + struct.pack("!I", len(client_first)) + client_first)

        mtype, body = self._recv_msg()
        if mtype == b"E":
            raise RuntimeError(f"SCRAM error: {self._parse_error(body)}")
        code = struct.unpack("!I", body[:4])[0]
        if code != 11:
            raise RuntimeError(f"Expected SASLContinue (11), got {code}")
        server_first = body[4:].decode("utf-8")
        parts = dict(item.split("=", 1) for item in server_first.split(","))
        nonce = parts["r"]
        if not nonce.startswith(client_nonce):
            raise RuntimeError("Server nonce mismatch")
        salt = base64.b64decode(parts["s"])
        iterations = int(parts["i"])

        salted_pw = _hi(self.password.encode("utf-8"), salt, iterations)
        client_key = _hmac_sha256(salted_pw, b"Client Key")
        stored_key = hashlib.sha256(client_key).digest()
        server_key = _hmac_sha256(salted_pw, b"Server Key")

        client_final_wo_proof = f"c=biws,r={nonce}"
        auth_msg = f"{client_first_bare},{server_first},{client_final_wo_proof}".encode("utf-8")
        client_sig = _hmac_sha256(stored_key, auth_msg)
        proof = base64.b64encode(_xor(client_key, client_sig)).decode("ascii")
        client_final = f"{client_final_wo_proof},p={proof}".encode("utf-8")
        self._send_msg(b"p", client_final)

        mtype, body = self._recv_msg()
        if mtype == b"E":
            raise RuntimeError(f"SCRAM final error: {self._parse_error(body)}")
        code = struct.unpack("!I", body[:4])[0]
        if code != 12:
            raise RuntimeError(f"Expected SASLFinal (12), got {code}")
        server_final = dict(item.split("=", 1) for item in body[4:].decode("utf-8").split(","))
        expected_sig = base64.b64encode(_hmac_sha256(server_key, auth_msg)).decode("ascii")
        if server_final.get("v") != expected_sig:
            raise RuntimeError("SCRAM server signature verification failed")

    @staticmethod
    def _parse_error(body: bytes) -> str:
        fields = {}
        for chunk in body.split(b"\x00"):
            if chunk:
                fields[chr(chunk[0])] = chunk[1:].decode("utf-8", errors="replace")
        return f"{fields.get('S', '')} {fields.get('C', '')}: {fields.get('M', '')}"

    def query(self, sql: str) -> tuple[list[str], list[list[str | None]]]:
        """Run a simple query and return (column_names, raw_text_rows)."""
        self._send_msg(b"Q", sql.encode("utf-8") + b"\x00")
        cols: list[str] = []
        rows: list[list[str | None]] = []
        err: str | None = None
        while True:
            mtype, body = self._recv_msg()
            if mtype == b"T":
                ncols = struct.unpack("!H", body[:2])[0]
                pos = 2
                cols = []
                for _ in range(ncols):
                    end = body.index(b"\x00", pos)
                    cols.append(body[pos:end].decode("utf-8"))
                    pos = end + 1 + 18  # skip table_oid, col_num, type_oid, type_size, type_mod, fmt
            elif mtype == b"D":
                ncols = struct.unpack("!H", body[:2])[0]
                pos = 2
                row: list[str | None] = []
                for _ in range(ncols):
                    flen = struct.unpack("!i", body[pos : pos + 4])[0]
                    pos += 4
                    if flen == -1:
                        row.append(None)
                    else:
                        row.append(body[pos : pos + flen].decode("utf-8", errors="replace"))
                        pos += flen
                rows.append(row)
            elif mtype == b"E":
                err = self._parse_error(body)
            elif mtype == b"Z":
                break
            # ignore C (CommandComplete), I (EmptyQuery), N (Notice), S (ParameterStatus)
        if err is not None:
            raise RuntimeError(f"SQL error: {err}\nQuery: {sql[:200]}")
        return cols, rows

    def query_json_rows(self, sql: str) -> list[dict[str, Any]]:
        """Wrap SELECT query in row_to_json so Postgres handles arrays, timestamps, jsonb, numeric cleanly."""
        wrapped = f"SELECT row_to_json(_t)::text FROM ({sql.rstrip().rstrip(';')}) _t"
        _, rows = self.query(wrapped)
        return [json.loads(r[0]) for r in rows if r[0] is not None]
