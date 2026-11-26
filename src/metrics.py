"""The one place that defines the experiment's metrics: name, aggregation, direction, role.

setup_experiment.py creates them from this table; results.py and rollout.py read the direction and role from it, so a
metric cannot be created "down is good" in Flagsmith and read "up is good" on the results page.
"""
# name -> (aggregation, direction, role, hypothesis expectation in Flagsmith)
TABLE = {
    "first_call_correct": ("occurrence", "up", "primary", "increase"),
    "shipped_false_winner": ("occurrence", "down", "guardrail", "not_increase"),
    "correct_calls": ("count", "up", "secondary", "increase"),
    "seconds_to_decide": ("mean", "down", "secondary", "decrease"),
}
PRIMARY = next(n for n, v in TABLE.items() if v[2] == "primary")
GUARDRAIL = next(n for n, v in TABLE.items() if v[2] == "guardrail")


def down_is_good(name):
    return TABLE[name][1] == "down"
