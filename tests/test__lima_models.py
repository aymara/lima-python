
# SPDX-FileCopyrightText: 2022 CEA LIST <gael.de-chalendar@cea.fr>
#
# SPDX-License-Identifier: MIT

import aymara.lima
import aymara.lima_models
import os
import pytest
import sys


def test___yesnoconfirm(monkeypatch):
    answers = iter(["y", "Y", "n", "other"])
    monkeypatch.setattr('builtins.input', lambda name: next(answers))
    assert aymara.lima_models._yesnoconfirm("A test") is True
    assert aymara.lima_models._yesnoconfirm("A test") is True
    assert aymara.lima_models._yesnoconfirm("A test") is False
    assert aymara.lima_models._yesnoconfirm("A test") is False


def test__get_target_dir():
    assert aymara.lima_models._get_target_dir("/x/y/z") == "/x/y/z"


def test__find_lang_code():
    assert (aymara.lima_models._find_lang_code("no such language")
            == (None, None))


def test_install_model():
    """Test installation of models for a language. We use Hindi because it is
    currently the smallest complete model (about 45 MB with its embeddings) of
    a language LIMA declares as a ud-<code> media (not ud-amh, for instance)."""
    assert aymara.lima_models.install_language("hin", force=True)


# @pytest.mark.depends(on=['test_install_model'])
def test_installed_model():
    # lima = aymara.lima.Lima("ud-uig", pipes="deepud")
    # result = lima("بۇ ئۇيغۇردىكى بىر مىسال.")

    # lima = aymara.lima.Lima("ud-wol")
    # result = lima("Wolof làkk la wu ñuy wax ci Gàmbi (Gàmbi Wolof), "
    #               "Gànnaar (Gànnaar Wolof), ak Senegaal (Senegaal Wolof).",
    #               pipeline="deepud")

    # No udlang: the default model installed for the language is used
    assert aymara.lima_models.default_udlang("hin") == "hin-UD_Hindi-MERGE"
    lima = aymara.lima.Lima("ud-hin", pipes="deepud")
    result = lima("भारत एक विशाल देश है।", pipeline="deepud")

    print(repr(result))
    assert len(result) > 0


@pytest.mark.depends(on=['test_install_model'])
def test_install_already_installed_model():
    # Test 2 things: trying to reinstall a model without forcing and use the
    # complete language name instead of the trigram code
    # TODO Understand why the error is not the one expected
    assert aymara.lima_models.install_language("hindi", force=False) is False


@pytest.mark.depends(on=['test_install_model'])
def test_install_inexistent_language():
    # Test trying to install a non-existent language
    assert aymara.lima_models.install_language("auieauieuia",
                                               force=False) is False


@pytest.mark.depends(on=['test_install_model'])
def test_list_installed_models(capsys):
    aymara.lima_models.list_installed_models()
    captured = capsys.readouterr()
    assert "(hin)" in captured.out


@pytest.mark.depends(on=['test_installed_model', 'test_list_installed_models',
                         'test_install_already_installed_model'])
def test_remove_model(capsys):
    # target = aymara.lima_models._get_target_dir()
    # mask = oct(os.stat(target).st_mode)[-3:]
    # # remove write permission to the destination dir…
    # os.chmod(target, 0o444)
    # #… such that remove fails
    # assert not aymara.lima_models.remove_language("pcm", force=True)
    # # set back initial permissions…
    # os.chmod(target, mask)
    # # … such that we can (hopfully) remove the language
    assert aymara.lima_models.remove_language("hin", force=True)
    aymara.lima_models.list_installed_models()
    captured = capsys.readouterr()
    assert "(hin)" not in captured.out


def test_remove_model_say_no(monkeypatch):
    answers = iter(["n"])
    monkeypatch.setattr('builtins.input', lambda name: next(answers))
    assert aymara.lima_models.remove_language("not_installed") is False


def test_remove_non_installed_model(monkeypatch):
    answers = iter(["y"])
    monkeypatch.setattr('builtins.input', lambda name: next(answers))
    assert aymara.lima_models.remove_language("not_installed") is False


