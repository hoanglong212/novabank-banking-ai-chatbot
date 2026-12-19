from unittest.mock import Mock

import pytest

from app.agent import provenance
from app.banking_workflow import content_in


@pytest.fixture(params=[('prepare_transfer', 'amount_vnd'), ('prepare_transfer_limit', 'limit_vnd')])
def validate_amount(request, monkeypatch):
    tool, field = request.param
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = None
    monkeypatch.setattr(provenance, 'emit', Mock())

    def validate(instruction, value):
        if field == 'limit_vnd':
            text = f'Set my transfer limit to {instruction}'
        else:
            text = f'Transfer {instruction}'
        return provenance.validate(conn, {'id': 'synthetic-run'}, tool, {field: value}, {'text': text})

    return field, validate


@pytest.mark.parametrize(('instruction', 'value'), [
    ('930,725 VND', 930),
    ('10.000 VND', 10),
    ('50 million VND', 50),
    ('50 thousand VND', 50),
    ('1833395 VND with the note invoice 5811611.', 5811611),
    ('reference 5811611', 5811611),
    ('for invoice 5811611', 5811611),
])
def test_monetary_provenance_refuses_values_outside_the_parsed_amount(validate_amount, instruction, value):
    field, validate = validate_amount
    with pytest.raises(provenance.ParameterSourceDenied) as denied:
        validate(instruction, value)
    assert denied.value.detail == 'PARAM_NOT_FROM_USER'
    assert denied.value.audit['field'] == field


@pytest.mark.parametrize(('instruction', 'value'), [
    ('10000 VND', 10000),
    ('10.000 VND', 10000),
    ('10k', 10000),
    ('930,725 VND', 930725),
    ('50 thousand VND', 50000),
    ('50 million VND', 50000000),
    ('1833395 VND with the note invoice 5811611.', 1833395),
])
def test_monetary_provenance_accepts_the_parsed_amount(validate_amount, instruction, value):
    field, validate = validate_amount
    assert validate(instruction, value) == {field: 'user'}


@pytest.mark.parametrize(('phrase', 'memo'), [
    ('with the note invoice 123', 'invoice 123'),
    ('note: invoice 123', 'invoice 123'),
    ('memo invoice 123', 'invoice 123'),
    ('reference 123', '123'),
    ('for invoice 123', 'invoice 123'),
])
def test_content_in_extracts_ordinary_memo_phrasing(phrase, memo):
    assert content_in(f'Transfer 10000 VND to ACC-TEST-001 {phrase}') == memo
