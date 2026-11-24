#!/usr/bin/env bash
# Open copy of the joined database without the rows that need a CCDC licence (see README.md), lean build. Instead of copying the whole database and
# deleting (make_open_copy.sh), it creates an empty mofs_open with the same schema and copies only the open rows into it,
# then builds every key and index, so queries are as fast as on mofs_frameworks. mofs_frameworks is only read, so Ontop
# can keep running. The rules are those of open_copy_filter.sql. Logs hold counts, sizes and object names only.
#
# Run from the top folder of the paper code (about 2 to 3 hours plus about 4 hours for the rebuild of the query interface):
#   cd paper
#   PGHOST=/var/run/postgresql PGPORT=5433 nohup bash release_ext/open_copy/make_open_copy_lean.sh > results/open_copy_lean_run.log 2>&1 &
# Steps: 1 empty database with the schema (tables, views, functions; no indexes yet), 2 open rows,
# 3 keys, indexes and foreign keys, 4 query interface and ontology extension (stack.py install), 5 check, 6 dump.
# FROM_STEP=N resumes at step N. DROP_AFTER_DUMP=1 drops mofs_open once the dump is written and readable
# (mofs_open can be restored from the dump at any time).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="${SRC_DB:-mofs_frameworks}"; DST="${OPEN_DB:-mofs_open}"
REPO="${RELEASE_REPO:-..}"   # the folder that holds knowledge_graph/
OUT="${OUT_DIR:-results/open_copy_$(date +%Y%m%d)}"; WORK="$OUT/work"; mkdir -p "$WORK"
DUMP="${OPEN_DUMP:-$HOME/mofs_open_$(date +%Y%m%d).dump}"
FROM_STEP="${FROM_STEP:-1}"; JOBS="${JOBS:-4}"
EXP_CSD="${EXP_CSD:-83261}"; EXP_CORE="${EXP_CORE:-9828}"; EXP_OPEN="${EXP_OPEN:-2737}"
SKIP_SCHEMAS=(mofs_qa mofs_ext frozen_1027 twa_audit)   # rebuilt by stack.py (first two) or left out (copies of earlier work)
q() { psql -X -w -v ON_ERROR_STOP=1 -Atq "$@"; }
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$OUT/progress.txt"; }
# hides anything shaped like a CSD refcode (six capitals, two optional digits), except SQL words
mask() { perl -pe 's/\b(?!(?:SELECT|INSERT|CREATE|COMMIT|DELETE|UPDATE|EXISTS|VALUES|SCHEMA|COLUMN|RETURN|BIGINT|NOTICE|UNIQUE|STDOUT|PUBLIC|DETAIL|OPTION|ACCESS|BEFORE|COPY|ESCAPE)\b)[A-Z]{6}([0-9]{2})?\b/<REF>/g'; }
[ "$FROM_STEP" -le 1 ] || [ -s "$WORK/schema.dump" ] || { echo "no $WORK/schema.dump: set OUT_DIR to the folder of the first run"; exit 1; }
case "$DST" in mofs_frameworks|mofs_shared|mofs|"$SRC") echo "refusing to build into $DST"; exit 1;; esac
NOT_SKIPPED="$(printf "'%s'," "${SKIP_SCHEMAS[@]}")"; NOT_SKIPPED="${NOT_SKIPPED%,}"
say "lean open copy: $SRC -> $DST, from step $FROM_STEP; free on the database disk: $(df -h --output=avail "$(q -d postgres -c 'SHOW data_directory' 2>/dev/null || echo /)" 2>/dev/null | tail -1 | tr -d ' ')"

