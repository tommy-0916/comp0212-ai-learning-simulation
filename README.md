# Can a student agent use a rule after AI help ends?

COMP0212 Modeling and Simulation

A student sees two successful card pairs and tries to infer a rule. We compare self-review, general AI feedback and a tutor question. We then test the student on a new pair, once with its own rule visible and once after a random test of recall.

## Run the experiment offline

Use Python 3.10 or later from the project root. The main calculation needs only the Python standard library. It makes no API calls.

```shell
python main.py
```

The program rebuilds 60 workbooks and the prompts for all 1,500 completed DeepSeek calls. It checks each request before using the saved reply. Each workbook starts from a single draft and produces three student trajectories. The marks below are recomputed from the saved responses and the [reviewed assessments](data/reviewed_scores.csv).

| Condition | P3 full | Correct rule | Direct Q3 full | Q3 full after recall | Exam marks |
|---|---:|---:|---:|---:|---:|
| Self-review | 51/60 | 52/60 | 52/60 | 32/60 | 156/240 |
| General AI | 51/60 | 53/60 | 53/60 | 34/60 | 163/240 |
| Tutor hint | 53/60 | 56/60 | 56/60 | 34/60 | 162/240 |

The tutor recorded four more correct rules and two more full-credit exam answers than self-review. Both [paired 95% intervals](archive/formal180/analysis/paired_intervals.csv) include zero. These 180 simulated trajectories come from one model and share 30 numerical families.

The command refreshes the three score tables and clears any previous full-run comparison status under `results/`. Start with `summary.csv` for the totals. Open `memories.csv` to inspect the rule before and after the draw. Use `scores.csv` to compare the two Q3 answers for each workbook and group.

## Follow one student

Start at [simulation.py](simulation.py). In workbook F06-difference, the pairs (8, 28) and (10, 30) both have a difference of 20. The tutor student writes that rule. For the new card 14 it chooses 34 from [22, 34] in the [direct answer](archive/formal180/data/F06-difference/ai_tutor/Q3_written.json).

Each practice unit changes the probability of access using the exact solution of dK/dt = λ(1 − K).

```python
from learning_model import update_knowledge, exam_memory

knowledge = 0.0
for exercise in range(3):
    knowledge = update_knowledge(knowledge, 0.25, 1.0)

# These are the tutor's rules and the rounded draws from F06 and F07.
print(exam_memory("difference 20", 0.6205, knowledge))  # None
print(exam_memory("sum 28", 0.3560, knowledge))         # sum 28
```

Starting at zero and using λ = 0.25 gives 0.2212, 0.3935 and 0.5276. The [shared draw](archive/formal180/data/F06-difference/ai_tutor/run.json) is 0.6205. The [exam reply](archive/formal180/data/F06-difference/ai_tutor/Q3.json) therefore reports that the rule is missing. A successful draw can also retrieve a wrong rule. The code never substitutes the answer key for the student's sentence. Use the example or the sensitivity analysis to try a new rate. The recorded experiment can only return an answer when the rebuilt prompt matches the original one.

| Question | File |
|---|---|
| How are the 30 pairs of workbooks made? | [questions.py](questions.py) and [family inputs](data/families.csv) |
| What does each group see after the shared draft? | [student_agent.py](student_agent.py) and [instructions](data/instructions.json) |
| How does the ODE affect the exam? | [learning_model.py](learning_model.py) |
| How does a prompt select a recorded answer? | [recordings.py](recordings.py) |
| How are the answers scored and counted? | [grading.py](grading.py) and [analysis.py](analysis.py) |
| How were the original responses collected? | [collection script](archive/run_formal180.py) and [request helper](archive/followup_common.py) |

## Interpreting the scores

Q1 and Q2 carry one mark each. Q3 carries one for the choice and one for the calculation. Only Q3 after recall counts towards the four-mark exam. The direct test repeats Q3 with the original written memory. Correct rule formation and direct Q3 success are marked separately.

The [review table](data/reviewed_scores.csv) supplies the two practice marks per task and preserves notes from the full-text review. Five Q3 replies made an explicit choice in the explanation despite an empty answer field. Two more gave valid conditional calculations. Those seven readings include excerpts. The field-only comparison is available as `field_q3` and `field_direct`. New model answers would require a new review.

## Reproduce all report analyses

The full analysis uses NumPy, SciPy, pandas, Matplotlib and httpx. Install the [tested versions](requirements.txt) in a separate environment. The offline scripts do not need credentials. The archived collection scripts can incur charges when used for new requests.

```shell
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python -B -X utf8 run_offline.py
```

- [run_offline.py](run_offline.py) runs the original checks and the simplified analysis. It compares each workbook, rule, response score, recall decision and group total. It writes `results/comparison.json`, `results/comparison.png`, `results/paired_intervals.csv` and `results/ode_grid.csv`. To draw only the new comparison chart, run `python plot_results.py`.
- [Paired intervals](supplementary/intervals.py) resample families within task formats. [Sensitivity analysis](supplementary/sensitivity.py) holds the recorded answers fixed and varies retrieval across 160 settings. The latter uses the zero full-credit rate in the [empty-memory controls](archive/formal180/empty/audit.json).
- The [original project](archive/README.md) retains the full code, response files, assessment history and checksums from commit `e32ca3d`. The original five figures and all 20 checked tables and records remain available under `reproduced/` after the full run.
- The classroom analysis uses separate data. See the [source and replication instructions](archive/formal180/empirical/README.md) for the regression and held-out classes. Student-level records are excluded. The classroom estimates do not identify the simulated retrieval rate.
