"""Claude Code-pluginet: manifesten, skillen, kommandot och skriptet som startar kedjan."""
import json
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
                       encoding="utf-8")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "AVVIKER S8" in r.stdout
    assert (tmp_path / "arsredovisning_2026_sifferkontroll_UTKAST.xlsx").exists()
