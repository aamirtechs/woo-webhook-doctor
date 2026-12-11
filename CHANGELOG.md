# Changelog

## 1.0.0 - 2026-12-02

Initial release.

* Reads a WooCommerce webhook delivery log CSV export (header row,
  common column-name variants accepted) with webhook id, topic,
  delivery url, order id, delivery date, and HTTP response code,
  plus optional duration seconds, failure count, and webhook
  status.
* Nine checks: webhooks disabled after repeated failures, failure
  counts over the streak limit, deliveries returning 5xx, delivery
  timeouts (no response, 408/504, or 30 seconds or more),
  deliveries logged as success on a 301 or 302 redirect,
  duplicate deliveries of the same order event, orders with no
  delivery record (with --orders), webhooks with no delivery in N
  days, and bad data (bad delivery urls, negative durations or
  failure counts, out-of-range response codes, unknown statuses).
* Per-webhook health table in text output and a webhooks list in
  JSON output (deliveries, problem deliveries, last delivery, max
  failure count, status, health).
* Text and `--json` output, `--check` CI gate (exit 1 on any error
  finding, `--strict` also fails on warnings), `--out` report
  file, `--orders` expected-orders file, `--as-of`, `--fail-streak`
  (default 5), and `--idle-days` (default 30), and file or stdin
  input.
* Clear exit 2 errors on stderr for missing files, missing
  required columns, and rows that fail validation.
* Zero dependencies, Python 3.10 or newer.
