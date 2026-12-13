# Can a student agent use a rule after AI help ends?

COMP0212 Modeling and Simulation · Term project

The student sees two successful card pairs, revises its answer and writes a rule. We then ask it to solve a new problem twice. One test makes the written rule available. The other uses an ordinary differential equation (ODE) to determine the probability of retrieving it.

## Main results

Each of 60 workbooks starts from one shared draft and branches into three simulated conditions. The reference results come from 180 DeepSeek trajectories across 30 matched numerical families.

| Condition | P3 full | Correct written rule | Direct Q3 full | Q3 full after draw | Exam marks |
|---|---:|---:|---:|---:|---:|
| Self-review | 51/60 | 52/60 | 52/60 | 32/60 | 156/240 |
| General AI | 51/60 | 53/60 | 53/60 | 34/60 | 163/240 |
| Tutor hint | 53/60 | 56/60 | 56/60 | 34/60 | 162/240 |

The tutor condition recorded four more correct rules than self-review. After the retrieval draw this difference fell to two full-credit answers. The [paired 95% intervals](formal180/analysis/paired_intervals.csv) include zero for both contrasts. These are simulated outcomes from a single model. The [classroom reanalysis](formal180/empirical/README.md) uses a separate dataset.

![Paired differences in written-rule accuracy and Q3 scores after the memory draw](formal180/figures/paired.png)

## Reproduce the results offline

Clone this repository or extract the GitHub ZIP into a writable directory. Run the following from the project root in a fresh Python environment. The original run used Python 3.10.8. Installing the packages requires access to a package index or a local wheel archive. The analysis itself runs offline without a model API key.

~~~shell
python -m pip install -r requirements.txt
python -B -X utf8 run_offline.py
~~~

The offline command verifies the SHA-256 manifest, runs the unit tests, reconstructs the formal requests and scores, checks the empty-memory controls, recomputes the paired analysis and ODE replay, regenerates the five figures and checks the earlier feedback experiment and pilot. It processes temporary copies and places fresh results under `reproduced/`. See `reproduced/checks.json` for the checks that passed. An offline run requires no API key. The historical collection scripts are included for inspection. Invoking collection scripts directly can incur charges when an account is configured.

## Inspect a single workbook

In [F06, fixed difference](formal180/data/F06-difference), the pairs (8, 28) and (10, 30) share a gap of 20. For the new card 14, the correct partner is 34. Compare the [shared draft](formal180/data/F06-difference/shared/P2-draft.json), [tutor branch memory](formal180/data/F06-difference/ai_tutor/run.json), [direct answer](formal180/data/F06-difference/ai_tutor/Q3_written.json) and [exam answer after the draw](formal180/data/F06-difference/ai_tutor/Q3.json). The draw of 0.6205 exceeds the access probability of 0.5276, so the final exam omitted the rule.

Other figures cover the [experimental design](formal180/figures/design.png), [classroom estimates](formal180/figures/classroom.png), [differences between workbooks](formal180/figures/cases.png) and [sensitivity to recall](formal180/figures/replay.png).

## Files and evidence

| File or directory | Contents |
|---|---|
| [formal180/protocol.json](formal180/protocol.json) | The 60 workbooks, three arms, fixed prompts, numerical keys, seeds and ODE settings |
| [formal180/criteria.md](formal180/criteria.md) | Original scoring and analysis plan, with the [earlier rubric](rules36/rubric.md) and [pilot criteria](followup/pilot/criteria.md) |
| [formal180/data](formal180/data) | One shared P1 and P2 draft per book, branch-specific responses, written and frozen rules, response IDs and token counts |
| [formal180/audit.json](formal180/audit.json) | Input isolation, gate and request checks, format deviations and archived retries |
| [formal180/grades.json](formal180/grades.json) | Full scoring record with annotations, indexed by workbook and arm |
| [formal180/analysis/counts.csv](formal180/analysis/counts.csv) | Counts by arm, difficulty, rule type, initial attempt and sensitivity subset |
| [formal180/analysis/paired_intervals.csv](formal180/analysis/paired_intervals.csv) | Matched contrasts, stratified family bootstrap intervals and an exploratory sign-flip check |
| [formal180/replay/baseline.json](formal180/replay/baseline.json) | Observed Q3 results and conditional expectations for the main setting |
| [formal180/replay/ode-grid.csv](formal180/replay/ode-grid.csv) | The 160 replay scenarios, each evaluated with 100,000 simulated batches |
| [formal180/empty](formal180/empty) | One extra empty-memory control per distinct family prompt |
| [formal180/empirical](formal180/empirical/README.md) | Classroom reanalysis script, aggregate data, model assumptions, references and separate reproduction instructions |
| [followup](followup) | The earlier 72-call feedback ablation and 300-call diagnostic pilot |
| [historical_notes.md](historical_notes.md) | Development history of the early tasks, separately archived from the formal sample |

## Scoring and assumptions

Each numerical family includes a fixed-sum and a fixed-difference workbook. Its six trajectories share one random draw. The paired bootstrap resamples entire families within task formats.

Q1 and Q2 carry one point each. Q3 awards one point for the correct unique choice and one for its verification or a valid conditional argument when information is missing. The direct Q3 condition gives the student's own written rule to an independent examination call. It is excluded from the four-mark exam. The main score uses the final unambiguous commitment in the full response. Field-only columns record a stricter check of the structured answer.

The retrieval probability is K(t) = 1 − (1 − K₀) exp(−λt). The baseline assumes K₀ = 0, λ = 0.25 per practice unit and t = 3. The same threshold was applied to every arm. Nineteen of 30 families passed the draw. The replay varies retrieval while holding the saved answers fixed. Its intervals describe the variation due to repeated draws, whereas the paired analysis varies the sampled families.

### Evidence and limits

- The archive contains 1,500 completed formal responses. Two earlier attempts hit the length limit. Both are preserved in `formal180/truncated/` and checked against the corresponding completed requests. The 30 empty-memory controls and 923 earlier responses are separate from the formal sample.
- The grading files reconstruct full-text decisions for this particular archive. Some decisions rely on reviewed annotations and exceptions in the scoring scripts. Applying them to a fresh generation would require a new review. The audit reports replies with trailing text, additional fields or repeated keys.
- The main offline run uses the supplied classroom aggregates for the classroom figure. Student-level files are excluded. For an independent replication, obtain the authors' [four pinned source files](https://github.com/obastani/GenAICanHarmLearning/tree/2f63dae1a01d51453826fe07ef5cf6678e339588/main_regressions) separately, then use the command below. Choose the directory containing `main_analysis.R`, `final_data.csv`, `problem_part2.csv` and `problem_part3.csv`.

```text
python -B -X utf8 formal180/empirical/reproduce_human.py --source /path/to/main_regressions --out reproduced/empirical
```

See [Bastani et al. (2025)](https://doi.org/10.1073/pnas.2422633122) and the [classroom analysis notes](formal180/empirical/README.md) for the separate human-data interpretation. The model's retrieval rate is a scenario parameter. Human scores and simulated scores use different tasks, scoring scales and populations.

The offline runner handles platform-specific path separators from the original Windows pilot in a temporary copy. In this package the old 36-trajectory ODE sweep points to the bundled `historical_results.py` helper and writes to a local `historical_sweep/` directory. This historical replay is separate from the 180-trajectory analysis. Chinese assessment notes are preserved in their original language.
