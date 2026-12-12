import random

import pytest

from clinicalm.notegen import (TagError, load_abbreviations, load_brands, norm_generic,
                               parse_tagged, swap_brands, to_record, validate)
from clinicalm.rxcheck import check, load_rules, parse_days, parse_frequency, parse_strength

BRANDS, RULES = load_brands(), load_rules()


def record(tagged, p=1.0, seed=0):
    return to_record(swap_brands(parse_tagged(tagged), BRANDS, random.Random(seed), p=p),
                     load_abbreviations())


def test_offsets_and_abbreviations():
    r = record('55M k/c/o <PROBLEM assertion="present">DM</PROBLEM>. '
               '<ROUTE>Tab.</ROUTE> <DRUG generic="pantoprazole">pantoprazole</DRUG> '
               '<FREQUENCY>OD</FREQUENCY>')
    assert validate(r) == []
    assert [e["text"] for e in r["entities"]] == ["DM", "Tab.", r["entities"][2]["text"], "OD"]
    assert r["entities"][2]["generic"] == "pantoprazole" and r["entities"][2]["brand"]
    assert {"k/c/o", "DM", "OD"} <= {a["abbr"] for a in r["abbreviations"]}


@pytest.mark.parametrize("bad", [
    "<DRUG>x</DRUG>",
    '<PROBLEM assertion="yes">x</PROBLEM>',
    "<FOO>x</FOO>",
    "<TEST>a<RESULT>b</RESULT></TEST>",
    "<TEST>a",
])
def test_bad_tags_rejected(bad):
    with pytest.raises(TagError):
        parse_tagged(bad)


def test_problem_lists_are_split():
    r = record('c/o <PROBLEM assertion="present">cough, fever, vomiting</PROBLEM>')
    assert [e["text"] for e in r["entities"]] == ["cough", "fever", "vomiting"]


def test_brand_matches_written_form():
    # Budecort is respules, so it must not replace oral budesonide.
    r = record('<ROUTE>Tab.</ROUTE> <DRUG generic="budesonide">budesonide</DRUG> 9 mg OD')
    assert "Budecort" not in r["text"]


def test_no_brand_with_its_own_strength_before_a_strength():
    r = record('<DRUG generic="aspirin">aspirin</DRUG> <STRENGTH>75 mg</STRENGTH>')
    assert "Ecosprin 75 75 mg" not in r["text"]


def test_norm_generic_combinations():
    assert norm_generic("Formoterol/Budesonide") == "budesonide + formoterol"
    assert norm_generic("co-amoxiclav") == "amoxicillin + clavulanic acid"
    assert norm_generic("ORS") == "oral rehydration salts"


def test_parsers():
    assert parse_strength("500 mg + 125 mg") == (625, "mg")
    assert parse_strength("160/4.5 mcg") == (164.5, "mcg")
    assert parse_strength("60K") == (60000, "IU")
    assert parse_strength("60,000 IU") == (60000, "IU")
    assert parse_frequency("1-0-1") == ("BD", 2)
    assert parse_days("x 1/52") == 7 and parse_days("x 3/12") == 90 and parse_days("x 2 wks") == 14


@pytest.mark.parametrize("tagged,expect", [
    ('<ROUTE>Tab.</ROUTE> <DRUG generic="ceftriaxone">ceftriaxone</DRUG> <STRENGTH>500 mg</STRENGTH>',
     "form"),
    ('<DRUG generic="flunarizine">flunarizine</DRUG> <STRENGTH>50 mg</STRENGTH> <FREQUENCY>BD</FREQUENCY>',
     "per dose"),
    ('<DRUG generic="levofloxacin">levofloxacin</DRUG> <STRENGTH>500 mg</STRENGTH> <FREQUENCY>BD</FREQUENCY>',
     "frequency"),
    ('<DRUG generic="metformin">metformin</DRUG> <STRENGTH>500 mg</STRENGTH> BD x 5d', "long-term"),
    ('<DRUG generic="nitrofurantoin">nitrofurantoin</DRUG>\n<DRUG generic="ciprofloxacin">cipro</DRUG>',
     "antibiotic"),
])
def test_rxcheck_catches(tagged, expect):
    errors, _ = check(record(tagged, p=0), RULES)
    assert any(expect in e for e in errors), errors


def test_rxcheck_passes_sensible_prescription():
    r = record('Rx: 1. <ROUTE>Tab.</ROUTE> <DRUG generic="paracetamol">paracetamol</DRUG> '
               '<STRENGTH>650 mg</STRENGTH> <FREQUENCY>TDS</FREQUENCY> <DURATION>x 5d</DURATION>\n'
               '2. <ROUTE>Inj.</ROUTE> <DRUG generic="ceftriaxone">ceftriaxone</DRUG> '
               '<STRENGTH>1 g</STRENGTH> <FREQUENCY>BD</FREQUENCY>\n'
               '3. <DRUG generic="cholecalciferol">cholecalciferol</DRUG> <STRENGTH>60000 IU</STRENGTH> '
               '<FREQUENCY>weekly</FREQUENCY> <DURATION>x 8 wks</DURATION>', p=0)
    assert check(r, RULES) == ([], [])
