# SPDX-FileCopyrightText: 2026 CEA LIST <gael.de-chalendar@cea.fr>
#
# SPDX-License-Identifier: MIT

"""Lima.compile_rules and Lima.add_rules: ModEx rules compiled from Python,
saved and applied by the analyzer."""

import pytest

import aymara.lima
from aymara.lima import LimaInternalError

try:
    from tests.test_aymara import lima
except ImportError:  # pragma: no cover
    from test_aymara import lima


def _rules(group: str, word: str) -> str:
    """ModEx rules making word an entity group.WORD."""
    return (f"set encoding=utf8\n"
            f"using groups {group}\n"
            f"set defaultAction=>CreateSpecificEntity()\n"
            f"{word}:::{group}.WORD:\n")


@pytest.fixture
def nlp():
    """Give the analyzer shared by the tests."""
    # add_rules makes the analyzer use a new pipeline: restored afterwards
    pipes = list(lima.pipes)
    yield lima
    lima.pipes[:] = pipes


def _entities(nlp, text):
    return [(e.text, e.label_) for e in nlp(text).ents]


def test_compile_string_saved(nlp, tmp_path):
    rules = _rules("RulesString", "Python")
    output = nlp.compile_rules(tmp_path / "string.bin", rules=rules,
                               save_rules=tmp_path / "string.rules",
                               entity_types=["RulesString.WORD"])
    assert output == tmp_path / "string.bin"
    assert output.stat().st_size > 0
    assert (tmp_path / "string.rules").read_text(encoding="utf-8") == rules
    nlp.add_rules(output, entity_types=["RulesString.WORD"])
    assert ("Python", "RulesString.WORD") in _entities(nlp, "Python analyzes texts.")


def test_compile_string_not_saved(nlp, tmp_path):
    nlp.compile_rules(tmp_path / "nosave.bin", rules=_rules("RulesNoSave", "Python"),
                      entity_types=["RulesNoSave.WORD"])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["nosave.bin"]


def test_compile_file(nlp, tmp_path):
    rules = _rules("RulesFile", "Python")
    source = tmp_path / "file.rules"
    source.write_text(rules, encoding="utf-8")
    nlp.compile_rules(tmp_path / "file.bin", rules_file=source,
                      save_rules=tmp_path / "copy.rules",
                      entity_types=["RulesFile.WORD"])
    assert (tmp_path / "file.bin").stat().st_size > 0
    assert (tmp_path / "copy.rules").read_text(encoding="utf-8") == rules
    nlp.add_rules(tmp_path / "file.bin", entity_types=["RulesFile.WORD"])
    assert ("Python", "RulesFile.WORD") in _entities(nlp, "Python analyzes texts.")


def test_compile_include(nlp, tmp_path):
    """The includes of a string are searched for next to save_rules."""
    included = tmp_path / "included.rules"
    included.write_text(_rules("RulesInclude", "Python"), encoding="utf-8")
    nlp.compile_rules(tmp_path / "include.bin", rules="include included.rules\n",
                      save_rules=tmp_path / "main.rules",
                      entity_types=["RulesInclude.WORD"])
    nlp.add_rules(tmp_path / "include.bin", entity_types=["RulesInclude.WORD"])
    assert ("Python", "RulesInclude.WORD") in _entities(nlp, "Python analyzes texts.")


def test_add_text_rules(nlp, tmp_path):
    source = tmp_path / "text.rules"
    source.write_text(_rules("RulesText", "Python"), encoding="utf-8")
    nlp.add_rules(source, entity_types=["RulesText.WORD"])
    assert ("Python", "RulesText.WORD") in _entities(nlp, "Python analyzes texts.")


def test_compile_error_keeps_output(nlp, tmp_path):
    output = tmp_path / "error.bin"
    output.write_bytes(b"previous")
    with pytest.raises(LimaInternalError):
        nlp.compile_rules(output, rules="using groups RulesUnknownGroup\n"
                                        "Python:::RulesUnknownGroup.WORD:\n")
    assert output.read_bytes() == b"previous"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["error.bin"]


