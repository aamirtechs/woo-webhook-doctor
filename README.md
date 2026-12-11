# woo-webhook-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/woo-webhook-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/woo-webhook-doctor/issues)

A zero-dependency Python CLI that audits a WooCommerce webhook
delivery log CSV export for common delivery problems, offline. It
flags webhooks disabled after repeated failures, deliveries
returning 5xx or timing out, deliveries logged as success on a 301
or 302 redirect that never reached the destination, duplicate
deliveries of the same order event, orders with no delivery record,
webhooks with no delivery in N days, and bad data, and prints a
per-webhook health table. It doubles as a CI gate with `--check`.

A webhook that silently stops delivering is usually found weeks
later, when a fulfilment app or CRM has missed dozens of orders.
WooCommerce disables a webhook after repeated failures, logs a 301
as if it delivered, and never tells you an order had no delivery
at all. This tool reads the delivery log, checks every row against
the rules a store owner actually cares about, and prints every
problem in one list.

## Install

Requires Python 3.10 or newer. No dependencies beyond the standard library.

```bash
pip install woo-webhook-doctor
```

Or run it straight from the source checkout:

```bash
python3 woo_webhook_doctor.py examples/sample.csv
```

It also runs as a module:

```bash
python3 -m woo_webhook_doctor examples/sample.csv
```

## Input format

A CSV file with a header row. Column names are matched
case-insensitively, and common WooCommerce export variants are
accepted. Required columns:

| Field | Accepted headers |
| --- | --- |
| Webhook ID | `Webhook ID`, `Webhook Id`, `ID` |
| Topic | `Topic`, `Webhook Topic`, `Event` |
| Delivery URL | `Delivery URL`, `Delivery Url`, `URL`, `Endpoint` |
| Order ID | `Order ID`, `Order Id`, `Order` |
| Delivery date | `Delivery Date`, `Date`, `Delivery Time`, `Delivered At` |
| HTTP response code | `HTTP Response Code`, `Response Code`, `HTTP Code`, `Status Code` |

Optional columns:

| Field | Accepted headers |
| --- | --- |
| Duration seconds | `Duration Seconds`, `Duration`, `Duration (s)`, `Response Time` |
| Failure count | `Failure Count`, `Failures`, `Failure Streak`, `Consecutive Failures` |
| Webhook status | `Webhook Status`, `Status`, `State` |

Dates are ISO `YYYY-MM-DD`, optionally with a time part
(`YYYY-MM-DD HH:MM:SS`). A delivery URL must start with `http://`
or `https://`. Webhook status is one of `active`, `paused`, or
`disabled` (default `active`). An order id cell may be blank for
topics that carry no order, such as `customer.created`; those rows
skip the duplicate and missing-order checks.

The `--orders` file lists the order ids that should have a
delivery: one id per line in a `.txt` file, or a CSV with an
`Order ID` column.

## Checks

| Check | Severity | Rule |
| --- | --- | --- |
| webhook disabled | error | Webhook status is `disabled`, whatever the failure count |
| failure streak | error | Failure count above `--fail-streak` (default 5) |
| delivery 5xx | error | Response code 500-599, except 504 |
| delivery timeout | error | Response code 0 (no response), 408, or 504, or duration of 30 seconds or more |
| redirect logged as success | error | Response code 301 or 302: the payload never reached the destination |
| duplicate delivery | error | Same order id delivered again for the same webhook and topic |
| order with no delivery | error | An order id in `--orders` has no delivery row in the log |
| idle webhook | warning | An `active` webhook whose latest delivery is more than `--idle-days` (default 30) before the reference date |
| bad data | error | Blank or non-http(s) delivery URL, negative duration or failure count, response code outside 0-599, unknown webhook status |

A 504 counts as a timeout, not a 5xx, so it is flagged once. A
webhook with no rows at all in the log cannot be seen in a
delivery log, so the idle check only covers webhooks that appear
in the export.

## Usage

Audit a log (reference date defaults to today):

```bash
python3 woo_webhook_doctor.py examples/sample.csv
```

Pin the reference date so the report is reproducible:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02
```

Check expected orders against the log:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --orders examples/orders.txt
```

