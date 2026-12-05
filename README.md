# art50-marking-check

Check synthetic AI-content marking plans offline against yes-or-no measures in the voluntary EU Article 50 Code of Practice.

[![Checks](https://github.com/bde-labs/art50-marking-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/art50-marking-check/actions/workflows/checks.yml) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.11+, zero dependencies):

```sh
# Run without installing. Pass a local plan JSON file and --today YYYY-MM-DD.
uvx --from git+https://github.com/bde-labs/art50-marking-check art50-marking-check path/to/plan.json --today 2026-12-01

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/art50-marking-check
art50-marking-check path/to/plan.json --today 2026-12-01

# Or clone the repository and run the module on the bundled samples
git clone https://github.com/bde-labs/art50-marking-check.git && cd art50-marking-check
python3 -B -m art50_marking_check samples/clean-image.json --today 2026-12-01
python3 -B -m art50_marking_check.cli --today=2026-12-01 samples/text-200.json
bash check
```

Example output for `samples/clean-image.json --today 2026-12-01`:

```text
marking-due $.system.placed_on_market: [info] marking-due 2026-12-02 (1 days from --today)
```

## Scope and non-goals

This offline tool checks synthetic plans against yes-or-no measures in a voluntary EU Code of Practice. The EU Code defines no file format. This JSON layout was invented for this project. Use synthetic data only.

This is not legal advice or a conformity test. It does not test a watermark or detector. It does not judge robustness or reliability; the Code gives no numeric thresholds. A clean result does not show that two layers agree with each other. The December 2, 2026 and February 2, 2027 dates are the Code's and Regulation (EU) 2026/1744's dates. They are not a compliance finding.

## Input schema and exit codes

The date is required. Exit 0 means no errors, even if there are warnings or informational findings. Exit 1 means one or more errors. Exit 2 means invalid arguments, input, or file access.

The root object has exactly `system`, `outputs`, `detection`, and `interop`. All keys are required; extra keys are rejected.

- `system`: `id` is an ASCII identifier of up to 64 characters; `placed_on_market` is a date in YYYY-MM-DD format; `monthly_eu_users` is a non-negative integer or null; `closed_product` is a boolean.
- `outputs`: a non-empty array of objects with `kind` (image, audio, video, or text), `text_form` (free-form or container for text, otherwise null), `typical_tokens` (non-negative integer for free-form text, integer or null for container text, otherwise null), `layers` (unique values from signed-metadata, watermark, fingerprint, logging), and `metadata` (boolean `signed`, `timestamped`, and `time_available`).
- `detection`: `offered_as` and `result_fields` are arrays of unique ASCII tokens; `covers` is a unique array of layer names; `free` and `result_signed` are booleans. Detection channels should be specification, software, or api. Required result fields are content_hash, detector_id, and timestamp.
- `interop`: `option` is null, api, signpost, consortium, or other; `date` is null or a YYYY-MM-DD date.

Findings have an ID, JSON path, level, and detail. The IDs are: `very-short-text`, `boundary-200`, `layers-insufficient`, `layers-missing`, `metadata-unsigned`, `metadata-untimestamped`, `detection-offered-as`, `detection-uncovered`, `detection-result-unsigned`, `detection-result-fields`, `fee-conditional`, `fee-not-allowed`, `marking-due`, `interop-missing`, and `interop-late`.

## Contributing

Bug reports and synthetic fixtures are welcome. Open an [issue](https://github.com/bde-labs/art50-marking-check/issues) or start a [discussion](https://github.com/bde-labs/art50-marking-check/discussions). Run `bash check` from the repository root to verify all tests offline.
