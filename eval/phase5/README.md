# Phase 5 evaluation record

The evaluator authored and sealed 200 independent primary threads and a separate 40-thread reserve. Trackaroo's own hidden set is separate. The primary labels were opened after the original rules-only measurement was sealed. The corrected primary results record behavior on exposed cases.

The baseline is `96dae793f100031f9267fc6157a93513b79cffec`. The baseline and audited release manifests record the exact runtime and build inputs. The verified primary archive SHA-256 is `1cd95b3caf0da2296a6227f1b9ff7f217a5dc08d284ba0153fdd9565373caaec`.

## Reproduction

Use the checkout's locked Python dependencies. Choose a fresh private directory and provide the benchmark archive and its independently supplied hash.

```sh
lab="$(mktemp -d /tmp/bayline-phase5-replay.XXXXXXXX)"
uv run --locked python eval/phase5/freeze.py --out "$lab/frozen"
uv run --locked python eval/phase5/verify_package.py \
  --archive /path/to/primary-200.tar.gz --sha256 "$primary_seal" --split primary \
  --candidate "$lab/frozen/source" --out "$lab/package" > "$lab/validation.log"

uv run --locked python eval/phase5/run_batch.py \
  "$lab/frozen/source" "$lab/package/primary/threads" "$lab/package/primary/labels" \
  "$lab/primary" --manifest "$lab/frozen/runtime.sha256" --dataset-sha256 "$primary_seal"

uv run --locked python -m eval.phase5.score_actions \
  --run "$lab/primary" --split "$lab/package/primary" \
  --details "$lab/primary-cases.json" > "$lab/primary-actions.json"

(cd "$lab/primary" && sha256sum -c complete.sha256)
```

The batch runner executes the original runner and scorer. It creates private loopback services on OS-selected ports and uses sequential lexicographic input order. Its default is rules-only and fault-free. Add `--faults --seed 42` for the assignment's delay and failure configuration. Add `--provider-env /path/to/authorized.env` only for synthetic inputs authorized for Groq processing. The env file is read for `LLM_API_KEY`. The runner records driver and service configuration without the credential.

Each completed run contains exact inputs, official response records, the mock ticket list, runtime configuration, metadata-only tool and model telemetry, and checksums. The audited runs also include the final mock slot and idempotency tables. The official field score adjusts for abstention. The strict score compares the eleven official field projections literally across all threads, including exact plate strings, and scores failures as zero. Booking accuracy scores returned status and slot ID. Operational recall scores the actual slot write. The sales evidence screen distinguishes direct verbatim evidence from overlap with an oracle's supporting quote.

## Records

- [Stage B release review](../PHASE5_STAGE_B.md)
- [Phase 5 release validation](../PHASE5_RELEASE_VALIDATION.md)
- [Anti-overfitting audit](ANTI_OVERFITTING.md)
- [Run index](results.json)
- [Original blind baseline](primary_blind_metrics.json)
- [Corrected exposed regression](primary_regression_metrics.json)
- [Operational scoring](action_metrics.json)
- [Failure analysis](failure_analysis.json)
- [Verification ledger](verification.json)

The raw lab is `/tmp/bayline-phase5.xuT0Ayl0`. Keep its sealed packages, case-level results and provider logs private. The original rules-only run is `primary-baseline`. The full baseline Groq fault comparison is `primary-hybrid-faults`. The audited rules-only run is `primary-regression-audited`. The intermediate runs are preserved in separate directories. The reserve data and final release gate are pending the handoff.
