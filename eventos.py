#!/usr/bin/env python3
"""eventos: CLI chica de analitica de eventos web sobre ClickHouse (solo stdlib, habla HTTP)."""
import argparse
import json
import os
import random
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta

URL = os.environ.get("CLICKHOUSE_URL", "http://127.0.0.1:18123")

SCHEMA = """
CREATE TABLE IF NOT EXISTS eventos (
    ts          DateTime,
    usuario_id  UInt32,
    evento      LowCardinality(String),
    pagina      LowCardinality(String),
    latencia_ms UInt32
) ENGINE = MergeTree
PARTITION BY toYYYYMM(ts)
ORDER BY (evento, usuario_id, ts)
"""

PAGINAS = ["/", "/productos", "/producto/detalle", "/carrito", "/checkout", "/ayuda"]
# Embudo de compra: cada paso ocurre con cierta probabilidad si ocurrió el anterior.
EMBUDO = [("visita", 1.0), ("ver_producto", 0.6), ("agregar_carrito", 0.35), ("checkout", 0.6), ("compra", 0.7)]
PAGINA_DE = {"visita": "/", "ver_producto": "/producto/detalle", "agregar_carrito": "/carrito",
             "checkout": "/checkout", "compra": "/checkout"}


def query(sql, data=None, fmt="JSON"):
    """Ejecuta SQL. Si hay `data` se manda como cuerpo (para INSERT ... FORMAT)."""
    if data is None:
        body, url = sql.encode(), URL + "/?default_format=" + fmt
    else:
        body, url = data.encode(), URL + "/?query=" + urllib.request.quote(sql)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=60) as r:
            return r.read().decode()
    except urllib.error.HTTPError as e:
        sys.exit("Error de ClickHouse: " + e.read().decode().strip()[:300])
    except urllib.error.URLError as e:
        sys.exit(f"No pude conectar a {URL} ({e.reason}). ¿Está corriendo ./run_server.sh?")


def rows(sql):
    return json.loads(query(sql))["data"]


def tabla(filas, cols):
    if not filas:
        print("(sin resultados)")
        return
    ancho = [max(len(c), *(len(str(f[c])) for f in filas)) for c in cols]
    print("  ".join(c.ljust(w) for c, w in zip(cols, ancho)))
    print("  ".join("-" * w for w in ancho))
    for f in filas:
        print("  ".join(str(f[c]).ljust(w) for c, w in zip(cols, ancho)))


def generar_eventos(usuarios, dias, semilla, ahora=None):
    rnd = random.Random(semilla)
    inicio = (ahora or datetime.now()).replace(microsecond=0) - timedelta(days=dias)
    for uid in range(1, usuarios + 1):
        for _ in range(rnd.randint(1, 4)):  # sesiones por usuario
            t = inicio + timedelta(seconds=rnd.randint(0, dias * 86400 - 1))
            for paso, prob in EMBUDO:
                if rnd.random() > prob:
                    break
                t += timedelta(seconds=rnd.randint(5, 300))
                lat = int(rnd.lognormvariate(5.0, 0.7))
                yield {"ts": t.strftime("%Y-%m-%d %H:%M:%S"), "usuario_id": uid, "evento": paso,
                       "pagina": PAGINA_DE[paso], "latencia_ms": lat}
            if rnd.random() < 0.3:
                t += timedelta(seconds=rnd.randint(5, 120))
                yield {"ts": t.strftime("%Y-%m-%d %H:%M:%S"), "usuario_id": uid, "evento": "pagina_vista",
                       "pagina": rnd.choice(PAGINAS), "latencia_ms": int(rnd.lognormvariate(5.0, 0.7))}


def cmd_init(a):
    query(SCHEMA)
    if a.reset:
        query("TRUNCATE TABLE eventos")
    print("Tabla 'eventos' lista.")


def cmd_generar(a):
    query(SCHEMA)
    evs = list(generar_eventos(a.usuarios, a.dias, a.semilla))
    query("INSERT INTO eventos FORMAT JSONEachRow", "\n".join(json.dumps(e) for e in evs))
    print(f"Insertados {len(evs)} eventos de {a.usuarios} usuarios.")


def cmd_top(a):
    tabla(rows(f"""SELECT pagina, count() AS vistas, uniq(usuario_id) AS usuarios,
                   round(quantile(0.95)(latencia_ms)) AS p95_ms
                   FROM eventos GROUP BY pagina ORDER BY vistas DESC LIMIT {int(a.limite)}"""),
          ["pagina", "vistas", "usuarios", "p95_ms"])


def cmd_embudo(a):
    cond = ", ".join(f"evento = '{p}'" for p, _ in EMBUDO)
    filas = rows(f"""SELECT level, count() AS usuarios FROM (
                       SELECT usuario_id, windowFunnel({int(a.ventana_min) * 60})(ts, {cond}) AS level
                       FROM eventos GROUP BY usuario_id) GROUP BY level ORDER BY level""")
    llegaron = {int(f["level"]): int(f["usuarios"]) for f in filas}
    out, previo = [], None
    for i, (p, _) in enumerate(EMBUDO, 1):
        n = sum(v for k, v in llegaron.items() if k >= i)
        conv = "-" if previo is None else f"{100 * n / previo:.1f}%" if previo else "0.0%"
        out.append({"paso": p, "usuarios": n, "conv_vs_anterior": conv})
        previo = n
    tabla(out, ["paso", "usuarios", "conv_vs_anterior"])


def cmd_diario(a):
    tabla(rows(f"""SELECT toDate(ts) AS dia, uniq(usuario_id) AS usuarios_activos, count() AS eventos,
                   countIf(evento = 'compra') AS compras
                   FROM eventos WHERE ts >= now() - INTERVAL {int(a.dias)} DAY
                   GROUP BY dia ORDER BY dia"""),
          ["dia", "usuarios_activos", "eventos", "compras"])


def cmd_retencion(a):
    tabla(rows("""SELECT primer_dia, count() AS nuevos,
                  countIf(vuelve) AS volvieron,
                  round(100 * countIf(vuelve) / count(), 1) AS pct
                  FROM (SELECT usuario_id, min(toDate(ts)) AS primer_dia,
                               uniqExact(toDate(ts)) > 1 AS vuelve
                        FROM eventos GROUP BY usuario_id)
                  GROUP BY primer_dia ORDER BY primer_dia"""),
          ["primer_dia", "nuevos", "volvieron", "pct"])


def main(argv=None):
    p = argparse.ArgumentParser(prog="eventos", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init", help="crea la tabla"); s.add_argument("--reset", action="store_true"); s.set_defaults(f=cmd_init)
    s = sub.add_parser("generar", help="inserta eventos sintéticos")
    s.add_argument("--usuarios", type=int, default=2000); s.add_argument("--dias", type=int, default=14)
    s.add_argument("--semilla", type=int, default=42); s.set_defaults(f=cmd_generar)
    s = sub.add_parser("top", help="páginas más vistas con p95 de latencia"); s.add_argument("--limite", type=int, default=10); s.set_defaults(f=cmd_top)
    s = sub.add_parser("embudo", help="embudo de compra con windowFunnel"); s.add_argument("--ventana-min", type=int, default=60); s.set_defaults(f=cmd_embudo)
    s = sub.add_parser("diario", help="usuarios activos y compras por día"); s.add_argument("--dias", type=int, default=14); s.set_defaults(f=cmd_diario)
    s = sub.add_parser("retencion", help="% de usuarios que vuelven otro día"); s.set_defaults(f=cmd_retencion)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