if [ "$FROM_STEP" -le 1 ]; then
  say "1/6 empty $DST with the schema of $SRC"
  [ "$(q -d postgres -c "SELECT count(*) FROM pg_database WHERE datname='$DST'")" = 0 ] \
    || { echo "$DST exists already. Drop it first (dropdb $DST) or set OPEN_DB."; exit 1; }
  IFS='|' read -r enc coll ctype prov icu <<< "$(q -d postgres -c "SELECT pg_encoding_to_char(encoding), datcollate, datctype,
      datlocprovider, coalesce(daticulocale, '') FROM pg_database WHERE datname='$SRC'")"
  if [ "$prov" = i ]; then createdb -w -T template0 -E "$enc" --lc-collate="$coll" --lc-ctype="$ctype" --locale-provider=icu --icu-locale="$icu" "$DST"
  else createdb -w -T template0 -E "$enc" --lc-collate="$coll" --lc-ctype="$ctype" "$DST"; fi
  excl=(); for s in "${SKIP_SCHEMAS[@]}"; do excl+=(-N "$s"); done
  pg_dump -w -Fc -s "${excl[@]}" -d "$SRC" -f "$WORK/schema.dump"
  pg_restore -l "$WORK/schema.dump" > "$WORK/schema.list"
  # objects that depend on the query interface cannot be made yet; the install of step 4 makes them as on the release
  pg_restore -v -w --section=pre-data -d "$DST" "$WORK/schema.dump" 2> "$WORK/pre_data_errors.txt" || true
  n_err="$(grep -c '^pg_restore: error:' "$WORK/pre_data_errors.txt" || true)"
  say "   schema made; $n_err objects not made (listed in $WORK/pre_data_errors.txt)"
  grep '^pg_restore: error:' "$WORK/pre_data_errors.txt" | mask | head -20 | tee -a "$OUT/progress.txt" || true
fi
if [ "$FROM_STEP" -le 2 ]; then
  say "2/6 copy the open rows (one snapshot of $SRC; stops without copying if the counts differ from the inventory)"
  n_full="$(q -d "$DST" -c "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE c.relkind='r' AND n.nspname NOT LIKE 'pg\_%' AND n.nspname<>'information_schema' AND pg_relation_size(c.oid) > 0")"
  [ "$n_full" = 0 ] || { echo "$DST already holds rows in $n_full tables: restart from step 1 (dropdb $DST)"; exit 1; }
  psql -X -w -v ON_ERROR_STOP=1 -v dst="$DST" -v work="$WORK" -v count_only=false \
       -v exp_csd="$EXP_CSD" -v exp_core="$EXP_CORE" -v exp_open="$EXP_OPEN" \
       -d "$SRC" -f "$HERE/open_copy_lean_export.sql" > "$OUT/copy.txt" 2>&1 || { grep -E 'ERROR|NOTICE|copy' "$OUT/copy.txt" | cut -c1-300 | mask | tail -12; exit 1; }
  grep -E "NOTICE|protected" "$OUT/copy.txt" | tee -a "$OUT/progress.txt"
  say "   $(grep -c '^COPY ' "$OUT/copy.txt") tables copied ($OUT/copy.txt lists the rows per table)"
  q -d "$DST" -c "DELETE FROM mofs_release.build_info WHERE key = 'open_copy';
     INSERT INTO mofs_release.build_info(key, value) VALUES ('open_copy', jsonb_build_object('made', now(),
       'from', '$SRC (release frozen at d1563f8)', 'removed', 'CSD entries and CSD-modified CoRE MOF 2025 entries'))"
