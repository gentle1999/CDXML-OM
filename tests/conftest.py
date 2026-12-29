"""Opt in to replaying every object and rendering combination."""


def pytest_addoption(parser):
    parser.addoption(
        "--exhaustive",
        action="store_true",
        help="Replay every edit, movement distance and SVG frame/size combination",
    )


def pytest_configure(config):
    # A bare --exhaustive must not silently run only the fast testpaths.
    if config.args_source == config.ArgsSource.TESTPATHS and config.getoption("--exhaustive"):
        config.args[:] = ["tests"]
