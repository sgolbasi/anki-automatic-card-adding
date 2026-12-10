# SPDX-License-Identifier: AGPL-3.0-or-later

import argparse
import csv
import fcntl
import io
import json
import re
import sys
import warnings
from collections import defaultdict
from contextlib import closing, contextmanager
from dataclasses import dataclass
from getpass import GetPassWarning, getpass
from html import escape
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unicodedata import normalize

from anki.collection import AddNoteRequest, Collection
from anki.consts import MODEL_STD
from anki.errors import NetworkError, SyncError, SyncErrorKind
from anki.stdmodels import get_stock_notetypes
from anki.sync import SyncAuth, SyncOutput

__version__ = "0.1.1"
DATA_DIR = Path.home() / "Library" / "Application Support" / "anki-cards"
KEYCHAIN_SERVICE = "anki-cards"
BASIC_STOCK_KIND = 1


class CliError(Exception):
    pass


def log_in(collection: Collection):
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        email = getpass("AnkiWeb email: ").strip()
        password = getpass("AnkiWeb password: ")
    if not email or not password:
        raise CliError("Enter both your AnkiWeb email and password.")
    return collection.sync_login(email, password, endpoint=None)


def download(collection: Collection, auth):
    # A fresh collection's status check resolves AnkiWeb's sync endpoint.
    status = collection.sync_status(auth)
    if status.new_endpoint:
        auth.endpoint = status.new_endpoint
    print("Sync status checked. Downloading the collection…", flush=True)
    collection.close_for_full_sync()
    collection.full_upload_or_download(auth=auth, server_usn=None, upload=False)
    collection.reopen(after_full_sync=True)


def push_incremental(collection: Collection, auth):
    result = collection.sync_collection(auth, sync_media=False)
    if result.required != SyncOutput.NO_CHANGES:
        required = SyncOutput.ChangesRequired.Name(result.required).lower().replace("_", " ")
        raise CliError(f"AnkiWeb requires a {required}. Sync stopped.")


def basic_model(collection: Collection):
    name, make_stock = get_stock_notetypes(collection)[0]
    stock = make_stock(collection)
    basic = collection.models.by_name(name)
    if (
        basic is None
        or basic["type"] != stock["type"]
        or collection.models.field_names(basic) != collection.models.field_names(stock)
        or len(basic["tmpls"]) != 1
        or any(basic["tmpls"][0][key] != stock["tmpls"][0][key] for key in ("qfmt", "afmt", "did"))
    ):
        basic = collection.models.get(collection.models.add_dict(stock).id)
    return basic


def error_message(error):
    if isinstance(error, CliError):
        return str(error)
    if isinstance(error, SyncError):
        if error.kind is SyncErrorKind.AUTH:
            return "AnkiWeb rejected authentication."
        status = re.search(r"\b(?:code=|HTTP(?: status)?[ :]+)([1-5][0-9]{2})\b", str(error))
        detail = f" (HTTP {status.group(1)})" if status else ""
        return f"Anki reported a sync error{detail}."
    if isinstance(error, NetworkError):
        return "Could not complete the request to AnkiWeb."
    if isinstance(error, KeyboardInterrupt):
        return "Sync interrupted."
    return f"Anki operation failed ({type(error).__name__})."


def keychain():
    from keyring.backends.macOS import Keyring

    return Keyring()


def saved_auth():
    try:
        value = keychain().get_password(KEYCHAIN_SERVICE, str(DATA_DIR))
        if value is not None:
            return SyncAuth(**json.loads(value))
    except Exception:
        raise CliError("Could not read the AnkiWeb sync key from macOS Keychain.") from None
    raise CliError("The AnkiWeb sync key is missing from macOS Keychain.")


def initialize(path):
    if path.exists():
        raise CliError(f"Anki Cards is already initialized at {path}.")
    if not sys.stdin.isatty():
        raise CliError("Run init in an interactive terminal for hidden credential entry.")

    with TemporaryDirectory(prefix="init-", dir=DATA_DIR) as directory:
        staging = Path(directory) / "collection"
        staging.mkdir()
        with closing(Collection(str(staging / path.name))) as collection:
            auth = log_in(collection)
            print("Signed in. Checking sync status with AnkiWeb…", flush=True)
            download(collection, auth)
        try:
            secret = json.dumps({"hkey": auth.hkey, "endpoint": auth.endpoint or None})
            keychain().set_password(KEYCHAIN_SERVICE, str(DATA_DIR), secret)
        except Exception:
            raise CliError("Could not save the AnkiWeb sync key in macOS Keychain.") from None
        staging.rename(path.parent)
    print(f"Initialized Anki Cards. Local collection: {path}")


@dataclass(frozen=True)
class Row:
    line: int
    front: str
    back: str


def read_csv(path):
    try:
        content = path.read_bytes().decode("utf-8-sig")
    except OSError as error:
        raise CliError(f"Could not read {path} ({error.strerror}).") from None
    except UnicodeDecodeError as error:
        prefix = error.object[:error.start].replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        line = prefix.count(b"\n") + 1
        raise CliError(f"Line {line}: invalid UTF-8.") from None

    reader = csv.reader(io.StringIO(content, newline=""), strict=True)
    try:
        header = next(reader, None)
    except csv.Error as error:
        raise CliError(f"Line 1: {error}.") from None
    if header != ["Front", "Back"]:
        raise CliError("Line 1: expected the headers Front,Back.")

    rows = []
    errors = []
    while True:
        line = reader.line_num + 1
        try:
            fields = next(reader)
        except StopIteration:
            break
        except csv.Error as error:
            errors.append(f"Line {line}: {error}.")
            continue
        if len(fields) != 2:
            errors.append(f"Line {line}: expected 2 fields, found {len(fields)}.")
            continue
        front, back = fields
        for label, field in zip(header, fields):
            if not field.strip():
                errors.append(f"Line {line}: {label} is empty.")
        rows.append(Row(line, front, back))
    if errors:
        raise CliError("\n".join(errors))
    return rows


