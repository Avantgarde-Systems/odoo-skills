#!/usr/bin/env bash
# Run the tests of Odoo addons on several Odoo versions in parallel, each on a fresh database.
#
# Usage: test.sh <module[,module]> [versions]        for example: test.sh my_module "17 18 19 20"
#
# Needs a docker compose project (COMPOSE_FILE or the current directory) with a Postgres service "db" (user odoo)
# and one Odoo service per version named odoo17, odoo18, ... that mounts your addons. Environment:
#   ADDONS   addons path inside the Odoo containers, comma separated (default /mnt/extra-addons)
#   EXTRA    apps to install first without running their tests, e.g. EXTRA=sale_management,purchase
#   DB_USER  Postgres user (default odoo)
#
# The EXTRA apps are installed once into a template database per version, which is copied for every run (the
# template is rebuilt when the Odoo image changes). The tested modules are always installed from scratch.
# Made by Avantgarde Systems, MIT licence.
set -uo pipefail
mods=${1:?usage: test.sh <module[,module]> [versions]}
versions=${2:-"19 20"}
extra=${EXTRA:-base}
addons=${ADDONS:-/mnt/extra-addons}
dbuser=${DB_USER:-odoo}
logs=$(mktemp -d)
tags=$(sed 's/,/,\//g; s/^/\//' <<<"$mods")
opts="--stop-after-init --max-cron-threads=0 --without-demo=True --http-interface=127.0.0.1
      --addons-path=$addons,/usr/lib/python3/dist-packages/odoo/addons"
store=/var/lib/odoo/filestore

pg() { docker compose exec -T db "$@" >/dev/null 2>&1; }

template() { # version, template name, log file
  exec 9>"${TMPDIR:-/tmp}/$2.lock"
  flock 9
  docker compose exec -T db psql -U "$dbuser" -d postgres -Atc "select datname from pg_database where datistemplate" \
    | grep -qx "$2" && return 0
  pg dropdb -U "$dbuser" --if-exists --force "$2_new"
  docker compose run --rm --no-deps -T "odoo$1" odoo -d "$2_new" -i "$extra" $opts >"$3" 2>&1 || return 1
  docker compose run --rm --no-deps -T --entrypoint bash "odoo$1" \
    -c "mkdir -p $store/$2_new && rm -rf $store/$2 && mv $store/$2_new $store/$2" >>"$3" 2>&1 || return 1
  # Running Odoo servers connect to every database for their scheduled jobs; that blocks renaming and copying.
  pg psql -U "$dbuser" -d postgres -c "alter database \"$2_new\" is_template true allow_connections false" &&
    pg psql -U "$dbuser" -d postgres -c "select pg_terminate_backend(pid) from pg_stat_activity where datname = '$2_new'" &&
    pg psql -U "$dbuser" -d postgres -c "alter database \"$2_new\" rename to \"$2\""
}

run() {
  local v=$1 db="run$1_$$" image tpl code
  if [ "$v" = 17 ]; then # Odoo 17 loads a JS file without this header as a plain script: the web client stays blank.
    docker compose run --rm --no-deps -T --entrypoint bash "odoo$v" -c '
      bad=0
      for p in '"${addons//,/ }"'; do for m in '"${mods//,/ }"'; do
        [ -d "$p/$m/static/src" ] || continue
        for f in $(find "$p/$m/static/src" -name "*.js"); do
          head -c 300 "$f" | grep -q "@odoo-module" || { echo "missing /** @odoo-module **/ in $f"; bad=1; }
        done
      done; done
      exit $bad' >"$logs/$v.log" 2>&1 || { echo "JS module header check failed" >>"$logs/$v.log"; return 1; }
  fi
  image=$(docker compose images -q "odoo$v" 2>/dev/null | head -1)
  [ -n "$image" ] || image=$(docker image inspect -f '{{.Id}}' "docker.io/library/odoo:$v.0" 2>/dev/null)
  tpl="tpl${v}_$(md5sum <<<"$extra$image" | head -c 10)"
  (template "$v" "$tpl" "$logs/$v.template.log") || { echo "template failed, see $v.template.log" | tee -a "$logs/$v.log"; return 1; }
  (flock 9; docker compose exec -T db createdb -U "$dbuser" -T "$tpl" "$db" >>"$logs/$v.log" 2>&1) 9>"${TMPDIR:-/tmp}/$tpl.lock" || return 1
  docker compose run --rm --no-deps -T --entrypoint bash "odoo$v" -c "
    cp -r $store/$tpl $store/$db
    /entrypoint.sh odoo -d $db -i $mods --test-tags $tags $(tr '\n' ' ' <<<"$opts")
    code=\$?; rm -rf $store/$db; exit \$code" >>"$logs/$v.log" 2>&1
  code=$?
  pg dropdb -U "$dbuser" --if-exists --force "$db"
  return $code
}

docker compose up -d --wait db >/dev/null 2>&1
declare -A pids
for v in $versions; do run "$v" & pids[$v]=$!; done
status=0
for v in $versions; do
  wait "${pids[$v]}"; code=$?
  echo "== Odoo $v: exit $code"
  grep -E "^createdb:|missing /\*\* @odoo-module|header check failed" "$logs/$v.log"
  grep -v "addons directory" "$logs/$v.log" | grep -E " (WARNING|ERROR|CRITICAL) |tests in|failed,|Traceback"
  # A run without any executed test must not count as a success.
  grep -qE "[1-9][0-9]* tests in|of [1-9][0-9]* tests" "$logs/$v.log" || { echo "no tests were executed"; code=1; }
  [ "$code" -eq 0 ] || status=1
done
echo "logs: $logs"
exit $status
