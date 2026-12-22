"""Option values that start with a minus (a southern site, a clock that runs ahead) work with a space and with "="."""
import pytest

from astro_id import cli
from astro_id.batch import solve_args
from astro_id.vocab import join_minus


def parse(*argv):
    return cli.build_parser().parse_args(join_minus(list(argv)))


COMMANDS = {"solve": ["solve", "a.jpg"], "session": ["session", "a.jpg"], "label": ["label", "a.jpg"],
            "facet sync": ["facet", "sync"]}


@pytest.mark.parametrize("cmd", COMMANDS)
@pytest.mark.parametrize("opt, value", [("--site", "-33.8,151"), ("--site", "-.5,10,-3"), ("--offset", "-1h")])
def test_minus_value_in_both_forms(cmd, opt, value):
    for form in ([opt, value], [f"{opt}={value}"]):
        args = parse(*COMMANDS[cmd], *form, "--no-fallback")
        assert getattr(args, opt[2:]) == value
        assert args.no_fallback is True      # a real option after it is still an option


def test_moon_site_and_north_angle():
    args = parse("moon", "a.jpg", "--site", "-33.8,151", "--north-angle", "-12.5", "--mirror")
    assert (args.site, args.north_angle, args.mirror) == ("-33.8,151", -12.5, True)


def test_solve_args_and_hints():
    args = solve_args(["solve", "a.jpg", "--hint-site", "-33.8,151", "--hint-time", "-1", "--offset", "-1h", "--json"])
    assert (args.hint_site, args.hint_time, args.offset, args.json) == ("-33.8,151", "-1", "-1h", True)


@pytest.mark.parametrize("argv", [
    ["solve", "a.jpg", "--site", "--json"], ["solve", "a.jpg", "--offset", "-v"],     # a missing value stays an error
])
def test_an_option_is_never_taken_for_a_value(argv):
    assert join_minus(argv) == argv
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(join_minus(argv))


def test_other_words_are_left_alone():
    argv = ["session", "--site=1,2", "-5.jpg", "--", "--site", "-5.jpg"]
    assert join_minus(argv) == argv


def test_main_joins_and_keeps_argv_as_typed(monkeypatch):
    seen = []
    monkeypatch.setattr(cli, "cmd_solve", lambda args: seen.append(args) or 0)
    argv = ["solve", "a.jpg", "--site", "-33.8,151"]
    assert cli.main(argv) == 0
    assert seen[0].site == "-33.8,151" and seen[0].argv == argv
