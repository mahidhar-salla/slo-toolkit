"""`slo-toolkit schema` exports a JSON Schema every example spec validates against."""

import json

import jsonschema
import yaml
from typer.testing import CliRunner

from slo_toolkit.cli import app

from .conftest import EXAMPLES

runner = CliRunner()


def test_schema_command_writes_a_schema():
    result = runner.invoke(app, ["schema"])
    assert result.exit_code == 0, result.output
    doc = json.loads(result.output)
    jsonschema.Draft202012Validator.check_schema(doc)
    assert doc["$schema"] == "https://json-schema.org/draft/2020-12/schema"


def test_every_example_spec_validates_against_the_schema():
    result = runner.invoke(app, ["schema"])
    doc = json.loads(result.output)
    for path in EXAMPLES:
        data = yaml.safe_load(path.read_text())
        jsonschema.validate(instance=data, schema=doc)
