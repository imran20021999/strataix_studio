"""The flow format: one linear path, known placeholders and earlier references only."""

from uuid import uuid4

import pytest
from flow_helpers import add_node, agent_node, flow

from app.engine.templates import render
from app.errors import ApiError
from app.services.flow_versions import parse_flow

SAVED = str(uuid4())


def valid() -> dict:
    return flow(
        agent_node("draft", agent_id=SAVED, prompt="Sort {{input}}"),
        add_node("sum", SAVED, a="{{nodes.draft}}", b=1),
        output="{{ nodes.sum }}",
    )


def test_a_linear_flow_is_accepted_in_path_order():
    document = valid()
    document["nodes"].reverse()

    parsed = parse_flow(document)

    assert [node.id for node in parsed.ordered()] == ["start", "draft", "sum", "end"]


def _drop_input(document):
    del document["nodes"][0]


def _two_outputs(document):
    document["nodes"].append({"id": "end2", "type": "output", "config": {"value": "x"}})


def _duplicate_id(document):
    document["nodes"][1]["id"] = "start"


def _branch(document):
    document["edges"][1] = ["start", "sum"]


def _loop(document):
    document["edges"][2] = ["sum", "draft"]


def _missing_edge(document):
    del document["edges"][0]


def _unknown_node_in_edge(document):
    document["edges"][0] = ["start", "ghost"]


def _wrong_order(document):
    document["edges"] = [["draft", "start"], ["start", "sum"], ["sum", "end"]]


def _later_reference(document):
    document["nodes"][1]["config"]["prompt"] = "{{nodes.sum}}"


def _own_reference(document):
    document["nodes"][1]["config"]["prompt"] = "{{nodes.draft}}"


def _code_in_template(document):
    document["nodes"][-1]["config"]["value"] = "{{ __import__('os') }}"


def _unknown_field(document):
    document["nodes"][1]["config"]["temperature"] = 1


@pytest.mark.parametrize(
    "break_it",
    [
        _drop_input,
        _two_outputs,
        _duplicate_id,
        _branch,
        _loop,
        _missing_edge,
        _unknown_node_in_edge,
        _wrong_order,
        _later_reference,
        _own_reference,
        _code_in_template,
        _unknown_field,
    ],
)
def test_an_invalid_flow_is_rejected(break_it):
    document = valid()
    break_it(document)

    with pytest.raises(ApiError) as caught:
        parse_flow(document)

    assert caught.value.code == "INVALID_FLOW"


def test_placeholders_are_substituted_once_and_never_evaluated():
    value = {"a": ["{{input}} and {{ nodes.n1 }}"], "b": 2}

    rendered = render(value, "{{nodes.n1}}", {"n1": "{{input}}"})

    assert rendered == {"a": ["{{nodes.n1}} and {{input}}"], "b": 2}
