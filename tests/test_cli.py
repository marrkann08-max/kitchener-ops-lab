from kitchener_ops import cli


def test_reproduce_runs_every_step_after_what_it_reads():
    order = cli.REPRODUCE_ORDER
    for step, inputs in cli.READS.items():
        for needed in inputs:
            assert order.index(needed) < order.index(step), f"{step} reads {needed}'s output"


def test_reproduce_covers_every_report_command():
    assert {"select", "simulate", "forecast", "risk", "benchmark", "network", "energy", "site"} <= set(cli.REPRODUCE_ORDER)


def test_quick_reproduce_skips_only_the_slow_demand_steps():
    quick = cli.reproduce_steps(quick=True)
    assert set(cli.REPRODUCE_ORDER) - set(quick) == {"select", "simulate", "forecast"}
    assert cli.reproduce_steps() == cli.REPRODUCE_ORDER