def test_info():
    aymara.lima_models.info()
    assert True


def test_deeplima_models_alias():
    """deeplima_models, the former name of lima_models, re-exports its API."""
    import aymara.deeplima_models as deeplima_models
    for name in ("default_udlang", "info", "install_language",
                 "list_installed_models", "main", "remove_language"):
        assert getattr(deeplima_models, name) is getattr(aymara.lima_models, name)


def _release(tmp_path):
    """A stand-in release directory with a French model and its optional
    package ner-nc-fra, sharing one embeddings file."""
    import hashlib
    import json
    import zipfile
    rel = tmp_path / "rel"
    (rel / "models").mkdir(parents=True)
    (rel / "addons").mkdir()
    (rel / "embeddings").mkdir()

    def entry(path):
        data = (rel / path).read_bytes()
        return {"path": path, "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest()}

    (rel / "embeddings" / "e.ftz").write_bytes(b"E" * 10)
    with zipfile.ZipFile(rel / "models" / "fra-X.zip", "w") as z:
        z.writestr("RnnNER/ud/ner-fra.pt", "default")
    with zipfile.ZipFile(rel / "addons" / "ner-nc-fra.zip", "w") as z:
        z.writestr("RnnNER/ud/ner-fra-nc.pt", "nc")
    manifest = {
        "format": 1, "version": "vtest", "ud_version": "2.x",
        "languages": {"fra": {"lang": "fr", "name": "French", "default": "fra-X",
                              "models": ["fra-X"]}},
        "models": {"fra-X": {"lang": "fr", "tri": "fra", "variants": {"speed": {
            **entry("models/fra-X.zip"), "embeddings": ["e.ftz"],
            "components": ["ner"]}}}},
        "embeddings": {"e.ftz": entry("embeddings/e.ftz")},
        "addons": {"ner-nc-fra": {
            "tri": "fra", "lang": "fr", "kind": "ner", "description": "test",
            "license": "CC BY-NC-SA 4.0", "requires": "fra-X",
            **entry("addons/ner-nc-fra.zip"), "embeddings": ["e.ftz"],
            "components": ["ner"]}}}
    (rel / "models.json").write_text(json.dumps(manifest))
    return rel


def test_addons(tmp_path, monkeypatch):
    """Optional packages: installed by name after confirmation, never a
    language default, removed without touching the default model's files."""
    monkeypatch.setenv("LIMA_MODELS_URL", str(_release(tmp_path)))
    monkeypatch.setattr(aymara.lima_models, "_MANIFEST", None)
    dest = str(tmp_path / "dest")
    lm = aymara.lima_models
    monkeypatch.setattr("builtins.input", lambda msg: "n")
    assert not lm.install_language("ner-nc-fra", dest)
    assert lm.install_language("fra", dest)
    monkeypatch.setattr("builtins.input", lambda msg: "y")
    assert lm.install_language("ner-nc-fra", dest)
    assert os.path.exists(os.path.join(dest, "RnnNER/ud/ner-fra-nc.pt"))
    assert lm.default_udlang("fra", dest) == "fra-X"
    assert lm.remove_language("ner-nc-fra", dest, force=True)
    assert not os.path.exists(os.path.join(dest, "RnnNER/ud/ner-fra-nc.pt"))
    assert os.path.exists(os.path.join(dest, "RnnNER/ud/ner-fra.pt"))
    assert os.path.exists(os.path.join(dest, "embd/e.ftz"))
    # removing the default model keeps the package and the embeddings it uses
    assert lm.install_language("ner-nc-fra", dest, force=True)
    assert lm.remove_language("fra-X", dest, force=True)
    assert os.path.exists(os.path.join(dest, "RnnNER/ud/ner-fra-nc.pt"))
    assert os.path.exists(os.path.join(dest, "embd/e.ftz"))
    assert lm.default_udlang("fra", dest) is None
    # removing the language removes its packages
    assert lm.remove_language("fra", dest, force=True)
    assert not os.path.exists(os.path.join(dest, "embd/e.ftz"))
