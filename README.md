# ai-experiment-check

A checklist and a small script for verifying experiment results before they go into a paper.

AI tools made it cheap to produce a result — a table, a figure, a p-value — and just as cheap to produce a wrong one. This is a short, opinionated procedure for catching the wrong ones, plus a script that automates the mechanical part.

Two pieces, no dependencies:

| File | What it is |
| --- | --- |
| `experiment-checklist.html` | A single offline HTML page: 6 gates, 31 items, 3-level verdict, three domain appendices, print-ready |
| `check_result.py` | Standard-library Python: 10 data-level checks on a CSV, non-zero exit code on failure |

## Why this exists

Most retractions and most wasted weeks come from a small set of boring failures: the sample size was not what you thought, a control failed, the split leaked, the claim depended on four outliers, the number in the abstract does not match the number in the table.

None of those are caught by looking harder at the result. They are caught by a fixed procedure applied every time, before you believe the result.

## Install (macOS)

Double-click `install.command`. It:

1. checks for `python3` (nothing to `pip install`)
2. copies the files to `~/Documents/ai-experiment-check`
3. creates `~/.local/bin/check-result`
4. offers to add `~/.local/bin` to your `PATH`
5. runs a self-test and opens the checklist

No `sudo`, no network access. `uninstall.command` reverses all of it, including the `PATH` block, and refuses to delete a directory it did not create.

If macOS blocks the file: right-click, Open, then Open again. Or run `bash install.command`.

### Without installing

```bash
python3 check_result.py your_data.csv --expect-rows 12000 --key id --split split
open experiment-checklist.html
```

## The script

```bash
# shortest form
check-result data/result.csv

# full check
check-result data/result.csv \
    --expect-rows 12000 \
    --key user_id \
    --split split \
    --label label \
    --group treatment

# keep a report next to the run
check-result data/result.csv --expect-rows 12000 --json report.json
```

| Check | Catches |
| --- | --- |
| fingerprint | which file you actually analyzed (sha256, rows, mtime) |
| row reconciliation | actual rows against the plan |
| duplicate rows | export and merge accidents |
| key uniqueness | a primary key that is not unique |
| missing values | columns with high null rates, worst first |
| group counts | groups that do not sum to the total, silent empty labels |
| split leakage | the same key in train and test |
| constant columns | a broken join or a failed scrape |
| outliers | values beyond IQR x 3 |
| label distribution | class imbalance that makes accuracy meaningless |

Output is graded `[ OK ]`, `[WARN]`, `[FAIL]`. Exit codes: `0` clean, `1` at least one failure, `2` bad input. That makes it usable as a gate:

```bash
python3 train.py && check-result out/preds.csv --expect-rows 12000 && python3 evaluate.py
```

The pipeline stops when the data is wrong, not six hours later when the numbers look odd.

## The checklist

Six gates, in the order that makes failures cheapest to find:

| Gate | Question |
| --- | --- |
| 1 Input integrity | Am I analyzing the file I think I am |
| 2 Reproducibility | Does it come back the same on a rerun |
| 3 Internal consistency | Do the totals, units, and numbers agree |
| 4 Controls and bias | Is the effect from the treatment or from the batch |
| 5 Statistical validity | Does the test match the data |
| 6 Robustness | Does the claim survive another defensible choice |

Verdict:

- **A Pass** — all gates clear, goes into the manuscript
- **B Conditional** — outstanding items, but the conclusion does not change direction; qualify it and log the follow-up
- **C Fail** — do not proceed

Three outcomes are automatic Fail: a failed control, an unexplained sample-size gap, or a claim that flips under one reasonable alternative analysis.

Checkbox state saves to `localStorage`, so the page survives a reload. Print gives six A4 pages with writable checkboxes.

## What this does not do

The script covers the data layer only. Gates 4, 5, and 6 — controls, statistical assumptions, robustness — cannot be automated and have to be done by a person who understands the domain. The checklist is a scaffold for that thinking, not a certification.

Numbers on a page can pass all ten checks and still be meaningless.

## Security

Written to be read before it is run:

- no network calls anywhere: no `curl`, no `wget`, no HTTP client in the Python
- no `sudo`, no writes outside the two configurable install paths
- the uninstaller refuses empty, shallow, `$HOME`, or `/` targets, and requires the marker file the installer writes
- the checklist is a single offline HTML file: no external scripts, fonts, or images, no `eval`
- your data never leaves the machine; the script only reads the CSV you name

## License

MIT. See [LICENSE](LICENSE).
