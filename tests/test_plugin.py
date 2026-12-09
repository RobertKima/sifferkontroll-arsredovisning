"""Claude Code-pluginet: manifesten, skillen, kommandot och skriptet som startar kedjan."""
import json
import os
import re
import subprocess
import sys

from conftest import KORPUS, ROT

import sifferkontroll


def _frontmatter(p):
    m = re.match(r"^---\n(.*?)\n---\n", p.read_text(encoding="utf-8"), re.S)
    assert m, p
    return dict(re.findall(r"^([\w-]+):\s*(.+)$", m.group(1), re.M))


def test_manifesten():
    plugin = json.loads((ROT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert plugin["name"] == "sifferkontroll-arsredovisning"
    assert plugin["version"] == sifferkontroll.__version__
    marknad = json.loads((ROT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert [p["name"] for p in marknad["plugins"]] == [plugin["name"]]


def test_skill_och_kommando():
    skill = _frontmatter(ROT / "skills" / "sifferkontroll" / "SKILL.md")
    assert skill["name"] == "sifferkontroll" and "Kod räknar" in skill["description"]
    kommando = _frontmatter(ROT / "commands" / "sifferkontroll.md")
    assert "description" in kommando and "argument-hint" in kommando


def test_skriptet_kor_hela_kedjan(tmp_path):
    for f in ("arsredovisning_2026.txt", "fg_arsredovisning_2025.txt"):
        (tmp_path / f).write_text((KORPUS / "k2-testpaket" / f).read_text(encoding="utf-8"), encoding="utf-8")
    skript = ROT / "skills" / "sifferkontroll" / "scripts" / "kor.py"
    r = subprocess.run([sys.executable, str(skript), str(tmp_path / "arsredovisning_2026.txt"), "--fjolar",
                        str(tmp_path / "fg_arsredovisning_2025.txt")], cwd=tmp_path, capture_output=True,
                       encoding="utf-8", env={**os.environ, "SIFFERKONTROLL_UTMAPP": str(tmp_path)})
    assert r.returncode == 1, r.stdout + r.stderr
    assert "AVVIKER S8" in r.stdout
    assert (tmp_path / "arsredovisning_2026_sifferkontroll_UTKAST.xlsx").exists()


def _skriptmodul():
    import importlib.util
    spec = importlib.util.spec_from_file_location("kor", ROT / "skills" / "sifferkontroll" / "scripts" / "kor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_rapportmappen(tmp_path, monkeypatch):
    kor = _skriptmodul()
    fil = tmp_path / "in" / "ar.pdf"
    monkeypatch.delenv("SIFFERKONTROLL_UTMAPP", raising=False)
    monkeypatch.setattr(kor, "CHAT_UTMAPP", tmp_path / "finns_inte")
    fil.parent.mkdir()
    assert kor.rapportmapp(fil) == fil.parent.resolve()  # bredvid årets fil
    monkeypatch.setattr(kor, "_skrivbar", lambda m: False)
    monkeypatch.chdir(tmp_path)
    assert kor.rapportmapp(fil) == tmp_path  # indatamappen är skrivskyddad
    (tmp_path / "outputs").mkdir()
    monkeypatch.setattr(kor, "CHAT_UTMAPP", tmp_path / "outputs")
    assert kor.rapportmapp(fil) == tmp_path / "outputs"  # Claude Chat: nedladdningsbara filer
    monkeypatch.setenv("SIFFERKONTROLL_UTMAPP", str(tmp_path / "egen"))
    assert kor.rapportmapp(fil) == tmp_path / "egen"


def test_skriptet_hittar_paketet_utan_pluginvariabel():
    assert _skriptmodul().hitta_paketet() == ROT


def test_fristaende_skill_for_chat(tmp_path):
    """Skill-mappen för Claude Chat kör hela kedjan utan resten av repot."""
    sys.path.insert(0, str(ROT / "verktyg"))
    from bygg_skill import bygg

    mal = bygg(tmp_path / "dist")
    assert (mal / "SKILL.md").is_file() and (mal / "sifferkontroll" / "kontroller" / "__init__.py").is_file()
    assert not list(mal.rglob("__pycache__"))
    ut = tmp_path / "outputs"
    r = subprocess.run([sys.executable, "-I", str(mal / "scripts" / "kor.py"),
                        str(KORPUS / "k2-testpaket" / "arsredovisning_2026.txt"), "--fjolar",
                        str(KORPUS / "k2-testpaket" / "fg_arsredovisning_2025.txt")],
                       cwd=tmp_path, capture_output=True, encoding="utf-8", env={**__import__("os").environ,
                                                                                 "SIFFERKONTROLL_UTMAPP": str(ut)})
    assert r.returncode == 1, r.stdout + r.stderr
    assert (ut / "arsredovisning_2026_sifferkontroll_UTKAST.xlsx").exists()
