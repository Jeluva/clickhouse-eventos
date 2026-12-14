# clickhouse-eventos

CLI chica de analítica de eventos web sobre **ClickHouse**. Es un **proyecto de práctica** para mi portfolio: no es un producto ni está pensado para producción.

Genera eventos sintéticos (visitas, carrito, compra) y los consulta con SQL de ClickHouse. No hay dependencias de Python: `eventos.py` habla con el servidor por HTTP usando solo la librería estándar.

## Qué hace

| Comando | Qué muestra | Función de ClickHouse que usa |
|---|---|---|
| `init [--reset]` | Crea (o vacía) la tabla `eventos` | `MergeTree`, partición mensual, `LowCardinality` |
| `generar` | Inserta eventos sintéticos reproducibles (`--usuarios`, `--dias`, `--semilla`) | `INSERT ... FORMAT JSONEachRow` |
| `top` | Páginas más vistas, usuarios únicos y p95 de latencia | `uniq`, `quantile(0.95)` |
| `embudo` | Embudo visita → ver producto → carrito → checkout → compra, con conversión por paso | `windowFunnel` |
| `diario` | Usuarios activos, eventos y compras por día | `uniq`, `countIf` |
| `retencion` | % de usuarios que vuelven en otro día, por día de primera visita | `uniqExact`, `min` |

Los datos son inventados por un generador aleatorio con semilla; los números no significan nada real.

## Cómo correrlo

Necesitás Python 3 y el binario `clickhouse` en el PATH (<https://clickhouse.com/docs/install>).

```sh
./run_server.sh &            # servidor local: HTTP 18123, datos en ./data
python3 eventos.py init --reset
python3 eventos.py generar --usuarios 2000 --dias 14
python3 eventos.py top
python3 eventos.py embudo --ventana-min 60
python3 eventos.py diario --dias 7
python3 eventos.py retencion
```

Para apuntar a otro servidor: `CLICKHOUSE_URL=http://host:8123 python3 eventos.py top`.

Test del generador (no necesita servidor): `python3 -m unittest discover tests`.

## Notas

- Probado con ClickHouse 26.9 en Linux arm64.
- `config.xml` es una configuración mínima de desarrollo (solo escucha en 127.0.0.1, usuario `default` sin contraseña).
- La retención es simple (¿volvió algún otro día?), no una cohorte por semanas.