def test_add_rules_error_keeps_pipeline(nlp, tmp_path):
    pipes = list(nlp.pipes)
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"not compiled rules")
    with pytest.raises(LimaInternalError):
        nlp.add_rules(bad)
    assert nlp.pipes == pipes


def test_compile_rules_arguments(nlp, tmp_path):
    with pytest.raises(ValueError):
        nlp.compile_rules(tmp_path / "x.bin")
    with pytest.raises(ValueError):
        nlp.compile_rules(tmp_path / "x.bin", rules="", rules_file=tmp_path / "r")
    with pytest.raises(FileNotFoundError):
        nlp.compile_rules(tmp_path / "x.bin", rules_file=tmp_path / "missing.rules")
    with pytest.raises(ValueError):
        nlp.compile_rules(tmp_path / "x.bin", rules="", lang="ud-fra")
    with pytest.raises(FileNotFoundError):
        nlp.add_rules(tmp_path / "missing.bin")


def test_entity_types(nlp):
    with pytest.raises(ValueError):
        nlp._declare_entity_types(["NoType"])
    with pytest.raises(ValueError):
        nlp._declare_entity_types(["1Group.TYPE"])
    nlp._declare_entity_types(["RulesTypes.A", "RulesTypes.B"])
    # Already declared: nothing to do
    nlp._declare_entity_types(["RulesTypes.A"])
    assert aymara.lima.Lima._entity_groups[(nlp.lang, "RulesTypes")] == ["A", "B"]
    # A group gets its types at once
    with pytest.raises(ValueError):
        nlp._declare_entity_types(["RulesTypes.C"])


def test_configured_group(nlp):
    """The groups of the configuration (with their micro-categories) cannot be
    declared."""
    with pytest.raises(ValueError, match="configuration"):
        nlp._declare_entity_types(["Product.RULESNEW"])
    assert (nlp.lang, "Product") not in aymara.lima.Lima._entity_groups


def test_second_analyzer(nlp, tmp_path):
    """The compiler's resource is shared by the analyzers of the process."""
    nlp.compile_rules(tmp_path / "first.bin", rules=_rules("RulesSecond", "Python"),
                      entity_types=["RulesSecond.WORD"])
    other = aymara.lima.Lima("ud-eng", meta=dict(nlp._meta))
    other.compile_rules(tmp_path / "second.bin",
                        rules=_rules("RulesSecond", "Lima"),
                        entity_types=["RulesSecond.WORD"])
    assert (tmp_path / "second.bin").stat().st_size > 0


def test_add_rules_other_process(nlp, tmp_path):
    """A compiled file is used later by another process."""
    import subprocess
    import sys
    output = nlp.compile_rules(tmp_path / "later.bin",
                               rules=_rules("RulesLater", "Python"),
                               entity_types=["RulesLater.WORD"])
    script = (
        "import sys\n"
        "import aymara.lima\n"
        "nlp = aymara.lima.Lima('ud-eng', meta=dict(udlang=sys.argv[2]))\n"
        "nlp.add_rules(sys.argv[1], entity_types=['RulesLater.WORD'])\n"
        "print([(e.text, e.label_) for e in nlp('Python analyzes texts.').ents])\n")
    result = subprocess.run(
        [sys.executable, "-c", script, str(output), nlp._meta["udlang"]],
        capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, result.stderr[-2000:]
    assert "('Python', 'RulesLater.WORD')" in result.stdout


def test_add_rules_keeps_added_units(nlp, tmp_path):
    """The pipeline of add_rules keeps the units of add_pipeline_unit."""
    import json
    dumper = {"class": "ConllDumper", "handler": "simpleStreamHandler"}
    path = tmp_path / "dumpers.json"
    path.write_text(json.dumps({
        "format": "aymara-pipeline", "version": 1, "lang": "ud-eng",
        "base": "deepud", "units": [{**dumper, "name": "dumperA"}]}))
    text = "Python analyzes texts."
    # Units added to a loaded pipeline (the shared deepud stays as it is)
    loaded = nlp.load_pipeline(path)
    assert nlp.add_pipeline_unit(loaded, "ud-eng",
                                 json.dumps({**dumper, "name": "dumperB"}))
    assert nlp.analyzeText(text).count("# text = ") == 3
    output = nlp.compile_rules(tmp_path / "kept.bin",
                               rules=_rules("RulesKept", "Python"),
                               entity_types=["RulesKept.WORD"])
    nlp.add_rules(output, entity_types=["RulesKept.WORD"])
    assert nlp.pipes[0] != loaded
    assert nlp.pipe_names[-1].endswith("-dumperB")
    assert nlp.analyzeText(text).count("# text = ") == 3
    assert ("Python", "RulesKept.WORD") in _entities(nlp, text)


def _modex(group: str, micros: str = "") -> str:
    """A ModEx configuration declaring group.WORD, with micros for ud-eng."""
    resources = (f'<module name="resources-ud-eng">'
                 f'<group name="{group}Micros" class="SpecificEntitiesMicros">'
                 f'<list name="{group}.WORD"><item value="{micros}"/></list>'
                 f'</group></module>') if micros else ""
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<modulesConfig>'
            f'<module name="entities"><group name="{group}">'
            f'<list name="entityList"><item value="WORD"/></list>'
            f'</group></module>{resources}</modulesConfig>\n')


