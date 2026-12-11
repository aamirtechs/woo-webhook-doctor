# Good first issues

Seeded issues for new contributors. File each one on GitHub with the
`good first issue` and `help wanted` labels.

## 1. Accept a JSON delivery log export in addition to CSV

Title: Accept a JSON delivery log export in addition to CSV

Description: Some stores export webhook deliveries as JSON, not
CSV. Accept a JSON file (a list of delivery objects, or an object
with a `deliveries` list) with the same fields (webhook_id, topic,
delivery_url, order_id, delivery_date, response_code,
duration_seconds, failure_count, webhook_status) when the input
file ends in `.json`, and produce exactly the same audit as the
CSV path. The CSV behavior must not change.

Difficulty: easy

Acceptance criteria: 

* A JSON sample with the same deliveries as `examples/sample.csv`
  produces the same finding count and the same findings.
* A JSON row with a bad date exits 2 with the webhook id in the
  error, just like the CSV path.
* An empty JSON list produces a report with zero totals.
* A test covers the JSON path and the bad date case.
* The README documents the JSON fields and the `.json` detection.

## 2. Add a --webhook option to audit one webhook only

Title: Add --webhook to audit a single webhook id

Description: A store with dozens of webhooks wants to triage one
noisy webhook without the rest of the report. Add `--webhook
wh_1`, which audits only deliveries for that webhook id. The
summary counts, the health table, and the findings list must all
describe only that webhook, and the idle and missing-order checks
must still apply to it. The default behavior without the flag
must not change.

Difficulty: easy

Acceptance criteria: 

* `--webhook wh_1` on the sample shows only wh_1 deliveries and
  findings.
* `--webhook` with an id that has no rows produces a report with
  zero totals and no findings.
* The JSON output agrees with the text output for the same flag.
* Tests cover the filter, the unknown id, and the unchanged
  default.
* The README documents the new flag.

## 3. Report the slowest deliveries in text output

Title: Add a slowest-deliveries line to text output

Description: The health table shows problem counts, but an
operator wants to see the slowest deliveries at a glance. Add a
"Slowest deliveries" section after the health table listing the
five slowest deliveries (webhook id, order id, duration in
seconds, response code), slowest first, skipping rows with no
duration. When no delivery has a duration, the section is
omitted.

Difficulty: easy

Acceptance criteria: 

* The sample report lists the 45.0 second timeout delivery first.
* The section is omitted for an export with no duration column.
* The JSON output is unchanged.
* Tests cover the ordering, the five-row cap, and the omission.
* The README documents the new section.

## 4. Support separate date and time columns from HPOS exports

Title: Support separate date and time columns from HPOS exports

Description: Some WooCommerce HPOS exports split the delivery
date into separate `Date` and `Time` columns instead of one
datetime column. Accept an optional `Time` column and combine it
with the date column when both are present, so the delivery date
and the idle age are still computed correctly. The
single-column behavior must not change.

Difficulty: medium

Acceptance criteria: 

* An export with separate `Date` and `Time` columns loads with
  the same dates as the combined form.
* A `Time` column with a bad value exits 2 with the webhook id in
  the error.
* An export without a `Time` column behaves exactly as before.
* Tests cover the combined columns and the bad time case.
* The README documents the `Time` column.
