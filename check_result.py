#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_result.py - data-level self-check for experiment results.

Standard library only. No network access, no third-party packages, no writes
outside the optional --json report path.

It performs the mechanical checks people reliably skip:

  1. File fingerprint   size, rows, sha256 prefix, mtime - proof of which file
  2. Row reconciliation actual rows against the expected count
  3. Duplicate rows     exact duplicates, the classic export/merge accident
  4. Key uniqueness     repeated primary keys
  5. Missing values     per-column rate, worst offenders first
  6. Group counts       groups sum to the total; empty group labels flagged
  7. Split leakage      the same key present in more than one split
  8. Constant columns   a single value across all rows
  9. Outliers           IQR times 3, deliberately wider than the usual 1.5
 10. Label distribution class shares, with an imbalance warning

Usage
-----
    # shortest form
    python3 check_result.py data/result.csv

    # full check
    python3 check_result.py data/result.csv \
        --expect-rows 12000 --key user_id --split split --label label

    # keep a report next to the run
    python3 check_result.py data/result.csv --expect-rows 12000 --json report.json

Exit codes: 0 no failures, 1 at least one FAIL, 2 bad arguments or unreadable file.
Chain it after a training script so a broken dataset stops the pipeline early.
"""

import argparse
import csv
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime

__version__ = "1.0.0"

OK, WARN, FAIL = "OK", "WARN", "FAIL"
MARK = {OK: "[ OK ]", WARN: "[WARN]", FAIL: "[FAIL]"}
NULLS = ("", "na", "nan", "null", "none", "-")


class Report:
    """Collects check outcomes and renders a fixed-width summary."""

    def __init__(self):
        self.rows = []

    def add(self, level, name, detail=""):
        self.rows.append({"level": level, "name": name, "detail": detail})

    def count(self, level):
        return sum(1 for r in self.rows if r["level"] == level)

    def render(self):
        width = max((len(r["name"]) for r in self.rows), default=10)
        out = ["%s %s  %s" % (MARK[r["level"]], r["name"].ljust(width), r["detail"])
               for r in self.rows]
        n_ok, n_warn, n_fail = self.count(OK), self.count(WARN), self.count(FAIL)
        out.append("")
        out.append("-" * 70)
        out.append("pass %d  warn %d  fail %d" % (n_ok, n_warn, n_fail))
        if n_fail:
            out.append("Verdict: FAIL. Fix the data before analyzing it further.")
        elif n_warn:
            out.append("Verdict: CONDITIONAL. Read each warning and confirm it cannot move the claim.")
        else:
            out.append("Verdict: data layer clear. Controls and statistical assumptions still need a human.")
        return "\n".join(out)


def read_csv(path, encoding):
    with open(path, "r", encoding=encoding, newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return reader.fieldnames or [], rows


def to_float(value):
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if text.lower() in NULLS:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def is_null(value):
    return str(value if value is not None else "").strip().lower() in NULLS


def fingerprint(path, n_rows, n_cols):
    stat = os.stat(path)
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return {
        "path": os.path.abspath(path),
        "bytes": stat.st_size,
        "mtime": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "sha256_16": digest.hexdigest()[:16],
        "rows": n_rows,
        "cols": n_cols,
    }


def run_checks(args, cols, rows, rep):
    n = len(rows)

    info = fingerprint(args.file, n, len(cols))
    rep.add(OK, "fingerprint",
            "%s | %d rows x %d cols | sha256 %s... | modified %s"
            % (os.path.basename(info["path"]), n, len(cols),
               info["sha256_16"], info["mtime"]))

    if args.expect_rows is None:
        rep.add(WARN, "row reconciliation", "no --expect-rows given, cannot compare to the plan")
    else:
        diff = n - args.expect_rows
        ratio = abs(diff) / float(args.expect_rows) if args.expect_rows else 0.0
        if diff == 0:
            rep.add(OK, "row reconciliation", "actual %d = expected %d" % (n, args.expect_rows))
        elif ratio <= args.tolerance:
            rep.add(WARN, "row reconciliation",
                    "actual %d, expected %d, off by %+d (%.1f%%, inside tolerance - explain it)"
                    % (n, args.expect_rows, diff, ratio * 100))
        else:
            rep.add(FAIL, "row reconciliation",
                    "actual %d, expected %d, off by %+d (%.1f%%) - resolve before analysis"
                    % (n, args.expect_rows, diff, ratio * 100))

    seen_rows = Counter(tuple(r.get(c, "") for c in cols) for r in rows)
    dup_rows = sum(v - 1 for v in seen_rows.values() if v > 1)
    if dup_rows:
        level = FAIL if dup_rows > max(5, n * 0.01) else WARN
        rep.add(level, "duplicate rows", "%d duplicated (%.2f%%)" % (dup_rows, dup_rows * 100.0 / n))
    else:
        rep.add(OK, "duplicate rows", "none")

    if args.key:
        if args.key not in cols:
            rep.add(FAIL, "key uniqueness", "column %s not present" % args.key)
        else:
            keys = Counter(str(r.get(args.key, "")).strip() for r in rows)
            blank = keys.get("", 0)
            dups = {k: v for k, v in keys.items() if v > 1 and k != ""}
            if dups:
                rep.add(FAIL, "key uniqueness",
                        "%d keys repeat, e.g. %s" % (len(dups), list(dups.items())[:3]))
            else:
                rep.add(OK, "key uniqueness", "unique, %d keys" % (len(keys) - (1 if blank else 0)))
            if blank:
                rep.add(WARN, "empty keys", "%d rows have no key" % blank)

    missing = []
    for c in cols:
        m = sum(1 for r in rows if is_null(r.get(c)))
        if m:
            missing.append((c, m, m * 100.0 / n))
    if not missing:
        rep.add(OK, "missing values", "none")
    else:
        missing.sort(key=lambda x: -x[2])
        worst = ", ".join("%s %.1f%%" % (c, p) for c, _, p in missing[:4])
        if any(p > 20 for _, _, p in missing):
            level = FAIL
        elif any(5 < p <= 20 for _, _, p in missing):
            level = WARN
        else:
            level = OK
        rep.add(level, "missing values", "%d columns affected: %s" % (len(missing), worst))

    if args.group:
        if args.group not in cols:
            rep.add(FAIL, "group counts", "column %s not present" % args.group)
        else:
            counts = Counter(str(r.get(args.group, "")).strip() for r in rows)
            rep.add(OK, "group counts", "%d groups, sum %d = total %d"
                    % (len(counts), sum(counts.values()), n))
            rep.add(OK, "group shares", ", ".join("%s=%d" % (k or "(empty)", v)
                                                  for k, v in counts.most_common(6)))
            if counts.get("", 0):
                rep.add(WARN, "empty group labels",
                        "%d rows have no group and will be dropped silently by groupby" % counts[""])

    if args.split and args.key and args.split in cols and args.key in cols:
        where = defaultdict(set)
        for r in rows:
            k = str(r.get(args.key, "")).strip()
            if k:
                where[k].add(str(r.get(args.split, "")).strip())
        leaked = sum(1 for v in where.values() if len(v) > 1)
        if leaked:
            pct = leaked * 100.0 / max(len(where), 1)
            rep.add(FAIL if pct > 1 else WARN, "split leakage",
                    "%d keys appear in more than one split (%.2f%%) - metrics will be inflated"
                    % (leaked, pct))
        else:
            rep.add(OK, "split leakage", "no key appears in more than one split")

    constants = []
    for c in cols:
        values = set(str(r.get(c, "")).strip() for r in rows)
        if len(values) == 1 and n > 10:
            constants.append((c, list(values)[0][:20]))
    if constants:
        rep.add(WARN, "constant columns", "%d single-valued columns, check the merge: %s"
                % (len(constants), ", ".join("%s=%s" % x for x in constants[:3])))
    else:
        rep.add(OK, "constant columns", "none")

    numeric = []
    for c in cols:
        values = [to_float(r.get(c)) for r in rows]
        good = [v for v in values if v is not None]
        if len(good) >= max(10, n * 0.5):
            numeric.append((c, good))

    flagged = []
    for c, good in numeric:
        ordered = sorted(good)
        q1 = ordered[int(len(ordered) * 0.25)]
        q3 = ordered[int(len(ordered) * 0.75)]
        iqr = q3 - q1
        if iqr <= 0:
            continue
        low, high = q1 - 3 * iqr, q3 + 3 * iqr
        out = sum(1 for v in good if v < low or v > high)
        if out:
            flagged.append((c, out, out * 100.0 / len(good)))
    if flagged:
        flagged.sort(key=lambda x: -x[2])
        level = FAIL if any(p > 5 for _, _, p in flagged) else WARN
        rep.add(level, "outliers",
                "IQR x3: " + ", ".join("%s %d (%.1f%%)" % f for f in flagged[:4]))
    elif numeric:
        rep.add(OK, "outliers", "nothing beyond IQR x3")

    if args.label:
        if args.label not in cols:
            rep.add(FAIL, "label distribution", "column %s not present" % args.label)
        else:
            counts = Counter(str(r.get(args.label, "")).strip() for r in rows)
            total = sum(counts.values()) or 1
            rep.add(OK, "label distribution", "%d classes | %s" % (
                len(counts),
                ", ".join("%s=%.1f%%" % (k or "(empty)", v * 100.0 / total)
                          for k, v in counts.most_common(8))))
            if len(counts) > 1:
                smallest = min(counts.values())
                if smallest / float(total) < 0.01:
                    rep.add(WARN, "class imbalance",
                            "smallest class is %.2f%% - accuracy misleads, use F1 or AUPRC"
                            % (smallest * 100.0 / total))

    return info


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="check_result.py",
        description="Data-level self-check for experiment results. Standard library only.",
        epilog="Example: python3 check_result.py result.csv --expect-rows 12000 "
               "--key id --split split",
    )
    parser.add_argument("file", help="CSV file to check")
    parser.add_argument("--expect-rows", type=int, default=None,
                        help="expected row count, used for reconciliation")
    parser.add_argument("--key", default=None,
                        help="primary key column, used for duplicates and leakage")
    parser.add_argument("--split", default=None,
                        help="column holding the dataset split, e.g. train/val/test")
    parser.add_argument("--label", default=None,
                        help="label column, prints the class distribution")
    parser.add_argument("--group", default=None,
                        help="group column, prints counts and checks the total")
    parser.add_argument("--json", dest="json_out", default=None,
                        help="write the report as JSON to this path")
    parser.add_argument("--encoding", default="utf-8-sig",
                        help="file encoding, default utf-8-sig; try gbk for Excel exports")
    parser.add_argument("--tolerance", type=float, default=0.02,
                        help="row-count tolerance as a fraction, default 0.02")
    parser.add_argument("--version", action="version", version="check_result.py %s" % __version__)
    args = parser.parse_args(argv)

    if not os.path.isfile(args.file):
        print("error: file not found: %s" % args.file, file=sys.stderr)
        return 2

    try:
        cols, rows = read_csv(args.file, args.encoding)
    except UnicodeDecodeError:
        print("error: cannot decode as %s, try --encoding gbk" % args.encoding, file=sys.stderr)
        return 2
    except (OSError, csv.Error) as exc:
        print("error: could not read file: %s" % exc, file=sys.stderr)
        return 2

    if not rows:
        print("error: no data rows in %s" % args.file, file=sys.stderr)
        return 2

    rep = Report()
    info = run_checks(args, cols, rows, rep)

    print("Experiment data self-check  %s" % datetime.now().strftime("%Y-%m-%d %H:%M"))
    print("=" * 70)
    print(rep.render())

    if args.json_out:
        payload = {
            "tool": "check_result.py",
            "version": __version__,
            "checked_at": datetime.now().isoformat(timespec="seconds"),
            "file": info,
            "checks": rep.rows,
            "summary": {OK: rep.count(OK), WARN: rep.count(WARN), FAIL: rep.count(FAIL)},
        }
        try:
            with open(args.json_out, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        except OSError as exc:
            print("error: could not write %s: %s" % (args.json_out, exc), file=sys.stderr)
            return 2
        print("\nreport written to %s" % args.json_out)

    return 1 if rep.count(FAIL) else 0


if __name__ == "__main__":
    sys.exit(main())