def test_groups_of_modex():
    groups = aymara.lima.Lima._groups_of_modex(_modex("RulesParse", "NOUN"), "ud-eng")
    assert groups == {"RulesParse": {"WORD": ["NOUN"]}}
    # Other languages: PROPN
    groups = aymara.lima.Lima._groups_of_modex(_modex("RulesParse", "NOUN"), "ud-fra")
    assert groups == {"RulesParse": {"WORD": ["PROPN"]}}
    with pytest.raises(ValueError, match="entities"):
        aymara.lima.Lima._groups_of_modex("<modulesConfig/>", "ud-eng")
    with pytest.raises(ValueError):
        aymara.lima.Lima._groups_of_modex("<modulesConfig>", "ud-eng")


def test_compile_modex_content(nlp, tmp_path):
    modex = _modex("RulesModex", "PROPN")
    nlp.compile_rules(tmp_path / "modex.bin", rules=_rules("RulesModex", "Python"),
                      modex=modex)
    nlp.add_rules(tmp_path / "modex.bin", modex=modex)
    assert ("Python", "RulesModex.WORD") in _entities(nlp, "Python analyzes texts.")


def test_compile_modex_file(nlp, tmp_path):
    modex = tmp_path / "RulesModexFile-modex.xml"
    modex.write_text(_modex("RulesModexFile"), encoding="utf-8")
    nlp.compile_rules(tmp_path / "modexfile.bin",
                      rules=_rules("RulesModexFile", "Python"), modex=modex)
    nlp.add_rules(tmp_path / "modexfile.bin", modex=str(modex))
    assert ("Python", "RulesModexFile.WORD") in _entities(nlp, "Python analyzes texts.")


def test_compile_configured_modex(nlp, tmp_path):
    """The ModEx configuration of a group of the LIMA configuration compiles
    rules of this group."""
    import pathlib
    modex = pathlib.Path(aymara.lima.Lima.get_system_paths()[0]) / "Product-modex.xml"
    nlp.compile_rules(tmp_path / "product.bin", modex=modex,
                      rules="using groups Product\n"
                            "set defaultAction=>CreateSpecificEntity()\n"
                            "Python:::Product.PRODUCT:\n")
    assert (tmp_path / "product.bin").stat().st_size > 0


def test_modex_arguments(nlp, tmp_path):
    with pytest.raises(ValueError, match="either"):
        nlp.compile_rules(tmp_path / "x.bin", rules="", modex=_modex("RulesBoth"),
                          entity_types=["RulesBoth.WORD"])
    with pytest.raises(FileNotFoundError):
        nlp.compile_rules(tmp_path / "x.bin", rules="",
                          modex=tmp_path / "missing-modex.xml")
