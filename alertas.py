"""Resumen por Telegram al terminar cada fecha de la Premier League.

Uso: python alertas.py [--ver] [--forzar]
Variables de entorno: TELEGRAM_TOKEN y TELEGRAM_CHAT_ID (no hacen falta con --ver).
"""
import argparse
import json
import os
import urllib.error
import urllib.request
from collections import Counter
from html import escape
from pathlib import Path

API = "https://fantasy.premierleague.com/api/"
ESTADO = Path(__file__).with_name("estado.json")
TOP = 5


def obtener(ruta):
    pedido = urllib.request.Request(API + ruta, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(pedido, timeout=30) as r:
        return json.load(r)


def enviar(texto):
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage"
    datos = {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": texto, "parse_mode": "HTML"}
    pedido = urllib.request.Request(url, json.dumps(datos).encode(),
                                    {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=30):
            pass
    except urllib.error.HTTPError as e:
        detalle = e.read().decode(errors="replace")
        raise SystemExit(f"Telegram rechazó el mensaje ({e.code}): {detalle}") from None


def ultima_fecha(eventos):
    """Última fecha terminada y con datos confirmados, o None."""
    return max((e["id"] for e in eventos if e["finished"] and e["data_checked"]), default=None)


def temporada(eventos):
    inicio = int(eventos[0]["deadline_time"][:4])
    return f"{inicio}-{(inicio + 1) % 100:02d}"


def calcular(partidos, fecha):
    """Por categoría: (acumulado hasta la fecha, sumado en la fecha)."""
    tablas = {c: (Counter(), Counter()) for c in ("favor", "contra", "goles", "asistencias", "ga")}

    def sumar(categoria, quien, cantidad, evento):
        if not cantidad:
            return
        total, en_fecha = tablas[categoria]
        total[quien] += cantidad
        if evento == fecha:
            en_fecha[quien] += cantidad

    for p in partidos:
        n = p["event"]
        if n is None or n > fecha or not p["finished"]:
            continue
        local, visita = p["team_h"], p["team_a"]
        sumar("favor", local, p["team_h_score"], n)
        sumar("contra", visita, p["team_h_score"], n)
        sumar("favor", visita, p["team_a_score"], n)
        sumar("contra", local, p["team_a_score"], n)
        for stat in p["stats"]:
            categoria = {"goals_scored": "goles", "assists": "asistencias"}.get(stat["identifier"])
            if categoria:
                for x in stat["h"] + stat["a"]:
                    sumar(categoria, x["element"], x["value"], n)
                    sumar("ga", x["element"], x["value"], n)
    return tablas


def ranking(total, en_fecha, nombres):
    orden = sorted(total, key=lambda k: (-total[k], nombres[k]))
    valores = [total[k] for k in orden]
    lineas = []
    for k in orden[:TOP]:
        extra = f" (+{en_fecha[k]})" if en_fecha.get(k) else ""
        lineas.append(f"{valores.index(total[k]) + 1}. {escape(nombres[k], quote=False)}  {total[k]}{extra}")
    if len(orden) > TOP:
        cortados = valores[TOP:].count(valores[TOP - 1])
        if cortados:
            lineas.append(f"…y {cortados} más con {valores[TOP - 1]}")
    return lineas


def armar_mensaje(base, partidos, fecha):
    equipos = {t["id"]: t["name"] for t in base["teams"]}
    jugadores = {j["id"]: f"{j['web_name']} ({equipos[j['team']]})" for j in base["elements"]}
    tablas = calcular(partidos, fecha)
    bloques = [f"⚽ <b>Premier League {temporada(base['events'])} – Fin de la fecha {fecha}</b>\n"
               "Acumulado de la temporada (+ en esta fecha)"]
    for titulo, categoria, nombres in (
        ("🔥 Equipos más goleadores", "favor", equipos),
        ("🥅 Equipos más goleados", "contra", equipos),
        ("👟 Goles", "goles", jugadores),
        ("🎯 Asistencias", "asistencias", jugadores),
        ("⭐ Goles + asistencias", "ga", jugadores),
    ):
        bloques.append("\n".join([f"<b>{titulo}</b>", *ranking(*tablas[categoria], nombres)]))
    return "\n\n".join(bloques)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Resumen de la Premier League por Telegram")
    ap.add_argument("--ver", action="store_true", help="mostrar el mensaje sin enviarlo")
    ap.add_argument("--forzar", action="store_true", help="enviar aunque ya se haya avisado")
    args = ap.parse_args(argv)

    base = obtener("bootstrap-static/")
    fecha = ultima_fecha(base["events"])
    if fecha is None:
        print("Todavía no terminó ninguna fecha.")
        return
    estado = {"temporada": temporada(base["events"]), "fecha": fecha}
    previo = json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
    ya_avisada = (previo.get("temporada") == estado["temporada"]
                  and previo.get("fecha", 0) >= fecha)
    if ya_avisada and not (args.ver or args.forzar):
        print(f"La fecha {fecha} ya fue avisada.")
        return

    texto = armar_mensaje(base, obtener("fixtures/"), fecha)
    if args.ver:
        print(texto)
        return
    enviar(texto)
    ESTADO.write_text(json.dumps(estado) + "\n")
    print(f"Aviso enviado: fecha {fecha}.")


if __name__ == "__main__":
    main()
