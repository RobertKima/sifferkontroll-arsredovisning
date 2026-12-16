"""S1: två följder som stämmer i lika många kolumner väljs efter rubriken (pilotfynd 2026-12-16).

En resultaträkning där delsumman för de finansiella posterna är 1 kr fel i jämförelseåret och årets kolumn är noll
utom en post. Förut prövades delsumman då mot en rad för mycket (Rörelseresultat) och gav differensen 4 999, och
Resultat efter finansiella poster fick följdfelet -5 000. Påhittade belopp, inga verkliga årsredovisningar."""
from sifferkontroll.kontroller.summor import kontrollera_tabell


def _rad(nr, text, i_ar=None, i_fjol=None, summaord=None, typ="belopp"):
    celler = [] if typ == "rubrik" else [{"kolumn": 0, "varde": i_ar, "osaker": False},
                                         {"kolumn": 1, "varde": i_fjol, "osaker": False}]
    return {"nr": nr, "typ": typ, "text": text, "summaord": summaord, "sida": 4, "celler": celler}


def _tabell(delsumma_fjol):
    rader = [_rad(1, "Rörelsens kostnader", typ="rubrik"),
             _rad(2, "Övriga externa kostnader", 0, -7000),
             _rad(3, "", 0, -7000, "svag"),
             _rad(4, "Rörelseresultat", 0, -7000, "svag"),
             _rad(5, "Resultat från finansiella poster", typ="rubrik"),
             _rad(6, "Resultat från övriga värdepapper", 0, 30000),
             _rad(7, "Övriga ränteintäkter och liknande resultatposter", 650, 4000),
             _rad(8, "Räntekostnader och liknande resultatposter", 0, -160000),
             _rad(9, "", 650, delsumma_fjol, "svag"),
             _rad(10, "Resultat efter finansiella poster", 650, delsumma_fjol - 7000, "svag")]
    return {"id": "t1", "enhet": "kr", "kolumner": [{"index": 0, "namn": "2026"}, {"index": 1, "namn": "2025"}],
            "rader": rader}


def _kor(delsumma_fjol):
    res = kontrollera_tabell({"id": "a1", "typ": "resultatrakning"}, _tabell(delsumma_fjol))
    return {(k["rad"], k["kolumn"]): k for k in res}


def test_delsumman_provas_mot_sina_egna_rader_nar_den_ar_en_krona_fel():
    res = _kor(-126001)
    fel = [k for k in res.values() if k["status"] == "avviker"]
    assert [(k["rad"], k["kolumn"], k["rader"], k["differens"]) for k in fel] == [(9, 1, [6, 7, 8], -1)], fel
    assert res[(10, 1)]["status"] == "stammer" and res[(10, 1)]["rader"] == [4, 9]


def test_ratt_delsumma_stammer_i_bada_kolumnerna():
    res = _kor(-126000)
    assert not [k for k in res.values() if k["status"] == "avviker"]
    assert res[(9, 1)]["rader"] == [6, 7, 8] and res[(10, 1)]["rader"] == [4, 9]
