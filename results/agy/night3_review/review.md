**VERDICT:** CONCERNS  

| Severity | File / Entry | Finding | Suggested Fix |
|----------|--------------|---------|----------------|
| Medium | `scripts/training/r15/recovery_host.sh` (DEFER_T handling) | Deferring 7 never‑verified templates removes an entire failure class from the correction set, biasing both data collection and later FB1 fine‑tuning. | Log the defer decision, but also schedule a *forced* run of a small sample of those templates (e.g., 1‑2 attempts) to keep the model exposed to the hardest cases. |
| Medium | `scripts/training/r15/recovery_host.sh` (MODES_ODD) | Splitting mode order across emulators changes the proportion of false‑“done” vs real‑mistake vs injected‑detour jobs per host, potentially skewing verification rates and the distribution of training data. | Run a short calibration to equalise the total number of each mode across all hosts, or record the per‑mode counts and weight them when aggregating corrections. |
| Low | `scripts/training/r15/recovery_host.sh` (sharding) | Shard offsets are computed as `sh=$((OFF + i))` where `OFF` is the user‑supplied offset. If multiple hosts share the same `OFF`, shards may overlap, causing duplicate processing or missed jobs. | Validate that `OFF` is unique per host (e.g., pass `OFFSET=$((i*100))` automatically) or compute shard start from host index only. |
| Low | `scripts/training/r15/recovery_host.sh` (quoting) | `$DEFER_T` is expanded unquoted in the second loop, so a list containing spaces would be split incorrectly. | Quote the variable: `--skip_templates "$DEFER_T"` and `--templates "$DEFER_T"` . |
| Low | `scripts/training/r15/night3_launch.sh` (AWS CLI) | The script assumes AWS credentials are present; failure to authorize the security‑group rule will abort the launch without a clear error message. | Capture the exit code, emit a concise log line, and abort only after a retry or explicit user prompt. |
| Low | `scripts/training/r15/colab_teacher.sh` (CB binary) | No verification that `$CB` (the colab helper) exists or is executable; the script will fail silently on a fresh environment. | Add `command -v "$CB" >/dev/null || { echo "colab helper not found"; exit 1; }`. |
| Low | `eval/pool/run_recovery.py` (template filtering) | The order of `if a.templates` and `if a.skip_templates` is correct, but the second filter is applied after the first; if both arguments are given, the effective set is `templates ∩ ¬skip_templates`. This is intended, but the UI may mis‑lead users into thinking `--skip_templates` overwrites `--templates`. | Document the precedence clearly, or enforce mutual exclusivity in argument parsing. |
| Low | `scripts/training/r15/vm_teacher.sh` (model conversion) | The mmproj file is generated but not validated before the server start; a corrupted mmproj could cause silent inference errors. | Verify file size / checksum before launching `llama-server`. |
| Low | FB1 evaluation rule (false “done” criterion) | The rule mentions “false ‘done’ not higher” but the reported metric is a *percentage* of verified false‑“done” jobs; it is unclear whether the comparison is per‑set or aggregated, which could lead to subtle mis‑application. | Clarify the metric (e.g., “false‑done rate must not increase by > 2 pp”) and log both absolute counts and percentages for each set. |

---

### Answers to the four questions  

1. **Bias from the mid‑night changes**  
   *Deferring the 7 never‑verified templates* removes the hardest correction cases from the data that FB1 sees, effectively **inflating** its apparent performance on the remaining templates. Even though the sample size is tiny (0 / ≥5 attempts), the omission creates a systematic blind spot that could surface later on similar tasks.  
   *Splitting the mode order* changes the relative exposure of each emulator to false‑“done” vs real‑mistake vs injected‑detour jobs. Because verification rates differ dramatically (≈19 % vs 62–70 %), the overall correction distribution becomes **non‑uniform** across hosts, potentially biasing the aggregated training data. The deferral rule is **not sound** without at least a minimal probe of those templates; a small random sample would be safer.

2. **Correctness bugs in the changed code**  
   *Shell quoting*: `$DEFER_T` is unquoted, risking word‑splitting if the list contains spaces.  
   *Sharding overlap*: `sh=$((OFF + i))` can collide if `OFF` is reused, leading to duplicate or missed shards.  
   *Restart handling*: `STOP="pkill -f 'run_recovery[.]py'` kills the workers but leaves partially written `.json` files untouched, which may cause jobs to be retried unnecessarily.  
   *Tunnel/port setup*: `colab_teacher.sh` assumes the AWS CLI is authorised and that the colab helper binary exists; failures abort silently. Adding explicit checks and clearer error logs would prevent hidden failures.

3. **Soundness of the FB1 comparison rule**  
   The paired evaluation (same hardware, same inference settings) is good practice, and blinding the judge removes obvious bias. However:  
   *Undecided cases* (3 / 30 for FB1) are counted as failures in the summary, which can unfairly penalise FB1 if those are truly ambiguous. A more transparent approach is to report them separately or treat them as “unknown” and compute confidence intervals.  
   *False‑“done” criterion* is applied as a raw count difference; because the verification rate for false‑“done” is low (≈19 % vs 62 % for real mistakes), small absolute differences can flip the rule. Normalising by the number of false‑“done” jobs per set would make the rule more robust.  
   *Before reading the F‑Droid results*, I would: (a) expose the raw per‑set differences, (b) perform a binomial test to see if the observed win/loss margin is statistically significant, and (c) double‑check that the “false‑done not higher” metric is computed consistently for both models.

4. **Single next experiment to improve generalization**  
   **Run a controlled FB2 fine‑tune** that adds **all verified corrections** (including the 7 deferred templates, sampled minimally as suggested) **plus a balanced set of false‑“done” episodes** (e.g., 200 randomly selected false‑“done” jobs with their outcomes).  
   *Why*: This directly enriches the correction dataset with the hardest cases that were previously omitted, and it also teaches the model to recognise and avoid the prevalent false‑“done” failure mode, which dominates the error budget. The experiment isolates the effect of expanding the correction signal without altering other training hyper‑parameters, making it easy to attribute any downstream performance change.  

---
