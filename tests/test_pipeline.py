import random

import pytest

from clinicalm.notegen import (TagError, load_abbreviations, load_brands, norm_generic,
                               parse_tagged, swap_brands, to_record, validate)
from clinicalm.rxcheck import (check, load_rules, parse_days, parse_frequency, parse_strength,
                               patient_age)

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


def test_patient_age():
    assert patient_age("7M c/o vomiting") == 7
    assert patient_age("12 yr F, new visit") == 12
    assert patient_age("4YF c/o pain") == 4
    assert patient_age("c/o fever") is None


@pytest.mark.parametrize("tagged,expect", [
    ('12F c/o wheeze. <DRUG generic="montelukast">montelukast</DRUG> <STRENGTH>10 mg</STRENGTH> HS',
     "too high"),
    ('10M c/o fever. <DRUG generic="ciprofloxacin">cipro</DRUG> <STRENGTH>250 mg</STRENGTH> BD',
     "avoid"),
    ('45M PTB. <DRUG generic="rifampicin">rifampicin</DRUG> <STRENGTH>150 mg</STRENGTH> OD',
     "outside"),
])
def test_child_and_tb_rules(tagged, expect):
    errors, _ = check(record(tagged, p=0), RULES)
    assert any(expect in e for e in errors), errors


def test_child_weight_based_dose_passes():
    r = record('6M c/o fever. <DRUG generic="paracetamol">paracetamol</DRUG> <STRENGTH>250 mg</STRENGTH> '
               '<FREQUENCY>TDS</FREQUENCY>\n<DRUG generic="HRZE">HRZE</DRUG> 3 tabs <FREQUENCY>OD</FREQUENCY>',
               p=0)
    assert check(r, RULES) == ([], [])


def test_ruletag_brand_generic_and_implied_strength():
    from clinicalm.ruletag import for_checker, tag
    rec = tag("Adv: Tab. Dolo 650 TDS x 3/7\nTab. Glycomet 500 mg BD x 5d")
    drugs = {e["text"]: e["generic"] for e in rec["entities"] if e["label"] == "DRUG"}
    assert drugs == {"Dolo 650": "paracetamol", "Glycomet": "metformin"}
    errors, _ = check(for_checker(rec), load_rules())
    assert errors == ["Glycomet: long-term drug given only for x 5d"]


def test_ruletag_child_limits():
    from clinicalm.ruletag import for_checker, tag
    rec = tag("8M c/o cough\nTab. Levocet 5 mg HS x 5d")
    errors, _ = check(for_checker(rec), load_rules())
    assert any("too high for a 8-year-old" in e for e in errors)


@pytest.mark.parametrize("text,expect", [
    ("twice daily", ("BD", 2)),
    ("thrice daily", ("TDS", 3)),
    ("3x daily", ("TDS", 3)),
    ("four times a day", ("QID", 4)),
    ("5 times a day", ("5 TIMES A DAY", 5)),
    ("once daily", ("OD", 1)),
    ("daily", ("OD", 1)),
])
def test_frequency_in_words(text, expect):
    assert parse_frequency(text) == expect


@pytest.mark.parametrize("tagged", [
    # Each drug of a combination gets its own part of the strength, in either order.
    '<DRUG generic="budesonide">budesonide</DRUG> + <DRUG generic="formoterol">formoterol</DRUG> '
    '<STRENGTH>160/4.5 mcg</STRENGTH> <FREQUENCY>BD</FREQUENCY>',
    '<DRUG generic="formoterol">formoterol</DRUG> + <DRUG generic="budesonide">budesonide</DRUG> '
    '<STRENGTH>160/4.5 mcg</STRENGTH> <FREQUENCY>BD</FREQUENCY>',
    'Oral <DRUG generic="ORS">ORS</DRUG> as needed',
    '<DRUG generic="lactulose">lactulose</DRUG> <STRENGTH>15 ml</STRENGTH> <FREQUENCY>HS</FREQUENCY> '
    '<ROUTE>PO</ROUTE>',
    '<DRUG generic="drotaverine">drotaverine</DRUG> <STRENGTH>40 mg</STRENGTH> <FREQUENCY>BD</FREQUENCY>',
    '<DRUG generic="folic acid">folic acid</DRUG> <STRENGTH>5 mg</STRENGTH> <FREQUENCY>once weekly</FREQUENCY>',
    '<DRUG generic="cinnarizine">cinnarizine</DRUG> <STRENGTH>15 mg</STRENGTH> <FREQUENCY>SOS</FREQUENCY>',
    # "Nasal" belongs to fluticasone, not to the tablet before it.
    '<ROUTE>Tab.</ROUTE> <DRUG generic="montelukast">montelukast</DRUG> <STRENGTH>10 mg</STRENGTH> HS, '
    '<ROUTE>Nasal</ROUTE> <DRUG generic="fluticasone">fluticasone</DRUG> <STRENGTH>50 mcg</STRENGTH>',
])
def test_rxcheck_accepts_good_prescriptions(tagged):
    assert check(record(tagged, p=0), RULES)[0] == []


@pytest.mark.parametrize("tagged,expect", [
    ('<ROUTE>Tab.</ROUTE> <DRUG generic="lactulose">lactulose</DRUG> <STRENGTH>15 ml</STRENGTH>', "form"),
    ('<ROUTE>Tab.</ROUTE> <DRUG generic="ORS">ORS</DRUG> x 3d', "form"),
    ('<DRUG generic="paracetamol">paracetamol</DRUG> <STRENGTH>1 g</STRENGTH> '
     '<FREQUENCY>5 times a day</FREQUENCY>', "/day above max"),
    ('<DRUG generic="levofloxacin">levofloxacin</DRUG> <STRENGTH>500 mg</STRENGTH> '
     '<FREQUENCY>twice daily</FREQUENCY>', "/day above max"),
])
def test_rxcheck_still_catches(tagged, expect):
    errors, _ = check(record(tagged, p=0), RULES)
    assert any(expect in e for e in errors), errors


def test_ruletag_frequency_in_words():
    from clinicalm.ruletag import tag
    rec = tag("Tab. Dolo 650 twice daily x 3d")
    assert [e["text"] for e in rec["entities"] if e["label"] == "FREQUENCY"] == ["twice daily"]
