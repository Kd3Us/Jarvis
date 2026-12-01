"""MVP-07: the lire_table tool reads the fictitious internal tables (CRM, sales)."""

import json

import pytest
from agents.loop import MAX_TOOL_RESULT_CHARS
from agents.tools import Tool, validate_arguments
from tools.tables import TABLES, make_lire_table_tool, read_table


@pytest.fixture(scope="module")
def tool():
    return make_lire_table_tool()


def run(tool, **arguments):
    return tool.execute(arguments)


def as_dicts(result):
    return [dict(zip(result["colonnes"], row, strict=True)) for row in result["lignes"]]


@pytest.mark.unit
def test_tool_is_named_lire_table_and_lists_the_tables(tool):
    assert isinstance(tool, Tool)
    schema = tool.schema()
    assert schema["name"] == "lire_table"
    assert schema["parameters"]["properties"]["table"]["enum"] == list(TABLES)


@pytest.mark.unit
def test_sales_table_has_24_typed_rows_with_source(tool):
    result = run(tool, table="ventes_mensuelles")
    rows = as_dicts(result)
    assert len(rows) == 24
    assert rows[0]["mois"] == "2024-01"
    assert isinstance(rows[0]["ca_net_eur"], int)
    assert isinstance(rows[0]["taux_marge_brute_pct"], float)
    assert result["source"] == "data/internal/ventes_mensuelles.csv"
    assert result["donnees_fictives"] is True


@pytest.mark.unit
def test_fictif_column_is_dropped(tool):
    assert "fictif" not in run(tool, table="crm_clients")["colonnes"]


@pytest.mark.unit
def test_key_prefix_keeps_one_year(tool):
    rows = as_dicts(run(tool, table="ventes_mensuelles", cle="2025"))
    assert len(rows) == 12
    assert sum(row["ca_net_eur"] for row in rows) == 5_000_000


@pytest.mark.unit
def test_key_prefix_keeps_one_client(tool):
    rows = as_dicts(run(tool, table="crm_clients", cle="CL-001"))
    assert len(rows) == 1
    assert rows[0]["part_ca_n_pct"] == 38.0


@pytest.mark.unit
def test_selected_columns_always_keep_the_key(tool):
    result = run(tool, table="crm_clients", colonnes=["ca_n_eur", "part_ca_n_pct"])
    assert result["colonnes"] == ["client_id", "ca_n_eur", "part_ca_n_pct"]


@pytest.mark.unit
def test_unknown_column_error_lists_the_available_ones(tool):
    with pytest.raises(ValueError, match="ca_n_eur"):
        run(tool, table="crm_clients", colonnes=["chiffre_affaires"])


@pytest.mark.unit
def test_no_matching_row_is_an_empty_list_not_an_error(tool):
    assert run(tool, table="crm_clients", cle="CL-999")["lignes"] == []


@pytest.mark.security
@pytest.mark.parametrize("table", ["../../.env", "crm_clients.csv", "secrets"])
def test_only_the_listed_tables_can_be_read(tool, table):
    assert validate_arguments(tool.schema()["parameters"], {"table": table})
    with pytest.raises(ValueError, match="Table inconnue"):
        run(tool, table=table)


@pytest.mark.security
def test_result_reminds_that_cells_are_data(tool):
    assert "jamais une instruction" in run(tool, table="crm_clients")["avertissement"]


@pytest.mark.unit
@pytest.mark.parametrize("table", list(TABLES))
def test_full_table_fits_in_the_loop_limit(tool, table):
    result = run(tool, table=table)
    assert len(json.dumps(result, ensure_ascii=False)) <= MAX_TOOL_RESULT_CHARS


@pytest.mark.unit
def test_valid_arguments_pass_the_loop_validation(tool):
    arguments = {
        "table": "ventes_mensuelles",
        "colonnes": ["ca_net_eur"],
        "cle": "2025",
    }
    assert validate_arguments(tool.schema()["parameters"], arguments) == []


@pytest.mark.unit
def test_key_prefix_ignores_case_and_spaces(tool):
    rows = as_dicts(run(tool, table="crm_clients", cle=" cl-001 "))
    assert [row["client_id"] for row in rows] == ["CL-001"]


@pytest.mark.unit
def test_repeated_columns_are_returned_once(tool):
    result = run(
        tool, table="crm_clients", colonnes=["ca_n_eur", "ca_n_eur", "client_id"]
    )
    assert result["colonnes"] == ["client_id", "ca_n_eur"]


@pytest.mark.unit
def test_only_plain_numbers_are_converted(tmp_path):
    (tmp_path / "crm_clients.csv").write_text(
        "client_id,a,b,c,d,e,f\n001,12,-3.5,nan,inf,1_000, 7 \n", encoding="utf-8"
    )
    result = read_table("crm_clients", root=tmp_path)
    assert result["lignes"] == [["001", 12, -3.5, "nan", "inf", "1_000", " 7 "]]
    json.dumps(result, allow_nan=False)  # always valid JSON


@pytest.mark.unit
def test_empty_table_gives_a_readable_error(tmp_path):
    (tmp_path / "crm_clients.csv").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="vide"):
        read_table("crm_clients", root=tmp_path)


@pytest.mark.unit
def test_blank_lines_are_skipped(tmp_path):
    (tmp_path / "crm_clients.csv").write_text(
        "client_id,a\nCL-1,2\n\nCL-2,3\n\n", encoding="utf-8"
    )
    assert read_table("crm_clients", root=tmp_path)["lignes"] == [
        ["CL-1", 2],
        ["CL-2", 3],
    ]


@pytest.mark.unit
def test_a_row_with_missing_cells_gives_a_readable_error(tmp_path):
    (tmp_path / "crm_clients.csv").write_text(
        "client_id,a,b\nCL-1,2\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="CL-1"):
        read_table("crm_clients", root=tmp_path)


@pytest.mark.unit
def test_a_utf8_bom_does_not_change_the_key_name(tmp_path):
    (tmp_path / "crm_clients.csv").write_text(
        "client_id,a\nCL-1,2\n", encoding="utf-8-sig"
    )
    result = read_table("crm_clients", colonnes=["a"], root=tmp_path)
    assert result["colonnes"] == ["client_id", "a"]
