"""A request that fails validation is answered as a problem, field by field."""

from http import HTTPStatus

from tests.core.probes import serve
from tests.problems import problem, read_problem

INVALID = problem(HTTPStatus.UNPROCESSABLE_CONTENT, "The request is not valid.")
WHERE = "loc"
PAGES = "pages"
ERRORS = "errors"
BODY = "body"


def test_an_invalid_body_names_each_field() -> None:
    """Validation answers 422 with where, what and the kind of each failure."""
    response = serve().post(
        "/notes",
        json={"title": 7, PAGES: "many", "extra": 1},
    )

    body = read_problem(response)
    errors = {tuple(found[WHERE]): found for found in body.pop(ERRORS)}
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert body == INVALID
    assert set(errors) == {(BODY, "title"), (BODY, PAGES)}
    assert errors[(BODY, PAGES)]["type"] == "int_parsing"


def test_an_error_keeps_only_what_is_safe() -> None:
    """The input and the context of an error are not echoed back."""
    response = serve().post("/notes", json={"title": "x", PAGES: "many"})

    found = read_problem(response)[ERRORS][0]
    assert set(found) == {WHERE, "msg", "type"}


def test_an_invalid_path_parameter_is_located() -> None:
    """The place of the value says it was the path, not the body."""
    errors = read_problem(serve().get("/things/abc"))[ERRORS]

    assert [found[WHERE] for found in errors] == [["path", "thing_id"]]


def test_an_unreadable_body_is_a_problem() -> None:
    """A body that is no JSON gets the same shape as a wrong field."""
    response = serve().post(
        "/notes",
        content=b"{not json",
        headers={"Content-Type": "application/json"},
    )

    body = read_problem(response)
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert body[ERRORS][0][WHERE][0] == BODY
