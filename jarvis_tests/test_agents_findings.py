"""Contract of a finding ("constat") and of the findings list JSON Schema."""

import pytest
from agents.findings import FINDING_TYPES, FINDINGS_SCHEMA, Finding


@pytest.mark.unit
def test_a_valid_finding_keeps_its_fields_and_defaults():
    finding = Finding(type="bon", texte="Trésorerie positive", source="bilan.pdf, actif")
    assert (finding.type, finding.texte, finding.source) == ("bon", "Trésorerie positive", "bilan.pdf, actif")
    assert finding.chiffre == ""
    assert finding.formule == ""
    assert finding.agent == ""


@pytest.mark.unit
def test_number_and_formula_are_kept_as_strings():
    finding = Finding("mauvais", "Marge en baisse", "compte de résultat", chiffre="4,2 %", formule="RN / CA")
    assert finding.chiffre == "4,2 %"
    assert finding.formule == "RN / CA"


@pytest.mark.unit
@pytest.mark.parametrize("finding_type", FINDING_TYPES)
def test_every_allowed_type_is_accepted(finding_type):
    assert Finding(finding_type, "texte", "source").type == finding_type


@pytest.mark.unit
def test_the_three_types_are_bon_mauvais_action():
    assert set(FINDING_TYPES) == {"bon", "mauvais", "action"}


@pytest.mark.unit
@pytest.mark.parametrize("finding_type", ["neutre", "", "Bon", None, 1])
def test_an_unknown_type_is_rejected(finding_type):
    with pytest.raises(ValueError):
        Finding(finding_type, "texte", "source")


@pytest.mark.unit
@pytest.mark.parametrize("field", ["texte", "source"])
@pytest.mark.parametrize("value", ["", "   ", None, 42])
def test_text_and_source_must_be_non_empty_strings(field, value):
    fields = {"type": "bon", "texte": "texte", "source": "source", field: value}
    with pytest.raises(ValueError):
        Finding(**fields)


@pytest.mark.unit
@pytest.mark.parametrize("field", ["chiffre", "formule"])
def test_number_and_formula_must_be_strings(field):
    with pytest.raises(ValueError):
        Finding("bon", "texte", "source", **{field: 12.5})


@pytest.mark.unit
def test_type_text_and_source_are_required():
    with pytest.raises(TypeError):
        Finding("bon", "texte")


# --- JSON Schema {"constats": [Finding, ...]} ---------------------------------------


@pytest.mark.unit
def test_findings_schema_is_an_object_with_a_list_of_findings():
    assert FINDINGS_SCHEMA["type"] == "object"
    assert FINDINGS_SCHEMA["required"] == ["constats"]
    assert FINDINGS_SCHEMA["properties"]["constats"]["type"] == "array"


@pytest.mark.unit
def test_finding_item_schema_matches_the_contract():
    item = FINDINGS_SCHEMA["properties"]["constats"]["items"]
    assert item["type"] == "object"
    assert sorted(item["required"]) == ["source", "texte", "type"]
    assert item["properties"]["type"]["enum"] == list(FINDING_TYPES)
    for name in ("texte", "source", "chiffre", "formule"):
        assert item["properties"][name]["type"] == "string"
    assert item["additionalProperties"] is False


@pytest.mark.unit
@pytest.mark.security
def test_the_model_cannot_set_the_agent_name_itself():
    item = FINDINGS_SCHEMA["properties"]["constats"]["items"]
    assert "agent" not in item["properties"]
