import json
import logging
import sys

from livraison_express import __version__
from livraison_express.log_config import JsonFormatter, configure_logging


def test_a_log_line_is_a_single_json_object_with_service_and_version() -> None:
    record = logging.LogRecord("app", logging.INFO, __file__, 1, "hello %s", ("world",), None)

    payload = json.loads(JsonFormatter().format(record))

    assert payload.pop("time")
    assert payload == {
        "service": "livraison-express",
        "version": __version__,
        "level": "INFO",
        "logger": "app",
        "message": "hello world",
    }


def test_extra_fields_are_kept_as_json_fields() -> None:
    record = logging.makeLogRecord({"msg": "requête HTTP", "request_id": "abc", "status": 200})

    payload = json.loads(JsonFormatter().format(record))

    assert (payload["request_id"], payload["status"]) == ("abc", 200)


def test_an_exception_stays_in_the_same_json_object() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord("app", logging.ERROR, __file__, 1, "échec", (), sys.exc_info())

    line = JsonFormatter().format(record)

    assert "\n" not in line
    assert "ValueError: boom" in json.loads(line)["exception"]


def test_configure_logging_sets_the_level_and_the_json_format() -> None:
    configure_logging("WARNING")

    root = logging.getLogger()
    assert root.level == logging.WARNING
    assert isinstance(root.handlers[0].formatter, JsonFormatter)
