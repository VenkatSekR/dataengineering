#!/usr/bin/env bash
cd "$(dirname "$0")"
./run.sh stop
printf '\n'
read -r -p "Press Return to close this window... "
