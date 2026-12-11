# PSA acquisition pilot

The pilot targets 50 distinct English Pokémon cards with two official PSA
scans per certificate. The checked-in candidate list has 100 unique
certificates, 20 per grade from PSA 6 through 10. Its entries are leads for
verification. Use the [v1 manifest contract](card-data-schema.md) for handoff
to preprocessing and evaluation.

See the [reproduction guide](../reproduction.md) for the two dataset snapshots
and the commands used after acquisition.

## Collect through the PSA API

Set `PSA_API_TOKEN` in the local `.env` after enabling Public API access on
the PSA account. The collector uses `GetByCertNumber` for metadata and
`GetImagesByCertNumber` for official side-labelled scans. Credentialed
requests go to the PSA API. Image requests run without the bearer token.
[PSA Public API documentation](https://www.psacard.com/publicapi/documentation)

From the repository root, after installing the project, run a three-pair
smoke test. For a small first batch, supply a `--csv` file with a
`cert_number` header and a few candidates spanning grades. Without
`--csv`, the command uses the checked-in list and visits one candidate per
grade in each round. Optional `grade`, `set_name`, and `card_number`
columns are expected PSA metadata and differences are sent to review.

```sh
uv run --no-sync python scripts/collect_psa_pilot.py collect \
  --csv path/to/smoke-candidates.csv --target 3
```

For certificates awaiting identity review, the command writes
`identity-review.csv` in the pilot directory with the verified metadata and
blank v1 identity fields. Copy it to a separate file, then fill
`printed_identity_id`, `set_code`, `card_number`, `language`, `variant_code`,
and `artwork_group_id` for each reviewed certificate. Use `en` for verified
English cards and apply the shared artwork rules. Rerun with the same
`--csv` and `--identities path/to/reviewed-identities.csv`. The checkpoint
reuses the metadata already fetched. A reviewed CSV can also be supplied
on the first invocation.

Inspect both sides against the PSA certificate page for each smoke-test card.
Check the card and print variant, slab certificate and grade where visible,
and front/back orientation. Save the run report and rerun the same command.
Expect the same manifest and checksums, zero PSA requests, and zero new
image writes. Then run against the full candidate list with `--target 50`
using the same data directory. Review additional identities as needed.

### Pacing and resume

- Requests start at least one second apart by default. Set `--interval`
  to adjust the delay. Transient failures get at most three attempts with
  backoff. Denial or quota responses stop the run and preserve progress.
- `--request-budget` defaults to 100 PSA API attempts per rolling 24 hours
  in this checkpoint for this token. Retries count. Downloads from PSA's
  image host use the pacing interval. Confirm your account's allowance and
  reduce the budget for API use outside this pilot. Fifty pairs can take
  100 API calls before retries and rejected candidates.
- Rerun the same command after the budget resets or access is restored.
  Verified checkpointed images are reused after a checksum check. Missing
  or changed output files are repaired one side at a time. Reviewed identity
  rows can resume immediately. Use `--retry-quarantined` to revisit other
  rejected certificates after correcting the cause.

Exit status `0` means the target was reached. Status `2` means usable
output was published below target because of quota, eligibility, or source
availability. Status `1` indicates a run error such as a missing credential
or authorization failure. The checkpoint and report identify the stop reason.

## Import a verified bundle

If API access is unavailable, use official scan files and metadata already
obtained from PSA. Put the bundle CSV and images in one folder. The required
columns are `cert_number`, `grade`, `source_url`, `retrieved_at`,
`front_path`, `back_path`, and the six reviewed identity fields above. Paths
are relative to the bundle CSV's directory. Use the PSA provenance URL and
an ISO 8601 retrieval timestamp with a timezone. Optionally include
`front_url` and `back_url` when available. The checkpoint retains a provenance
URL for each side and drops query parameters and fragments.

```sh
uv run --no-sync python scripts/collect_psa_pilot.py import \
  --bundle path/to/bundle.csv --target 50
```

The importer works offline and applies the same image and identity checks.
After completing a missing side, rerun against the same bundle. For a new
collection with replacement images, use a separate data directory to keep
the verified checkpoint intact.

## Outputs and pilot evidence

Use `--data-dir` on either subcommand to place the entire pilot on a shared
or local data volume. The v1 manifest is `manifests/psa_pilot.v1.jsonl` under
that root. Images, `checkpoint.sqlite3`, `identity-review.csv`, and
`report.json` are under `raw/psa_scans/pilot/`, which Git ignores in the
default data directory. To hand off a pilot, copy the manifest and scan
directory to the same relative locations under the recipient's data root.
Supply the SQLite checkpoint to teammates who are resuming acquisition.

The manifest is validated before publication. Only complete pairs are
published. The checkpoint and report track rejected certificates and their
reasons. The report gives usable pairs, exact-grade and class histograms,
unique printed identities, PSA requests, elapsed time, and measured new
pairs per minute for that invocation. Save a copy of the acquisition report
before a no-op rerun if you need both throughput and resume evidence.

The first training pilot used 82 cards. The checked-in manifest describes the
expanded 165-card dataset. This page retains the original acquisition protocol
and its initial target of 50 pairs. Automated tests use synthetic images and
recorded response fixtures.
