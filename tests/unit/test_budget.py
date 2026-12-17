from bespoke_schema.budget import Budget


def test_spending_is_tracked_by_category_until_it_runs_out():
    budget = Budget(limit_seconds=10)
    budget.charge("evaluate", 4)
    budget.charge("verify", 1)
    budget.charge("evaluate", 2)
    assert budget.spent == {"evaluate": 6, "verify": 1}
    assert budget.remaining_seconds == 3 and not budget.exhausted

    budget.charge("verify", 50)
    assert budget.remaining_seconds == 0 and budget.exhausted