fi
if [ "$FROM_STEP" -le 3 ]; then
  say "3/6 keys and indexes ($JOBS at a time), then foreign keys"
  grep -v ' FK CONSTRAINT ' "$WORK/schema.list" > "$WORK/post_data.list"
  pg_restore -w --section=post-data -L "$WORK/post_data.list" -j "$JOBS" -d "$DST" "$WORK/schema.dump" 2> "$WORK/post_data_errors.txt" || true
  n_err="$(grep -c '^pg_restore: error:' "$WORK/post_data_errors.txt" || true)"
  say "   indexes and keys made; $n_err errors"
  grep '^pg_restore: error:' "$WORK/post_data_errors.txt" | mask | head -20 | tee -a "$OUT/progress.txt" || true
  # foreign keys one by one: a key that the removed rows break is kept NOT VALID (declared, not checked on old rows),
  # which is the state the delete route (make_open_copy.sh) leaves; the list says which ones
  q -d "$SRC" -c "SELECT format('ALTER TABLE %s %I.%I ADD CONSTRAINT %I %s', CASE WHEN c.relkind = 'p' THEN '' ELSE 'ONLY' END,
                   n.nspname, c.relname, k.conname, pg_get_constraintdef(k.oid))
                 FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE k.contype = 'f' AND k.conparentid = 0 AND n.nspname NOT IN ($NOT_SKIPPED) ORDER BY 1" > "$WORK/foreign_keys.sql"
  : > "$WORK/foreign_keys_not_valid.txt"; n_fk=0
  fkname() { sed -E 's/^ALTER TABLE (ONLY )?([^ ]+) +ADD CONSTRAINT ([^ ]+).*/\2 \3/'; }
  while IFS= read -r fk; do
    n_fk=$((n_fk + 1))
    if ! q -d "$DST" -c "$fk" < /dev/null 2>/dev/null; then
      if q -d "$DST" -c "$fk NOT VALID" < /dev/null 2>> "$WORK/post_data_errors.txt"; then echo "$fk" | fkname | sed 's/^/NOT VALID /' >> "$WORK/foreign_keys_not_valid.txt"
      else echo "$fk" | fkname | sed 's/^/NOT MADE /' >> "$WORK/foreign_keys_not_valid.txt"; fi
    fi
  done < "$WORK/foreign_keys.sql"
  say "   $n_fk foreign keys; $(wc -l < "$WORK/foreign_keys_not_valid.txt") of them NOT VALID or not made:"
  tee -a "$OUT/progress.txt" < "$WORK/foreign_keys_not_valid.txt"
  # a schema-only dump carries no materialized view contents and no sequence positions: set them as on $SRC
  q -d "$SRC" -c "(SELECT format('REFRESH MATERIALIZED VIEW %I.%I', n.nspname, c.relname) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                 WHERE c.relkind = 'm' AND c.relispopulated AND n.nspname NOT IN ($NOT_SKIPPED) ORDER BY c.oid)
                 UNION ALL (SELECT format('SELECT setval(%L, %s, true)', format('%I.%I', schemaname, sequencename), last_value) FROM pg_sequences
                 WHERE last_value IS NOT NULL AND schemaname NOT IN ($NOT_SKIPPED))" > "$WORK/refresh.sql"
  while IFS= read -r line; do q -d "$DST" -c "$line" < /dev/null > /dev/null || say "   failed: $line"; done < "$WORK/refresh.sql"
  say "   $(grep -c REFRESH "$WORK/refresh.sql" || true) materialized views filled, $(grep -c setval "$WORK/refresh.sql" || true) sequences set"
  q -d "$DST" -c "ANALYZE"
  say "   $DST is now $(q -d postgres -c "SELECT pg_size_pretty(pg_database_size('$DST'))") before the query interface"
fi
if [ "$FROM_STEP" -le 4 ]; then
  say "4/6 query interface and ontology extension from $REPO (about 4 hours on the full database)"
  ( cd "$REPO/knowledge_graph" && git log -1 --format='   repo at %h %s' && python3 stack.py install --replace --dbname "$DST" ) \
    2>&1 | tee -a "$OUT/progress.txt"
  q -d "$DST" -c "ANALYZE"
  # objects that waited for the query interface (step 1): make them now, if any
  grep -oE 'from TOC entry [0-9]+' "$WORK/pre_data_errors.txt" 2>/dev/null | awk '{print $4}' | sort -u > "$WORK/pre_data_failed.ids" || true
  if [ -s "$WORK/pre_data_failed.ids" ]; then
    awk 'NR==FNR {want[$1";"]=1; next} ($1 in want)' "$WORK/pre_data_failed.ids" "$WORK/schema.list" > "$WORK/pre_data_failed.list"
    pg_restore -v -w --section=pre-data -L "$WORK/pre_data_failed.list" -d "$DST" "$WORK/schema.dump" 2> "$WORK/pre_data_retry.txt" || true
    say "   the $(wc -l < "$WORK/pre_data_failed.list") schema objects that waited: $(grep -c '^pg_restore: error:' "$WORK/pre_data_retry.txt" || true) still not made"
    grep '^pg_restore: error:' "$WORK/pre_data_retry.txt" | mask | head -20 | tee -a "$OUT/progress.txt" || true
  fi
