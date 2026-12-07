#!/usr/bin/env python3
"""Attach queued sidecar entries to one card_run line (S16-227), or append an entry to the sidecar queue.

  card_sidecar_attach.py QUEUE LINE            print the line to run: LINE, or LINE with --sidecar added
  card_sidecar_attach.py QUEUE ENTRY --append  validate and append "NAME|CLASS|PROGRAM ARGS|LINKS" (input files in QUEUE.files/)
  card_sidecar_attach.py QUEUE --settle        settle finished attachments without attaching

Attaching never fails the queue: on any problem it prints LINE unchanged and exits 0. Entries are claimed under a
lock into QUEUE.claims/. The next call settles each claim from <pack>.result.json (written by the card_run that carried the pack): an entry that did not run goes
back to the queue once, then to QUEUE.rejects. A claim blocks nothing, so a crash or timeout strands no marker.
The queue runner is sequential: it runs LINE to completion before calling again.
"""
import argparse
from contextlib import contextmanager
import json
import os
import re
from pathlib import Path
import runpy
import shlex
import sys
import tempfile
import time
import uuid

PREFIX = "python tools/card_run "
RESERVED = {"card_pack.sh", "claude-unpack", "sidecars"}
FLAGS = {"benchmark"}
VALUED = {"config", "lock", "external-lock", "baseline-name", "timeout", "threads", "cores", "sidecar",
          "sidecar-memory-mib", "sidecar-timeout", "pack", "pack-memory-mib", "profile", "transport-timeout",
          "stage-timeout", "transfer", "dma-threshold", "collect", "collect-dir", "receipt", "file", "file-list"}


def runner():
    return runpy.run_path(str(Path(__file__).with_name("card_run")))


@contextmanager
def locked(path, timeout):
    with path.open("ab") as handle:
        deadline = time.monotonic() + timeout
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("queue lock busy")
                time.sleep(0.05)
        yield


