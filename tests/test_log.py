import logging

from src.log import ROOT_NAME, get_logger


def _own_handlers():
    return [h for h in logging.getLogger(ROOT_NAME).handlers if getattr(h, "_phishshift", False)]


def test_single_handler_and_child_names():
    a = get_logger("alpha")
    get_logger("alpha")
    get_logger("beta")
    assert a.name == f"{ROOT_NAME}.alpha"
    assert len(_own_handlers()) == 1


def test_messages_propagate(caplog):
    with caplog.at_level(logging.INFO, logger=ROOT_NAME):
        get_logger("gamma").info("rows in=%d dropped=%d", 10, 2)
    assert "rows in=10 dropped=2" in caplog.text
