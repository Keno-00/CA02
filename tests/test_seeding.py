from utils.seeding import build_rng, derive_seed


def test_derive_seed_is_deterministic() -> None:
    assert derive_seed(42, "dataset") == derive_seed(42, "dataset")


def test_build_rng_is_deterministic() -> None:
    first = build_rng(42, "dataset").randint(1, 100)
    second = build_rng(42, "dataset").randint(1, 100)
    assert first == second