Read from stdin (omit the argument, or pass `-`):

```bash
cat examples/sample.csv | python3 woo_webhook_doctor.py - --as-of 2026-12-02
```

Gate a job on it (exit 1 if any error finding exists, else exit 0):

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --check
```

Fail on warnings too:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --check --strict
```

Emit JSON instead of text:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --json
```

Write the report to a file instead of stdout:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --out report.txt
```

Tune the thresholds:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --fail-streak 3
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --idle-days 14
```

## Captured output: the sample audit

The sample file has 10 deliveries across 3 webhooks: one clean
delivery, one 500, one 301 redirect, one timeout (code 0, 45
seconds), a second delivery of order 5001 for the same topic, a
webhook at failure count 6, a disabled webhook at failure count
7, a customer webhook last delivered 48 days before the reference
date, and one delivery to a bad URL. The orders file lists orders
5001 to 5010; 5009 and 5010 have no delivery row.

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --orders examples/orders.txt
```

Captured output:

```
WooCommerce webhook delivery audit: examples/sample.csv
Reference date: 2026-12-02 (fail streak: 5, idle threshold: 30 days)

Deliveries: 10 total across 3 webhook(s)
Topics: customer.created, order.created, order.updated

Findings: 11 (10 errors, 1 warnings)

Webhook health:
Webhook      Topic            Deliveries Problems Last delivery Failures Status    Health
wh_1         order.created             7        5    2026-12-01        2 active    degraded
wh_2         order.updated             2        2    2026-11-26        7 disabled  disabled
wh_3         customer.created          1        0    2026-10-15        0 active    idle

Check                        Errors Warnings
bad data                          1        0
delivery 5xx                      1        0
delivery timeout                  1        0
duplicate delivery                1        0
failure streak                    2        0
idle webhook                      0        1
order with no delivery            2        0
redirect logged as success        1        0
webhook disabled                  1        0

Findings:
[error] webhook wh_1 order 5003: delivery returned HTTP 500
[error] webhook wh_1 order 5004: delivery returned HTTP 301 but was logged as delivered; the payload never reached the destination
[error] webhook wh_1 order 5005: delivery timed out (response code 0)
[error] webhook wh_1 order 5001: order 5001 was already delivered for topic order.created
[error] webhook wh_2 order 5006: failure count 6 is over the 5 streak limit
[error] webhook wh_2 order 5007: webhook is disabled after 7 failure(s); deliveries will not be sent
[error] webhook wh_2 order 5007: failure count 7 is over the 5 streak limit
[error] webhook wh_1 order 5008: delivery url is not a valid http(s) url: 'not-a-url'
[warning] webhook wh_3: webhook has had no delivery in 48 days, over the 30 day idle threshold (last delivery 2026-10-15)
[error] order 5009: order 5009 has no delivery record in the log
[error] order 5010: order 5010 has no delivery record in the log
```

Without `--orders`, the two missing-order findings drop out and
the sample reports 9 findings (8 errors, 1 warning).

## Captured output: --check

The sample has 10 error findings, so the gate fails:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --orders examples/orders.txt --check
```

Captured output (exit code 1, report above plus this last line):

```
CHECK FAILED: 10 error(s), 1 warning(s)
```

The clean sample has no findings, so the gate passes. Its
delivery dates are in January 2027 so the idle check stays clean
at the default reference date of today:

```bash
python3 woo_webhook_doctor.py examples/clean.csv --check
```

Captured output (exit code 0, report above plus this last line):

```
CHECK PASSED: no error findings
```

Note: `--check` fails on errors only. Add `--strict` to fail on
warnings too. A warnings-only export passes `--check` and fails
`--check --strict`.

## Captured output: warnings-only

`examples/warnings-only.csv` has one idle webhook (last delivery
2026-10-01, 62 days before the reference date) and one healthy
recent webhook:

```bash
python3 woo_webhook_doctor.py examples/warnings-only.csv --check
```

Captured output (exit code 0):

```
WooCommerce webhook delivery audit: examples/warnings-only.csv
Reference date: 2026-12-02 (fail streak: 5, idle threshold: 30 days)

Deliveries: 2 total across 2 webhook(s)
Topics: customer.created, order.created