def publish(path, data):
    temp = path.with_name(path.name + ".tmp")
    with temp.open("wb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)


def rows_of(path):
    return [r for r in (path.read_bytes().split(b"\n") if path.exists() else []) if r.strip()]


def validate(row, pool, card):
    """Return (name, class, input names) for a good entry, else raise ValueError with the reason."""
    text = row.decode("utf8")
    # pack_manifest splits on "\n" only, so any other line break would split the entry elsewhere (and a tab its row id).
    if re.search("[\r\n\t\x0b\x0c\x1c-\x1e\x85\u2028\u2029]", text):
        raise ValueError("line break or tab in entry")
    with tempfile.TemporaryDirectory() as tmp:
        manifest = Path(tmp) / "one"
        manifest.write_bytes(row + b"\n")
        try:
            pack_class, _ = card["pack_manifest"](manifest, sidecar=True)
        except OSError as error:
            raise ValueError(str(error))
    _, _, command, links = text.split("|")
    inputs = [command.split()[0], *(link.split(":", 1)[0] for link in links.split())]
    for name in inputs:
        if name in card["STAGING_RESERVED"] or name in RESERVED:
            raise ValueError("reserved staging name %s" % name)
        if not (pool / card["staging_name"](name)).is_file():
            raise ValueError("missing input file %s" % (pool / name))
    return text.split("|")[0], pack_class, inputs


def split_row(row):
    """Queue rows are "ID<TAB>ENTRY"; a row without an id is its own id."""
    i = row.find(b"\t")
    return (row[:i], row[i + 1:]) if i > 0 else (row, row)


def upgrade_legacy(queue):
    """Give each row without an id a fresh one, so a requeued row is never mistaken for an identical queued row."""
    rows = rows_of(queue)
    if any(b"\t" not in r for r in rows):
        publish(queue, b"".join((r if b"\t" in r else uuid.uuid4().hex[:12].encode() + b"\t" + r) + b"\n"
                                for r in rows))


def reject(queue, entry, reason):
    path = queue.with_name(queue.name + ".rejects")
    line = entry + b"\t" + reason.encode("utf8", "replace") + b"\n"
    if not (path.exists() and line in path.read_bytes().splitlines(keepends=True)):
        with path.open("ab") as out:
            out.write(line)


def readd(queue, rows):
    """Put rows back at the front of the queue, except those whose id the queue already holds (replay-safe)."""
    have = rows_of(queue)
    ids = {split_row(r)[0] for r in have}
    rows = [r for r in rows if split_row(r)[0] not in ids]
    if rows:
        publish(queue, b"".join(r + b"\n" for r in [*rows, *have]))


def outcome_of(claim):
    return Path(str(claim.with_suffix(".pack")) + ".result.json")


def apply_settling(queue, settling):
    """Apply a settle decision. Idempotent, so a crash anywhere in it is repaired by the next settle."""
    plan = json.loads(settling.read_text())
    readd(queue, [r.encode("utf8") for r in plan["requeue"]])
    for entry in plan["reject"]:
        reject(queue, entry.encode("utf8"), "the sidecar did not run in two attachments")
    publish(queue.with_name(queue.name + ".retried"), json.dumps(plan["retried"]).encode())
    claim = settling.with_suffix(".json")
    outcome_of(claim).unlink(missing_ok=True)
    claim.with_suffix(".pack").unlink(missing_ok=True)
    claim.unlink(missing_ok=True)
    settling.unlink()


def settle(queue, in_flight_ok=False):
    """in_flight_ok (a hand-run --settle): a committed claim with no result file may still be running, so skip it."""
    claims, retried_path = queue.with_name(queue.name + ".claims"), queue.with_name(queue.name + ".retried")
    if not claims.is_dir():
        return
    for settling in sorted(claims.glob("*.settling")):
        apply_settling(queue, settling)
    retried = set(json.loads(retried_path.read_text())) if retried_path.exists() else set()
    for claim in sorted(claims.glob("*.json")):
        if claim.name.endswith(".result.json"):
            continue
        info = json.loads(claim.read_text())
        committed, ran = info["committed"], {}
        try:  # written only by the card_run that carried this pack
            ran = {j["name"]: j.get("exit_code") for j in json.loads(outcome_of(claim).read_text())["sidecar"]}
        except (OSError, ValueError, KeyError, TypeError):
            if committed and in_flight_ok and not outcome_of(claim).exists():
                continue
        requeue, rejected = [], []
        for ident, text in info["rows"]:
            if ran.get(text.split("|")[0]) is not None:
                retried.discard(ident)
            elif not committed:  # the attach never finished: the line did not carry this pack
                requeue.append("%s\t%s" % (ident, text))
            elif ident in retried:
                rejected.append(text)
            else:
                retried.add(ident)
                requeue.append("%s\t%s" % (ident, text))
        settling = claim.with_suffix(".settling")
        publish(settling, json.dumps(dict(requeue=requeue, reject=rejected, retried=sorted(retried))).encode())
        apply_settling(queue, settling)


def option_values(tokens):
    """Options before the program of a card_run line, and the program's index; anything unknown raises."""
    found, i = {}, 0
    while i < len(tokens) and tokens[i].startswith("-"):
        name, equals, value = tokens[i][2:].partition("=")
        if name in FLAGS and not equals:
            found[name], i = True, i + 1
        elif name in VALUED:
            if not equals:
                i += 1
                value = tokens[i]
            found.setdefault(name, []).append(value)
            i += 1
        else:
            raise ValueError("unknown option %s" % tokens[i])
    return found, i


def attach(queue, line):
    if not line.startswith(PREFIX):
        return line
    upgrade_legacy(queue)
    settle(queue)  # replays an interrupted settle first, before anything is chosen
    if not rows_of(queue):
        return line
    tokens = shlex.split(line[len(PREFIX):])
    options, at = option_values(tokens)
    if options.get("benchmark") or "sidecar" in options or "pack" in options or "profile" in options:
        return line
    card = runner()
    cap = int(options.get("sidecar-memory-mib", [card["SIDECAR_MEMORY_MIB"]])[0])
    cores = options.get("cores", [None])[-1]
    if cores is not None:
        used = len({int(c) for c in cores.split(",")})
    elif "threads" in options:
        used = (int(options["threads"][-1]) + 3) // 4
    else:
        return line  # card_run refuses a sidecar beside a main job that declares no cores
    config = json.loads(Path(options.get("config", [card["main_root"](card["ROOT"]) / "config/card.local.json"])[-1])
                        .read_text(encoding="utf8"))
    memory = card["CARD_MEMORY_MIB"] - card["MEMORY_MARGIN_MIB"] - (config.get("memoryMB") or 1)
    limit = min(60 - used, card["MEMORY_PACK_MAX"], min(memory, card["MEMORY_PACK_BUDGET_MIB"]) // cap)
    if not 0 < used < 60 or not 0 < cap <= card["MEMORY_PACK_CAP_MIB"] or limit <= 0:
        return line
    pool = queue.with_name(queue.name + ".files")
    main_files = card["staged_files"]([Path(f) for f in options.get("file", [])],
                                      (options.get("file-list") or [None])[-1])
    main_names = {p.name for p in main_files}
    # The staged total card_run will check: program, main files, card_pack.sh, the pack, and the transport's helpers.
    transport = card["SSHTransport"](config, 10.0, 120.0, "auto", 1048576, [], Path("."))
    overhead = transport.stage_overhead(packed="file-list" in options, sidecar=True)
    room = config.get("maxStageMiB", 64) * 1024 * 1024 - overhead - sum(
        Path(f).stat().st_size for f in [tokens[at], *main_files, Path(card["ROOT"]) / "tools/card_pack.sh"])
    chosen, names, pack_class, kept, extra = [], set(), None, [], []
    for row in rows_of(queue):
        ident, entry = split_row(row)
        try:
            name, kind, inputs = validate(entry, pool, card)
        except (ValueError, OSError, UnicodeDecodeError) as error:
            reject(queue, entry, str(error))
            continue
        new = [n for n in inputs if n not in extra]
        cost = len(entry) + 1 + sum((pool / n).stat().st_size for n in new)
        if (len(chosen) >= limit or kind != (pack_class or kind) or name in names or main_names & set(inputs)
                or cost > room):
            kept.append(row)
            continue
        pack_class, room = kind, room - cost
        names.add(name)
        chosen.append(row)
        extra += new
    keep = b"".join(r + b"\n" for r in kept)
    if not chosen:
        publish(queue, keep)
        return line
    claims = queue.with_name(queue.name + ".claims")
    claims.mkdir(exist_ok=True)
    pack = claims / ("sidecar-%s.pack" % uuid.uuid4().hex[:12])
    claim = pack.with_suffix(".json")
    pairs = [split_row(r) for r in chosen]
    info = dict(time=time.time(), committed=False, rows=[[i.decode("utf8"), e.decode("utf8")] for i, e in pairs])
    if pack.name in main_names or pack.name in extra:
        raise ValueError("pack name collides with a staged file")
    # The claim (it holds the rows) is durable before the queue loses them; "committed" says the queue was rewritten.
    publish(claim, json.dumps(info).encode())
    publish(pack, b"".join(e + b"\n" for _, e in pairs))
    try:
        publish(queue, keep)
        publish(claim, json.dumps(dict(info, committed=True)).encode())
    except BaseException:
        readd(queue, chosen)  # if this fails too, the uncommitted claim is repaired by the next settle
        claim.unlink(missing_ok=True)
        pack.unlink(missing_ok=True)
        raise
    files = [x for n in extra for x in ("--sidecar-file", (pool / n).as_posix())]
    return PREFIX + shlex.join(["--sidecar", pack.as_posix(), *files]) + " " + line[len(PREFIX):]


def append(queue, entry, lock_timeout):
    row = entry.rstrip("\r\n").encode("utf8")
    validate(row, queue.with_name(queue.name + ".files"), runner())
    with locked(queue.with_name(queue.name + ".lock"), lock_timeout):
        publish(queue, b"".join(r + b"\n" for r in rows_of(queue)) + uuid.uuid4().hex[:12].encode() + b"\t" + row + b"\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("queue", type=Path)
    parser.add_argument("line", nargs="?")
    parser.add_argument("--append", action="store_true")
    parser.add_argument("--settle", action="store_true")
    parser.add_argument("--lock-timeout", type=float, default=10.0)
    args = parser.parse_args(argv)
    if args.append or args.settle:
        try:
            if sys.platform == "cygwin":
                raise RuntimeError("run under the Windows Python: the queue lock is msvcrt-based")
            if args.append:
                append(args.queue, args.line, args.lock_timeout)
            else:
                with locked(args.queue.with_name(args.queue.name + ".lock"), args.lock_timeout):
                    upgrade_legacy(args.queue)
                    settle(args.queue, in_flight_ok=True)
        except Exception as error:
            print("card_sidecar_attach: %s" % error, file=sys.stderr)
            return 2
        return 0
    result = args.line
    try:
        if sys.platform == "cygwin":
            raise RuntimeError("run under the Windows Python: the queue lock is msvcrt-based")
        with locked(args.queue.with_name(args.queue.name + ".lock"), args.lock_timeout):
            result = attach(args.queue, args.line)
    except Exception as error:
        print("card_sidecar_attach: line left unchanged: %s" % error, file=sys.stderr)
    sys.stdout.buffer.write((result + "\n").encode("utf8"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
