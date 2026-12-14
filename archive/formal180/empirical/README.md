# Human classroom benchmark

[Bastani et al. (2025), PNAS 122, e2422633122](https://doi.org/10.1073/pnas.2422633122) report a classroom experiment in high-school mathematics. This folder reproduces the main adjusted practice and unaided-exam estimates from their [replication files at revision 2f63dae](https://github.com/obastani/GenAICanHarmLearning/tree/2f63dae1a01d51453826fe07ef5cf6678e339588/main_regressions). The additional class prediction exercise is our own analysis.

## Reproduction

Run the following from this folder with Python 3.10, NumPy, pandas and SciPy. The tested versions appear in [empirical_audit.json](empirical_audit.json).

```powershell
python -B -X utf8 reproduce_human.py --source "$HOME/Downloads/AI_Learning_Codex_Handoff.zip"
```

The source can also be the authors' unmodified `main_regressions` directory containing `main_analysis.R`, `final_data.csv`, `problem_part2.csv` and `problem_part3.csv`. The script checks each SHA-256 digest before analysis. It runs offline and exports aggregates only. The ZIP additionally supplies the team's transcription of the published table. The script checks it only after fitting. The CSV columns starting with `transcribed_` hold those values separately.

## Classroom results

The 3,255 student-session records contain 943 students in 50 classes. Excluding honours classes leaves 2,899 records. Complete-case analysis uses 2,848 records from 825 students in 44 classes. Each student's observations stay within one class. All session totals agree with the mean of the corresponding item scores to within 1.2 × 10⁻¹⁶. Each practice score averages four or five binary responses. Exam scores average four items allowing partial credit.

Following the original R specification, we fitted separate intention-to-treat OLS models with treatment indicators, previous GPA, and categorical teacher, session, grader and grade effects. Standard errors use a sandwich estimator with score contributions summed within classes, multiplied at the covariance stage by G/(G−1) × (n−1)/(n−p), where G = 44, n = 2,848 and p = 35. The table shows differences from the control arm in **percentage points**. The unadjusted 95% intervals use a t reference with 43 degrees of freedom.

| Outcome | Arm | Estimate | Clustered SE | 95% interval |
|---|---|---:|---:|---:|
| Practice | GPT Base | +13.70 | 3.10 | 7.45 to 19.95 |
| Practice | GPT Tutor | +36.13 | 3.17 | 29.73 to 42.53 |
| Unaided exam | GPT Base | −5.43 | 2.24 | −9.96 to −0.91 |
| Unaided exam | GPT Tutor | −0.43 | 1.34 | −3.13 to 2.27 |

All four estimates and their clustered standard errors agree to three decimals on the 0–1 scale with the supplied transcription. Removing the five class-session pairs flagged in the original R file left 2,805 records and changed each of these four estimates by less than 0.07 percentage points. Including honours classes yielded 3,200 complete records. The GPT Base practice estimate fell to +10.15 points and its exam estimate was −6.39 points. These are sensitivity analyses.

[adjusted.csv](adjusted.csv) gives unrounded estimates on the 0–1 scale, including contrasts between arms and between outcome effects. [descriptive.csv](descriptive.csv) contains unadjusted complete-case averages. The difference between practice and exam effects is a score contrast across different tests and scoring schemes. It cannot isolate how much help was used or how much was forgotten.

## Leave-one-class-out check

Each of 44 folds trained on all records from 43 classes and predicted the remaining class mean. Class and student identifiers never cross the train–test boundary. Both models use prior GPA, categorical school grade and session, and allow practice performance to vary by condition. The exam models either share one intercept or add two treatment indicators. Teacher and grader effects were omitted from this prediction exercise because some teachers appear in just one class and the aim was prediction using background variables. This changes the specification relative to the full-sample treatment-effect analysis.

| Predicted classroom mean | Equal-class RMSE | Equal-class MAE |
|---|---:|---:|
| Practice with treatment indicators | 0.11737 | 0.09113 |
| Unaided exam with a shared intercept | 0.06536 | 0.05340 |
| Unaided exam with arm-specific intercepts | 0.06755 | 0.05615 |

Including treatment indicators improved absolute exam prediction error in 20 of the 44 classes. These are descriptive out-of-fold comparisons within one study. Training sets overlap and the models were considered after the original study had been examined. The small difference does not establish equal learning rates. See [heldout_class.csv](heldout_class.csv) and [predictive_metrics.csv](predictive_metrics.csv).

### Why the classroom scores do not determine the simulator's rate

As an illustration, let Eₘ denote the fitted exam score at the training fold's mean covariate profile in arm m. If score is assumed to equal mastery after a single block, with no forgetting and fixed initial mastery K₀, then the effective dimensionless exposure is

```
rₘ = λₘ T = log[(1 − K₀)/(1 − Eₘ)].
```

The common-intercept model has a common r and the arm-specific model has three values. These are re-expressions of the fitted intercepts. Changing K₀ from 0.20 to 0.15 moves the mean of the 44 GPT Base training-fold values from 0.13535 to 0.19597 in the arm-specific model, with exactly the same predicted exam scores. The offset (Pₘ − Eₘ) − (Pcontrol − Econtrol) in [training_parameters.csv](training_parameters.csv) is the excess practice-score gap for the arm under those assumptions. Both models freely fit the practice scores, so these scores alone cannot identify r.

Previous GPA measures background achievement. A comparable pretest and repeated independent tests after different practice durations would be needed to learn more about how mastery develops. The simulated workbook uses a separate probability of retrieving a written rule. None of the classroom estimates were inserted as retrieval rates or used as observations of language-model students.