Findings: 1 (0 errors, 1 warnings)

Webhook health:
Webhook      Topic            Deliveries Problems Last delivery Failures Status    Health
wh_9         customer.created          1        0    2026-10-01        0 active    idle
wh_1         order.created             1        0    2026-12-01        0 active    healthy

Check                        Errors Warnings
idle webhook                      0        1

Findings:
[warning] webhook wh_9: webhook has had no delivery in 62 days, over the 30 day idle threshold (last delivery 2026-10-01)
CHECK PASSED: no error findings
```

With `--strict` the same file fails the gate:

```bash
python3 woo_webhook_doctor.py examples/warnings-only.csv --check --strict
```

Captured output (exit code 1, report above plus this last line):

```
CHECK FAILED: 0 error(s), 1 warning(s)
```

## Captured output: --json

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --orders examples/orders.txt --json
```

Captured output:

```
{
  "source": "examples/sample.csv",
  "reference_date": "2026-12-02",
  "fail_streak": 5,
  "idle_days": 30,
  "total_deliveries": 10,
  "webhook_count": 3,
  "error_count": 10,
  "warning_count": 1,
  "webhooks": [
    {
      "webhook_id": "wh_1",
      "topic": "order.created",
      "deliveries": 7,
      "problem_deliveries": 5,
      "last_delivery": "2026-12-01",
      "max_failure_count": 2,
      "status": "active",
      "health": "degraded"
    },
    {
      "webhook_id": "wh_2",
      "topic": "order.updated",
      "deliveries": 2,
      "problem_deliveries": 2,
      "last_delivery": "2026-11-26",
      "max_failure_count": 7,
      "status": "disabled",
      "health": "disabled"
    },
    {
      "webhook_id": "wh_3",
      "topic": "customer.created",
      "deliveries": 1,
      "problem_deliveries": 0,
      "last_delivery": "2026-10-15",
      "max_failure_count": 0,
      "status": "active",
      "health": "idle"
    }
  ],
  "findings": [
    {
      "webhook_id": "wh_1",
      "order_id": "5003",
      "check": "delivery 5xx",
      "severity": "error",
      "message": "delivery returned HTTP 500"
    },
    {
      "webhook_id": "wh_1",
      "order_id": "5004",
      "check": "redirect logged as success",
      "severity": "error",
      "message": "delivery returned HTTP 301 but was logged as delivered; the payload never reached the destination"
    },
    {
      "webhook_id": "wh_1",
      "order_id": "5005",
      "check": "delivery timeout",
      "severity": "error",
      "message": "delivery timed out (response code 0)"
    },
    {
      "webhook_id": "wh_1",
      "order_id": "5001",
      "check": "duplicate delivery",
      "severity": "error",
      "message": "order 5001 was already delivered for topic order.created"
    },
    {
      "webhook_id": "wh_2",
      "order_id": "5006",
      "check": "failure streak",
      "severity": "error",
      "message": "failure count 6 is over the 5 streak limit"
    },
    {
      "webhook_id": "wh_2",
      "order_id": "5007",
      "check": "webhook disabled",
      "severity": "error",
      "message": "webhook is disabled after 7 failure(s); deliveries will not be sent"
    },
    {
      "webhook_id": "wh_2",
      "order_id": "5007",
      "check": "failure streak",
      "severity": "error",
      "message": "failure count 7 is over the 5 streak limit"
    },
    {
      "webhook_id": "wh_1",
      "order_id": "5008",
      "check": "bad data",
      "severity": "error",
      "message": "delivery url is not a valid http(s) url: 'not-a-url'"
    },
    {
      "webhook_id": "wh_3",
      "order_id": "",
      "check": "idle webhook",
      "severity": "warning",
      "message": "webhook has had no delivery in 48 days, over the 30 day idle threshold (last delivery 2026-10-15)"
    },
    {
      "webhook_id": "",
      "order_id": "5009",
      "check": "order with no delivery",
      "severity": "error",
      "message": "order 5009 has no delivery record in the log"
    },
    {
      "webhook_id": "",
      "order_id": "5010",
      "check": "order with no delivery",
      "severity": "error",
      "message": "order 5010 has no delivery record in the log"
    }
  ]
}
```