def anki_field(value):
    text = normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))
    return escape(text, quote=False).replace("\n", "<br>")


def existing_basic_cards(collection, deck_id):
    fronts = defaultdict(set)
    for card_id in collection.decks.cids(deck_id):
        note = collection.get_card(card_id).note()
        model = note.note_type()
        if model["type"] != MODEL_STD:
            continue
        field_names = collection.models.field_names(model)
        kind = model.get("originalStockKind")
        is_basic = kind == BASIC_STOCK_KIND
        legacy_basic = not kind and model["name"] == "Basic"
        if not (is_basic or legacy_basic):
            continue
        if "Front" in field_names and "Back" in field_names:
            front_name, back_name = "Front", "Back"
        elif is_basic and len(field_names) >= 2:
            front_name, back_name = field_names[:2]
        else:
            continue
        front = normalize("NFC", note[front_name])
        back = normalize("NFC", note[back_name])
        fronts[front].add(back)
    return fronts


def plan_import(collection, args, rows):
    deck = collection.decks.by_name(args.deck)
    if not deck or deck["name"] != args.deck:
        raise CliError(f"Deck {args.deck!r} does not exist in the local collection.")
    deck_id = deck["id"]
    fronts = existing_basic_cards(collection, deck_id)
    additions = []
    for row in rows:
        front, back = anki_field(row.front), anki_field(row.back)
        known_backs = fronts[front]
        if back in known_backs:
            action = "skip (exact match)"
        elif known_backs:
            action = "skip (front matches, back differs)"
        else:
            action = "would add" if args.dry_run else "add"
            known_backs.add(back)
            additions.append((front, back))
        print(f"Line {row.line}: {action} — {row.front!r}")
    return deck_id, additions


def import_cards(collection, args, rows, auth):
    deck_id, additions = plan_import(collection, args, rows)
    count = len(additions)
    skipped = len(rows) - count
    if not additions:
        push_incremental(collection, auth)
        print(f"Added 0, skipped {skipped}.")
        return

    model = basic_model(collection)
    requests = []
    for front, back in additions:
        note = collection.new_note(model)
        note.fields[:2] = [front, back]
        requests.append(AddNoteRequest(note, deck_id))
    collection.add_notes(requests)
    print(f"Added {count} locally, skipped {skipped}. Syncing incrementally…", flush=True)
    try:
        push_incremental(collection, auth)
    except (Exception, KeyboardInterrupt) as error:
        raise CliError(
            f"{error_message(error)}\nSending {count} local addition(s) to AnkiWeb is pending. "
            "Run anki-cards sync to retry."
        ) from None
    print(f"Added {count}, skipped {skipped}. AnkiWeb sync complete.")


@contextmanager
def local_snapshot(path):
    with TemporaryDirectory(prefix="anki-csv-preview-") as directory:
        snapshot = Path(directory) / path.name
        copyfile(path, snapshot)
        # A previous interrupted process may have left uncheckpointed changes.
        wal = path.with_name(path.name + "-wal")
        if wal.exists():
            copyfile(wal, snapshot.with_name(snapshot.name + "-wal"))
        with closing(Collection(str(snapshot))) as collection:
            yield collection


def run():
    parser = argparse.ArgumentParser(prog="anki-cards", description="Import Basic cards into AnkiWeb.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Sign in once and download your collection.")
    commands.add_parser("decks", help="List decks from the local collection.")
    commands.add_parser("sync", help="Incrementally sync the saved local collection.")
    add = commands.add_parser("add", help="Import a UTF-8 CSV with Front,Back headers.")
    add.add_argument("--deck", required=True, help="Name of an existing deck.")
    add.add_argument("--input", type=Path, required=True, help="Path to the CSV.")
    add.add_argument("--dry-run", action="store_true", help="Only report which rows would be imported.")
    args = parser.parse_args()
    rows = read_csv(args.input) if args.command == "add" else []
    path = DATA_DIR / "collection" / "collection.anki2"
    if args.command == "init":
        DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not path.is_file():
        raise CliError("No local collection. Run anki-cards init first.")

    lock_mode = "a" if args.command == "init" else "r"
    with (DATA_DIR / "run.lock").open(lock_mode) as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise CliError("Another anki-cards command is already running.") from None
        if args.command == "init":
            initialize(path)
        elif args.command == "decks":
            with local_snapshot(path) as collection:
                for deck in collection.decks.all_names_and_ids(include_filtered=False):
                    print(deck.name)
        elif args.command == "add" and args.dry_run:
            print("Dry run based on the local copy. Results may change after syncing with AnkiWeb.")
            with local_snapshot(path) as collection:
                _, additions = plan_import(collection, args, rows)
            print(f"Dry run: would add {len(additions)}, skip {len(rows) - len(additions)}.")
        else:
            auth = saved_auth()
            with closing(Collection(str(path))) as collection:
                print("Syncing the local collection with AnkiWeb…", flush=True)
                push_incremental(collection, auth)
                if args.command == "add":
                    import_cards(collection, args, rows, auth)
                else:
                    print("AnkiWeb sync complete.")


def main():
    try:
        run()
    except (KeyboardInterrupt, EOFError, GetPassWarning):
        sys.exit("Error: Credential entry or import interrupted.")
    except Exception as error:
        sys.exit(f"Error: {error_message(error)}")


if __name__ == "__main__":
    main()
