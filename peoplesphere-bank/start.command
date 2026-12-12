#!/usr/bin/env bash
cd "$(dirname "$0")"
./run.sh start
printf '\n'
read -r -p "Press Return to close this window... "
