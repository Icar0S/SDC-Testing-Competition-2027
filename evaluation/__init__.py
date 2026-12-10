"""Local evaluation harness (not shipped with the tool).

* ``dataset``          - load SensoDat from MongoDB or from a local cache file
* ``ground_truth``     - the official OOB label of an executed test
* ``metrics``          - our proxy metrics, a summary table and a per-test CSV
* ``run_local``        - evaluate a strategy in-process with cross-validation
* ``run_grpc``         - evaluate the running tool over gRPC, like the evaluator
* ``official_report``  - summarise the output of the official evaluator

Run any of them with ``uv run python -m evaluation.<module> --help``.
"""
