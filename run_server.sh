#!/bin/sh
# Levanta ClickHouse local (puertos 18123 HTTP / 19000 nativo), datos en ./data
cd "$(dirname "$0")" && exec clickhouse server --config-file=config.xml