fi
if [ "$FROM_STEP" -le 5 ]; then
  say "5/6 check (counts only) and the schema compared with $SRC"
  psql -X -w -v ON_ERROR_STOP=1 -d "$DST" -f "$HERE/open_copy_check.sql" > "$OUT/check.txt"
  parity="SELECT n.nspname||' '||CASE c.relkind WHEN 'r' THEN 'table' WHEN 'p' THEN 'partitioned table' WHEN 'v' THEN 'view'
            WHEN 'm' THEN 'materialized view' WHEN 'i' THEN 'index' WHEN 'I' THEN 'partitioned index' WHEN 'S' THEN 'sequence'
            ELSE c.relkind::text END||' '||c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
          WHERE n.nspname NOT LIKE 'pg\_%' AND n.nspname <> 'information_schema' AND n.nspname NOT IN ('frozen_1027','twa_audit')
            AND c.relkind IN ('r','p','v','m','i','I','S','f')
          UNION ALL SELECT n.nspname||' constraint '||k.contype::text||' '||c.relname||'.'||k.conname FROM pg_constraint k
            JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace
          WHERE n.nspname NOT LIKE 'pg\_%' AND n.nspname NOT IN ('frozen_1027','twa_audit') ORDER BY 1"
  q -d "$SRC" -c "$parity" | LC_ALL=C sort > "$WORK/objects_src.txt"; q -d "$DST" -c "$parity" | LC_ALL=C sort > "$WORK/objects_dst.txt"
  { echo; echo "5. schema objects (tables, views, indexes, keys) of $SRC missing in $DST, and extra ones (none expected)"
    echo "   $(wc -l < "$WORK/objects_src.txt") objects in $SRC, $(wc -l < "$WORK/objects_dst.txt") in $DST"
    LC_ALL=C comm -23 "$WORK/objects_src.txt" "$WORK/objects_dst.txt" | sed 's/^/   missing: /' | mask | head -40
    LC_ALL=C comm -13 "$WORK/objects_src.txt" "$WORK/objects_dst.txt" | sed 's/^/   extra:   /' | mask | head -40
    echo "   foreign keys NOT VALID or not made: $(wc -l < "$WORK/foreign_keys_not_valid.txt")"
    echo; echo "6. sizes"; echo "   $SRC $(q -d postgres -c "SELECT pg_size_pretty(pg_database_size('$SRC'))"), $DST $(q -d postgres -c "SELECT pg_size_pretty(pg_database_size('$DST'))")"
  } >> "$OUT/check.txt"
  cat "$OUT/check.txt"
fi
if [ "$FROM_STEP" -le 6 ]; then
  say "6/6 dump to $DUMP"
  pg_dump -w -Fc -Z zstd:3 -d "$DST" -f "$DUMP" 2> "$WORK/dump_errors.txt" || {
    grep -q zstd "$WORK/dump_errors.txt" && pg_dump -w -Fc -d "$DST" -f "$DUMP" || { cat "$WORK/dump_errors.txt"; exit 1; }; }
  sha256sum "$DUMP" | tee "$DUMP.sha256" | tee -a "$OUT/progress.txt"
  ls -lh "$DUMP" | tee -a "$OUT/progress.txt"
  if [ "${DROP_AFTER_DUMP:-0}" = 1 ]; then
    pg_restore -l "$DUMP" > /dev/null && dropdb -w "$DST" && say "   $DST dropped (DROP_AFTER_DUMP=1); restore it from $DUMP when needed"
  fi
fi
say "done. $OUT/check.txt and $OUT/progress.txt hold counts only."
