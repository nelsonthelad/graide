"""Resumable acquisition of verified PSA scan pairs for the v1 dataset."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from collections import Counter, defaultdict, deque
from contextlib import closing
from datetime import UTC, datetime, timedelta
from math import isfinite
from pathlib import Path
from urllib.parse import urlsplit

from ..config import DATA_DIR, grade_to_class, load_env_file, use_system_certificates
from .psa_support import (
    MAX_BODY_BYTES,
    NON_ENGLISH,
    PSA_CALL_LIMIT,
    CollectionError,
    PsaClient,
    QuotaReached,
    ScanUnavailable,
    atomic_write,
    collection_lock,
    is_https,
    normalized,
    psa_reports_missing,
    scan_extension,
    scan_urls,
)
from .validate import (
    IDENTITY_FIELDS,
    SCHEMA_VERSION,
    validate_dataset,
    validate_printed_identity,
)

PILOT_DIR = Path("raw/psa_scans/pilot")
MANIFEST = Path("manifests/psa_pilot.v1.jsonl")
DEFAULT_CANDIDATES = DATA_DIR / "manifests/psa_cert_list.csv"
IDENTITY_COLUMNS = ("printed_identity_id", *IDENTITY_FIELDS, "artwork_group_id")
LOCAL_COLUMNS = (
    "grade",
    "source_url",
    "retrieved_at",
    "front_path",
    "back_path",
    *IDENTITY_COLUMNS,
)
SIDES = ("front", "back")
PSA_GRADE = re.compile(r"(?:[A-Z][A-Z -]* )?(10|[1-9](?:\.5)?)")


class Rejected(ValueError):
    """A certificate needs review before it can enter the manifest."""


def _read_csv(path, required=(), optional=()):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            raise CollectionError(f"{path}: duplicate CSV columns")
        missing = {"cert_number", *required} - set(headers)
        if missing:
            raise CollectionError(
                f"{path}: missing CSV columns {', '.join(sorted(missing))}"
            )
        rows = {}
        conflicts = set()
        for row in reader:
            if None in row:
                raise CollectionError(f"{path}:{reader.line_num}: too many CSV values")
            cert = (row["cert_number"] or "").strip()
            if not re.fullmatch(r"[0-9]+", cert):
                raise CollectionError(
                    f"{path}:{reader.line_num}: cert_number must contain only digits"
                )
            values = {
                key: (row.get(key) or "").strip() for key in (*required, *optional)
            }
            if rows.setdefault(cert, values) != values:
                conflicts.add(cert)
    return rows, conflicts


def _grade(value):
    try:
        grade = float(value)
    except (ValueError, TypeError):
        raise Rejected("invalid PSA grade") from None
    if not (1 <= grade <= 10 and grade * 2 % 1 == 0):
        raise Rejected("invalid PSA grade")
    return grade


def _ordered_certificates(rows):
    groups = defaultdict(deque)
    for cert, row in rows.items():
        try:
            key = _grade(row["grade"]) if row.get("grade") else 0
        except Rejected:
            key = 0  # Invalid hints are diagnosed per certificate.
        groups[key].append(cert)
    while groups:
        for key in sorted(groups):
            yield groups[key].popleft()
            if not groups[key]:
                del groups[key]


def _public_url(url):
    if not is_https(url):
        raise Rejected("missing or invalid HTTPS provenance URL")
    return urlsplit(url)._replace(query="", fragment="").geturl()


def _psa_metadata(payload, cert):
    if psa_reports_missing(payload):
        raise Rejected("PSA certificate not found")
    if not isinstance(payload, dict) or "PSACert" not in payload:
        raise CollectionError("PSA returned an unexpected certificate response.")
    card = payload["PSACert"]
    if card is None:
        raise Rejected("PSA certificate not found")
    if not isinstance(card, dict):
        raise CollectionError("PSA returned an unexpected certificate response.")
    if str(card.get("CertNumber", "")).strip() != cert:
        raise Rejected("certificate number conflicts with PSA metadata")
    brand = normalized(card.get("Brand"))
    if normalized(card.get("Category")) != "TCG CARDS" or not re.search(
        r"\bPOKEMON\b", brand
    ):
        raise Rejected("PSA metadata does not identify a Pokémon TCG card")
    if normalized(card.get("ItemStatus")) in {"INACTIVE", "DEACTIVATED", "REVOKED"}:
        raise Rejected("PSA certificate is inactive")
    language = normalized(card.get("Language"))
    variety = normalized(card.get("Variety"))
    if (language and language not in {"EN", "ENG", "ENGLISH"}) or NON_ENGLISH.search(
        f"{brand} {variety}"
    ):
        raise Rejected("non-English card")
    value = (
        card.get("CardGrade")
        if card.get("IsDualCert")
        else card.get("GradeDescription")
    )
    match = PSA_GRADE.fullmatch(normalized(value))
    if not match:
        raise Rejected("invalid or qualified PSA grade")
    return {
        "grade": _grade(match[1]),
        "psa_brand": brand,
        "psa_card_number": str(card.get("CardNumber") or "").strip(),
        "psa_subject": str(card.get("Subject") or ""),
        "psa_variety": variety,
        "psa_spec_id": str(card.get("SpecID") or ""),
    }


def _number_parts(value):
    return tuple(
        (part.lstrip("0") or "0") if part.isdigit() else part
        for part in normalized(value).split("/")
    )


def _compare_number(expected, actual):
    if expected and actual:
        expected_parts, actual_parts = _number_parts(expected), _number_parts(actual)
        common = min(len(expected_parts), len(actual_parts))
        if expected_parts[:common] != actual_parts[:common]:
            raise Rejected("card_number conflicts with PSA metadata")


def _compare_candidate(candidate, metadata):
    if candidate.get("grade") and _grade(candidate["grade"]) != metadata["grade"]:
        raise Rejected("grade conflicts with PSA metadata")
    expected_set = candidate.get("set_name")
    if expected_set and normalized(expected_set) != metadata["psa_brand"]:
        raise Rejected("set_name conflicts with PSA metadata")
    _compare_number(candidate.get("card_number"), metadata["psa_card_number"])


def _identity(entry):
    if not entry or any(not entry.get(field) for field in IDENTITY_COLUMNS):
        raise Rejected("printed identity needs review")
    if entry["language"] != "en":
        raise Rejected("non-English card")
    row = {"schema_version": SCHEMA_VERSION, "record_type": "printed_identity"}
    row.update({field: entry[field] for field in IDENTITY_COLUMNS})
    try:
        validate_printed_identity(row)
    except ValueError as exc:
        raise Rejected(f"invalid printed identity: {exc}") from None
    return row


def _timestamp(value):
    try:
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is not None:
            return timestamp.astimezone(UTC).isoformat()
    except (ValueError, OverflowError):
        pass
    raise Rejected("retrieved_at must be an ISO 8601 timestamp with a timezone")


def _local_scan(root, value):
    relative = Path(value)
    try:
        path = (root / relative).resolve()
    except (OSError, RuntimeError, ValueError):
        raise Rejected("invalid bundle image path") from None
    if (
        not value
        or relative.is_absolute()
        or not path.is_relative_to(root)
        or not path.is_file()
    ):
        raise Rejected("missing or invalid bundle image path")
    try:
        with path.open("rb") as stream:
            content = stream.read(MAX_BODY_BYTES + 1)
    except OSError:
        raise Rejected("unreadable bundle image") from None
    if len(content) > MAX_BODY_BYTES:
        raise Rejected("bundle image exceeds the download size limit")
    return content


def _debit(db, token, budget):
    token_id = hashlib.sha256(token.encode()).hexdigest()
    now = datetime.now(UTC)
    since = (now - timedelta(hours=24)).isoformat()
    with db:
        (count,) = db.execute(
            "SELECT count(*) FROM requests WHERE token_id = ? AND attempted_at >= ?",
            (token_id, since),
        ).fetchone()
        if count >= budget:
            raise QuotaReached(
                f"Reached the local {budget}-call budget over the past 24 hours."
            )
        db.execute("INSERT INTO requests VALUES (?, ?)", (token_id, now.isoformat()))


class Pilot:
    def __init__(self, db, args):
        self.db = db
        self.args = args
        self.root = args.data_dir.resolve()
        self.directory = self.root / PILOT_DIR
        self.client = None
        if (self.root / MANIFEST).exists() and not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'cards'"
        ).fetchone():
            raise CollectionError(
                "A pilot manifest already exists. Restore its checkpoint or use a different data directory."
            )
        db.executescript("""
            CREATE TABLE IF NOT EXISTS cards (cert TEXT PRIMARY KEY, state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS requests (token_id TEXT NOT NULL, attempted_at TEXT NOT NULL);
        """)
        self.cards = {
            cert: json.loads(state)
            for cert, state in db.execute("SELECT cert, state FROM cards")
        }
        self.scans_written = 0
        self.completed_this_run = 0

    def save(self, cert, card):
        self.cards[cert] = card
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO cards VALUES (?, ?)", (cert, json.dumps(card))
            )

    def live_client(self):
        if self.client is None:
            load_env_file()
            token = os.environ.get("PSA_API_TOKEN", "").strip()
            if not token:
                raise CollectionError(
                    "Set PSA_API_TOKEN in .env or use import with a verified local bundle."
                )
            use_system_certificates()
            budget = self.args.request_budget
            self.client = PsaClient(
                token,
                interval=self.args.interval,
                limit=budget,
                debit=lambda: _debit(self.db, token, budget),
            )
        return self.client

    def check_images(self):
        for cert, card in self.cards.items():
            invalid = []
            for side, scan in card["scans"].items():
                try:
                    with (self.root / scan["path"]).open("rb") as stream:
                        if (
                            hashlib.file_digest(stream, "sha256").hexdigest()
                            == scan["sha256"]
                        ):
                            continue
                except OSError:
                    pass
                invalid.append(side)
            if invalid:
                for side in invalid:
                    del card["scans"][side]
                if card["status"] == "complete":
                    card.update(
                        status="pending", reason="checkpointed scan missing or changed"
                    )
                self.save(cert, card)

    def check_identity(self, cert, identity):
        key = tuple(identity[field] for field in IDENTITY_FIELDS)
        for other_cert, card in self.cards.items():
            if other_cert == cert or card["status"] != "complete":
                continue
            other = card["identity"]
            same_id = other["printed_identity_id"] == identity["printed_identity_id"]
            same_tuple = tuple(other[field] for field in IDENTITY_FIELDS) == key
            if (same_id or same_tuple) and other != identity:
                raise Rejected(
                    "printed identity conflicts with a completed certificate"
                )

    def _save_scan(self, cert, card, side, content, url, timestamp):
        try:
            extension = scan_extension(content)
        except ScanUnavailable as exc:
            raise Rejected(f"{side}: {exc}") from None
        digest = hashlib.sha256(content).hexdigest()
        if any(
            scan["sha256"] == digest
            for name, scan in card["scans"].items()
            if name != side
        ):
            raise Rejected("front and back scans have identical bytes")
        relative = PILOT_DIR / cert / f"{side}{extension}"
        source = _public_url(url)
        atomic_write(self.root / relative, content)
        card["scans"][side] = {
            "path": relative.as_posix(),
            "sha256": digest,
            "source_url": source,
            "retrieved_at": timestamp,
        }
        self.save(cert, card)
        self.scans_written += 1

    def process(self, cert, row, entry, *, conflict=False, check_only=False):
        card = self.cards.get(cert, {"status": "pending", "scans": {}})
        was_complete = card["status"] == "complete"
        local = self.args.mode == "import"
        try:
            if conflict:
                raise Rejected("conflicting input rows for certificate")
            if local:
                grade = _grade(row["grade"])
                source = _public_url(row["source_url"])
                timestamp = _timestamp(row["retrieved_at"])
                if "metadata" in card and card["metadata"]["grade"] != grade:
                    raise Rejected("import grade conflicts with checkpointed metadata")
                metadata = card.get("metadata", {"grade": grade})
            else:
                source = f"https://www.psacard.com/cert/{cert}/psa"
                metadata = card.get("metadata")
                if metadata is None or "psa_brand" not in metadata:
                    payload = self.live_client().lookup("GetByCertNumber", cert)
                    metadata = _psa_metadata(payload, cert)
                    if card.get("metadata", metadata)["grade"] != metadata["grade"]:
                        raise Rejected("PSA grade conflicts with checkpointed metadata")
                    card.update(
                        metadata=metadata,
                        source_url=source,
                        metadata_retrieved_at=datetime.now(UTC).isoformat(),
                    )
                    self.save(cert, card)
                _compare_candidate(row, metadata)

            identity = _identity(entry if entry is not None else card.get("identity"))
            _compare_number(identity["card_number"], metadata.get("psa_card_number"))
            if was_complete and card["identity"] != identity:
                raise Rejected("printed identity conflicts with checkpointed metadata")
            self.check_identity(cert, identity)
            if check_only:
                return
            card.update(
                metadata=metadata,
                identity=identity,
                source_url=source,
                status="pending",
                reason=None,
            )
            if local:
                card.setdefault("metadata_retrieved_at", timestamp)
            self.save(cert, card)
            missing = [side for side in SIDES if side not in card["scans"]]
            if missing and not local:
                try:
                    urls = scan_urls(
                        self.live_client().lookup("GetImagesByCertNumber", cert)
                    )
                except ScanUnavailable as exc:
                    raise Rejected(str(exc)) from None
            for side in missing:
                if local:
                    content = _local_scan(
                        self.args.bundle.resolve().parent, row[f"{side}_path"]
                    )
                    url = row.get(f"{side}_url") or source
                else:
                    url = urls[side]
                    content = self.live_client().download(url)
                    timestamp = datetime.now(UTC).isoformat()
                self._save_scan(cert, card, side, content, url, timestamp)
        except Rejected as exc:
            card.update(status="quarantined", reason=str(exc))
            self.save(cert, card)
            print(f"Quarantined {cert}: {exc}", file=sys.stderr, flush=True)
            return
        card.update(status="complete", reason=None)
        self.save(cert, card)
        self.completed_this_run += not was_complete

    def count(self):
        return sum(card["status"] == "complete" for card in self.cards.values())

    def run(self, rows, entries, conflicts):
        self.check_images()
        # Recheck conflicts even when the current checkpoint already meets the target.
        for cert, row in rows.items():
            if self.cards.get(cert, {}).get("status") == "complete":
                self.process(
                    cert,
                    row,
                    entries.get(cert),
                    conflict=cert in conflicts,
                    check_only=True,
                )
        for cert in _ordered_certificates(rows):
            if self.count() >= self.args.target:
                break
            card = self.cards.get(cert, {})
            if card.get("status") == "complete":
                continue
            if (
                self.args.mode == "collect"
                and card.get("status") == "quarantined"
                and not self.args.retry_quarantined
                and card.get("reason") != "printed identity needs review"
                and not (
                    card.get("reason") == "conflicting input rows for certificate"
                    and cert not in conflicts
                )
            ):
                continue
            self.process(
                cert, rows[cert], entries.get(cert), conflict=cert in conflicts
            )

    def publish(self):
        rows = []
        identities = set()
        complete = {
            cert: card
            for cert, card in sorted(self.cards.items())
            if card["status"] == "complete"
        }
        for cert, card in complete.items():
            identity = card["identity"]
            printed = identity["printed_identity_id"]
            if printed not in identities:
                identities.add(printed)
                rows.append(identity)
            grade = card["metadata"]["grade"]
            physical_id = f"psa-{cert}"
            rows.extend(
                [
                    {
                        "schema_version": SCHEMA_VERSION,
                        "record_type": "physical_card",
                        "physical_card_id": physical_id,
                        "printed_identity_id": printed,
                        "psa_certificate": cert,
                        "psa_grade": grade,
                        "psa_class": grade_to_class(grade),
                    },
                    {
                        "schema_version": SCHEMA_VERSION,
                        "record_type": "capture",
                        "capture_id": f"{physical_id}-scan",
                        "physical_card_id": physical_id,
                        "source": "psa_scan",
                        "provenance": card["source_url"],
                        "date": max(
                            scan["retrieved_at"] for scan in card["scans"].values()
                        )[:10],
                        "date_kind": "retrieved",
                        "status": "complete",
                        "images": {
                            side: {"path": scan["path"], "sha256": scan["sha256"]}
                            for side, scan in card["scans"].items()
                        },
                    },
                ]
            )
        output = self.root / MANIFEST
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as temp:
            manifest = Path(temp) / "manifest.jsonl"
            manifest.write_text(
                "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
                encoding="utf-8",
            )
            annotations = Path(temp) / "annotations.jsonl"
            annotations.touch()
            result = validate_dataset(manifest, annotations, self.root)
            if result.errors:
                raise CollectionError(
                    "Pilot manifest validation failed:\n" + "\n".join(result.errors)
                )
            if not output.is_file() or output.read_bytes() != manifest.read_bytes():
                manifest.replace(output)
        return complete

    def report(self, complete, elapsed, stop_reason):
        grades = Counter(f"{card['metadata']['grade']:g}" for card in complete.values())
        classes = Counter(
            grade_to_class(card["metadata"]["grade"]) for card in complete.values()
        )
        failures = {
            cert: card["reason"]
            for cert, card in sorted(self.cards.items())
            if card.get("reason")
        }
        report = {
            "mode": self.args.mode,
            "target": self.args.target,
            "usable_pairs": len(complete),
            "grades": dict(grades),
            "classes": dict(classes),
            "unique_printed_identities": len(
                {card["identity"]["printed_identity_id"] for card in complete.values()}
            ),
            "failures": failures,
            "failure_counts": dict(Counter(failures.values())),
            "stop_reason": stop_reason,
            "reported_at": datetime.now(UTC).isoformat(),
            "elapsed_seconds": round(elapsed, 3),
            "psa_requests": self.client.calls if self.client else 0,
            "scans_written": self.scans_written,
            "new_usable_pairs": self.completed_this_run,
            "new_pairs_per_minute": round(self.completed_this_run * 60 / elapsed, 2)
            if self.completed_this_run and elapsed
            else None,
            "manifest": MANIFEST.as_posix(),
            "storage": PILOT_DIR.as_posix(),
        }
        atomic_write(
            self.directory / "report.json",
            (json.dumps(report, indent=2, sort_keys=True) + "\n").encode(),
        )
        print(
            f"{len(complete)}/{self.args.target} usable pairs. Report: {self.directory / 'report.json'}"
        )

    def write_review(self):
        metadata_fields = (
            "grade",
            "psa_brand",
            "psa_card_number",
            "psa_subject",
            "psa_variety",
            "psa_spec_id",
        )
        fields = ("cert_number", *IDENTITY_COLUMNS, *metadata_fields)
        path = self.directory / "identity-review.csv"
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for cert, card in sorted(self.cards.items()):
            if (
                card.get("reason") == "printed identity needs review"
                and "metadata" in card
            ):
                writer.writerow({"cert_number": cert, **card["metadata"]})
        atomic_write(path, stream.getvalue().encode())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    collect = modes.add_parser(
        "collect", help="fetch verified metadata and official scans from PSA"
    )
    collect.add_argument("--csv", type=Path, default=DEFAULT_CANDIDATES)
    collect.add_argument(
        "--identities", type=Path, help="reviewed identity CSV keyed by cert_number"
    )
    collect.add_argument(
        "--interval",
        type=float,
        default=1,
        help="minimum seconds between network attempts",
    )
    collect.add_argument(
        "--request-budget",
        type=int,
        default=PSA_CALL_LIMIT,
        help="local rolling 24-hour API budget",
    )
    collect.add_argument("--retry-quarantined", action="store_true")
    offline = modes.add_parser(
        "import",
        help="import a verified metadata and scan bundle without network access",
    )
    offline.add_argument(
        "--bundle",
        type=Path,
        required=True,
        help="CSV with paths relative to its directory",
    )
    for mode in (collect, offline):
        mode.add_argument("--data-dir", type=Path, default=DATA_DIR)
        mode.add_argument("--target", type=int, default=50)
    args = parser.parse_args(argv)
    if args.target < 1:
        parser.error("--target must be positive")
    if args.mode == "collect" and (
        args.request_budget < 1 or not isfinite(args.interval) or args.interval < 0
    ):
        parser.error(
            "--request-budget must be positive and --interval must be finite and nonnegative"
        )

    started = time.monotonic()
    try:
        if args.mode == "collect":
            rows, conflicts = _read_csv(
                args.csv, optional=("grade", "set_name", "card_number")
            )
            entries, identity_conflicts = (
                _read_csv(args.identities, IDENTITY_COLUMNS)
                if args.identities
                else ({}, set())
            )
            conflicts.update(identity_conflicts)
        else:
            rows, conflicts = _read_csv(
                args.bundle, LOCAL_COLUMNS, ("front_url", "back_url")
            )
            entries = rows
        directory = args.data_dir.resolve() / PILOT_DIR
        directory.mkdir(parents=True, exist_ok=True)
        with (
            collection_lock(directory / ".pilot.lock"),
            closing(sqlite3.connect(directory / "checkpoint.sqlite3")) as db,
        ):
            pilot = Pilot(db, args)
            code = 0
            stop = None
            try:
                pilot.run(rows, entries, conflicts)
            except QuotaReached as exc:
                code, stop = 2, str(exc)
            except CollectionError as exc:
                code, stop = 1, str(exc)
            except KeyboardInterrupt:
                code, stop = 130, "Interrupted. Rerun to resume."
            complete = pilot.publish()
            if code == 0 and len(complete) < args.target:
                code, stop = 2, "Input exhausted or certificates need review."
            if stop:
                print(stop, file=sys.stderr)
            pilot.write_review()
            pilot.report(complete, time.monotonic() - started, stop)
            return code
    except (CollectionError, OSError, sqlite3.Error, csv.Error, UnicodeError) as exc:
        print(f"PSA pilot stopped. {exc}", file=sys.stderr)
        return 1
