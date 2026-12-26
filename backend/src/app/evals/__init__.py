"""The evaluation runner: reads docs/evaluations/cases.md and runs each case's check.

Without `--step` there are no model calls: only the schema part of the WIDGET cases runs, bar a case
code can check alone. With `--step` the built cases run on the real models, which spends money.
`runner.py` says what each result means.
"""
