"""AI-kommentarer på avvikelser (--ai-kommentar, tillval): kommentaren visas märkt som AI och ändrar aldrig ett
resultat. Återskapat på det fiktiva testbolaget HAN-REN med en not som är större än sin rad i balansräkningen (se
test_flera_poster_rubrik.py). Inga verkliga årsredovisningar används."""
import json

import openpyxl

from sifferkontroll import kommentarer
from sifferkontroll.__main__ import main
from test_flera_poster_rubrik import _dok


def _kor(tmp_path, capsys, *extra):
    ar = tmp_path / "ar.txt"
    ar.write_text(_dok(lang="1 100 000"), encoding="utf-8")
    ut = tmp_path / "k.json"
    kod = main([str(ar), "--rapport", str(tmp_path / "r.xlsx"), "--ut", str(ut), *extra])
    return kod, json.loads(ut.read_text(encoding="utf-8")), capsys.readouterr().out


def _celler(tmp_path):
    wb = openpyxl.load_workbook(tmp_path / "r.xlsx")
    return [str(c.value) for ws in wb for rad in ws.iter_rows() for c in rad if c.value is not None]


def _utan(res):
    return [{f: v for f, v in k.items() if f != "ai_kommentar"} for k in res["kontroller"]]


def test_utan_flaggan_skrivs_inget_uppdrag(tmp_path, capsys):
    kod, _, ut = _kor(tmp_path, capsys)
    assert kod == 1 and "AI-KOMMENTAR" not in ut
    assert not list(tmp_path.glob("*_ai_*"))


def test_uppdraget_listar_avvikelserna_och_rapporten_skrivs_anda(tmp_path, capsys):
    kod, res, ut = _kor(tmp_path, capsys, "--ai-kommentar")
    uppdrag = json.loads((tmp_path / "r_ai_uppdrag.json").read_text(encoding="utf-8"))
    avvikelser = [k for k in res["kontroller"] if k["status"] == "avviker"]
    assert kod == 1 and (tmp_path / "r.xlsx").exists()
    assert len(uppdrag["avvikelser"]) == len(avvikelser) >= 1
    assert f"{len(avvikelser)} avvikelser saknar kommentar" in ut
    assert all(a["sida"] and a["forklaring"] for a in uppdrag["avvikelser"])


def test_kommentaren_visas_markt_och_andrar_inget_resultat(tmp_path, capsys):
    kod0, res0, _ = _kor(tmp_path, capsys, "--ai-kommentar")
    uppdrag = json.loads((tmp_path / "r_ai_uppdrag.json").read_text(encoding="utf-8"))
    svar = [{"id": a["id"], "kommentar": "Noten visar  beloppet före ett avdrag."} for a in uppdrag["avvikelser"]]
    (tmp_path / "r_ai_kommentarer.json").write_text(json.dumps({"kommentarer": svar}), encoding="utf-8")
    kod, res, ut = _kor(tmp_path, capsys, "--ai-kommentar")
    assert kod == kod0 == 1
    assert res["sammanfattning"] == res0["sammanfattning"] and _utan(res) == _utan(res0)
    assert f"{kommentarer.MARKNING}: Noten visar beloppet före ett avdrag." in ut
    assert "saknar kommentar" not in ut and not (tmp_path / "r_ai_uppdrag.json").exists()
    celler = _celler(tmp_path)
    assert "Noten visar beloppet före ett avdrag." in celler
    assert kommentarer.MARKNING in celler  # kolumnrubriken säger att det är AI
    assert any(c.startswith("1 avvikelser har en kommentar") or "avvikelser har en kommentar" in c for c in celler)


def test_kommentar_med_fel_id_for_lang_eller_tom_tas_inte_med(tmp_path, capsys):
    _kor(tmp_path, capsys, "--ai-kommentar")
    uppdrag = json.loads((tmp_path / "r_ai_uppdrag.json").read_text(encoding="utf-8"))
    ident = uppdrag["avvikelser"][0]["id"]
    for svar, skal in (([{"id": "finns-inte", "kommentar": "x"}], "hör inte till någon avvikelse"),
                       ([{"id": ident, "kommentar": "x" * (kommentarer.MAXLANGD + 1)}], "längre än"),
                       ([{"id": ident, "kommentar": "  "}], "är tom"),
                       ("inte en lista", "går inte att läsa")):
        (tmp_path / "r_ai_kommentarer.json").write_text(json.dumps({"kommentarer": svar}), encoding="utf-8")
        kod, res, ut = _kor(tmp_path, capsys, "--ai-kommentar")
        assert kod == 1 and skal in ut, ut
        assert not [k for k in res["kontroller"] if k.get("ai_kommentar")]
        assert (tmp_path / "r_ai_uppdrag.json").exists()


def test_kommentar_foljer_inte_med_nar_arsredovisningen_andras(tmp_path, capsys):
    _kor(tmp_path, capsys, "--ai-kommentar")
    uppdrag = json.loads((tmp_path / "r_ai_uppdrag.json").read_text(encoding="utf-8"))
    svar = [{"id": a["id"], "kommentar": "Gammal kommentar."} for a in uppdrag["avvikelser"]]
    (tmp_path / "r_ai_kommentarer.json").write_text(json.dumps({"kommentarer": svar}), encoding="utf-8")
    ar = tmp_path / "ar.txt"
    ar.write_text(_dok(lang="1 100 000") + "\n", encoding="utf-8")  # filen är en annan
    main([str(ar), "--rapport", str(tmp_path / "r.xlsx"), "--ut", str(tmp_path / "k.json"), "--ai-kommentar"])
    ut = capsys.readouterr().out
    assert "hör inte till någon avvikelse" in ut and "Gammal kommentar." not in ut


def test_kommentar_pa_nagot_som_inte_avviker_tas_inte_med(tmp_path, capsys):
    _, res, _ = _kor(tmp_path, capsys, "--ai-kommentar")
    ar = tmp_path / "ar.txt"
    stammer = next(k for k in res["kontroller"] if k["status"] == "stammer")
    ident = kommentarer.nyckel(stammer, kommentarer.filhash(ar))
    (tmp_path / "r_ai_kommentarer.json").write_text(
        json.dumps({"kommentarer": [{"id": ident, "kommentar": "Ser bra ut."}]}), encoding="utf-8")
    _, res, ut = _kor(tmp_path, capsys, "--ai-kommentar")
    assert "hör inte till någon avvikelse" in ut
    assert not [k for k in res["kontroller"] if k.get("ai_kommentar")]
