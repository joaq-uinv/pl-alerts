import json

import pytest

import alertas


def partido(fecha, local, gl, gv, visita, goles=(), asist=(), finished=True):
    def lista(pares):
        return [{"element": e, "value": v} for e, v in pares]

    return {
        "event": fecha, "finished": finished, "team_h": local, "team_a": visita,
        "team_h_score": gl, "team_a_score": gv,
        "stats": [
            {"identifier": "goals_scored", "h": lista(goles), "a": []},
            {"identifier": "assists", "h": [], "a": lista(asist)},
        ],
    }


def evento(n, finished=True, checked=True):
    return {"id": n, "finished": finished, "data_checked": checked,
            "deadline_time": "2026-08-21T17:30:00Z"}


BASE = {
    "events": [evento(1), evento(2), evento(3, checked=False), evento(4, finished=False)],
    "teams": [{"id": 1, "name": "Uno"}, {"id": 2, "name": "Dos & Cía"}],
    "elements": [{"id": 10, "web_name": "Diez", "team": 1},
                 {"id": 20, "web_name": "Veinte", "team": 2}],
}
PARTIDOS = [
    partido(1, 1, 3, 1, 2, goles=[(10, 2)], asist=[(20, 1)]),
    partido(2, 2, 0, 1, 1, goles=[(10, 1)]),
    partido(3, 1, 9, 9, 2, goles=[(20, 9)]),
    partido(None, 1, None, None, 2, finished=False),
]


def test_ultima_fecha_exige_datos_confirmados():
    assert alertas.ultima_fecha(BASE["events"]) == 2
    assert alertas.ultima_fecha([evento(1, finished=False)]) is None


def test_acumula_hasta_la_fecha_y_separa_lo_de_la_fecha():
    t = alertas.calcular(PARTIDOS, 2)
    assert t["favor"] == ({1: 4, 2: 1}, {1: 1})
    assert t["contra"] == ({1: 1, 2: 4}, {2: 1})
    assert t["goles"] == ({10: 3}, {10: 1})
    assert t["asistencias"] == ({20: 1}, {})
    assert t["ga"] == ({10: 3, 20: 1}, {10: 1})


def test_ranking_comparte_puesto_y_avisa_empates_cortados():
    nombres = {i: f"J{i}" for i in range(1, 8)}
    lineas = alertas.ranking({1: 9, 2: 5, 3: 5, 4: 2, 5: 1, 6: 1, 7: 1}, {2: 2}, nombres)
    assert lineas == ["1. J1  9", "2. J2  5 (+2)", "2. J3  5", "4. J4  2",
                      "5. J5  1", "…y 2 más con 1"]


def test_mensaje_escapa_html():
    texto = alertas.armar_mensaje(BASE, PARTIDOS, 2)
    assert "Fin de la fecha 2" in texto
    assert "Dos &amp; Cía  4 (+1)" in texto
    assert "Diez (Uno)  3 (+1)" in texto


@pytest.fixture
def entorno(monkeypatch, tmp_path):
    enviados = []
    monkeypatch.setattr(alertas, "ESTADO", tmp_path / "estado.json")
    monkeypatch.setattr(alertas, "obtener",
                        lambda ruta: BASE if "bootstrap" in ruta else PARTIDOS)
    monkeypatch.setattr(alertas, "enviar", enviados.append)
    return enviados


def test_avisa_una_sola_vez_salvo_forzar(entorno):
    alertas.main([])
    alertas.main([])
    assert len(entorno) == 1
    alertas.main(["--forzar"])
    assert len(entorno) == 2


def test_temporada_nueva_vuelve_a_avisar(entorno):
    alertas.ESTADO.write_text(json.dumps({"temporada": "2025-26", "fecha": 38}))
    alertas.main([])
    assert len(entorno) == 1


def test_si_falla_el_envio_no_guarda_estado(entorno, monkeypatch):
    def falla(_):
        raise RuntimeError("sin red")
    monkeypatch.setattr(alertas, "enviar", falla)
    with pytest.raises(RuntimeError):
        alertas.main([])
    assert not alertas.ESTADO.exists()


def test_ver_no_envia_ni_guarda(entorno, capsys):
    alertas.main(["--ver"])
    assert entorno == [] and not alertas.ESTADO.exists()
    assert "fecha 2" in capsys.readouterr().out