## Captured output: --fail-streak

Raising the streak limit to 7 clears both failure-streak findings
(counts 6 and 7 are no longer over the limit) but keeps the
disabled-webhook finding:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --orders examples/orders.txt --fail-streak 7
```

Captured output (findings section only):

```
Findings: 9 (8 errors, 1 warnings)
...
[error] webhook wh_2 order 5007: webhook is disabled after 7 failure(s); deliveries will not be sent
...
```

## Captured output: --idle-days

Raising the idle threshold to 60 days clears the idle warning
(48 days is under 60) and wh_3 reports healthy:

```bash
python3 woo_webhook_doctor.py examples/sample.csv --as-of 2026-12-02 --orders examples/orders.txt --idle-days 60
```

Captured output (findings section only):

```
Findings: 10 (10 errors, 0 warnings)
...
```

## Captured output: bad input

`examples/invalid.csv` has a delivery date that is not an ISO date:

```bash
python3 woo_webhook_doctor.py examples/invalid.csv --as-of 2026-12-02
```

Captured output on stderr (exit code 2):

```
error: webhook wh_1 order 5001: delivery_date is not a valid ISO date YYYY-MM-DD: 'not-a-date' (row 2)
```

## Options

| Flag | Meaning |
| --- | --- |
| `input` | CSV file path, or `-` / omitted for stdin |
| `--as-of` | Reference date YYYY-MM-DD (default: today) |
| `--json` | Emit JSON instead of text |
| `--check` | Exit 1 if any error finding exists, else exit 0 |
| `--strict` | With `--check`, also exit 1 on warnings |
| `--out` | Write the report to this file instead of stdout |
| `--orders` | File of expected order ids (.txt one per line, or .csv with an Order ID column) |
| `--fail-streak` | Failure count above this is an error (default: 5) |
| `--idle-days` | Days with no delivery before an active webhook counts as idle (default: 30) |

Exit codes: 0 for a report (or a passed check), 1 for a failed
`--check`, 2 for bad input (missing file, missing required
columns, or a row that fails validation). Bad input errors go to
stderr.

## Edge cases

* The failure-streak boundary is strict: a failure count exactly
  at `--fail-streak` passes, one over fails.
* The idle boundary is strict: a webhook whose latest delivery is
  exactly `--idle-days` old is not idle, one day older is.
* A timeout is a single finding per row: a delivery with code 0
  and a 45 second duration is one timeout, not two, and a 504 is
  a timeout, not a 5xx.
* A duplicate delivery is flagged on the second and later rows,
  not on the first occurrence, and only for the same webhook,
  topic, and order id. The same order under a different topic or
  webhook is not a duplicate.
* The idle check only applies to `active` webhooks. A paused or
  disabled webhook is quiet on purpose.
* A webhook with no rows at all in the log cannot be seen in a
  delivery log, so it is never flagged idle.
* A blank order id is allowed for topics with no order, and those
  rows skip the duplicate and missing-order checks.
* An unparseable date or number is exit 2 for the whole audit,
  while a negative duration, a bad URL, or an unknown status is a
  bad-data error finding on that row.
* A UTF-8 BOM at the start of the file is handled, and blank lines
  are skipped.

## Tests

```bash
python3 -m pytest tests/ -q
python3 -m unittest discover -s tests -v
```

63 tests, all passing: column aliases and missing-column errors,
date and number parsing, BOM and blank-line handling, each of the
nine checks with boundary cases (fail streak exactly at the
threshold passes and one over fails, idle exactly at the threshold
passes and one day over fails, 30.0 second duration times out and
29.9 does not, 504 counts as a timeout not a 5xx, 301/302 flagged
and 307 not, duplicates only for the same webhook plus topic plus
order), the orders file in .txt and .csv form, the sample totals
(10 deliveries, 11 findings with orders, 9 without), the clean
sample, the warnings-only sample, plus CLI tests for text and JSON
output, `--check` pass and fail, `--strict`, `--out`, `--orders`,
`--fail-streak`, `--idle-days`, stdin, module run, and exit code 2
for bad input and bad option values.

## License

MIT. See [LICENSE](LICENSE).
