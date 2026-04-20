from pipeline.batch import build_full_run_jobs


def test_batch_jobs_are_deterministic() -> None:
    first = build_full_run_jobs(base_seed=20260321, per_run=3)
    second = build_full_run_jobs(base_seed=20260321, per_run=3)
    assert [job.config.seed for job in first] == [job.config.seed for job in second]
    assert [job.config.battle.algorithms for job in first] == [job.config.battle.algorithms for job in second]
