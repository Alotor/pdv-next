#!/usr/bin/env bash
# spike 0.23: copy SRC's database and bucket to DST, database first, then objects,
# then check every object the copy's storage rows reference exists in the copy's bucket.
#   clone.sh SRC DST [--drop-after-dump OBJECT_ID]
# --drop-after-dump deletes one object from SRC's bucket between the dump and the
# bucket copy, as the storage clean-up could, to make the check fail on purpose.
set -euo pipefail
export LC_ALL=C
src=$1 dst=$2 drop=${4:-}
pg=penpotdev-infra-postgres-1 ws=penpot-devenv-ws5-main
srcb=${src//_/-} dstb=${dst//_/-}
psql() { docker exec -i "$pg" psql -U penpot -v ON_ERROR_STOP=1 -q "$@"; }
s3() { docker exec "$ws" bash -lc "aws --endpoint-url \"\$PENPOT_OBJECTS_STORAGE_S3_ENDPOINT\" $*"; }

t0=$(date +%s.%N)
psql -d postgres -c "CREATE DATABASE $dst"
docker exec "$pg" pg_dump -U penpot --no-owner "$src" | psql -d "$dst" >/dev/null
psql -d "$dst" -c "UPDATE devenv_meta SET value='$(date -Is)' WHERE key='created_at';
                   INSERT INTO devenv_meta VALUES ('cloned_from', '$src')"
t1=$(date +%s.%N)
if [ -n "$drop" ]; then
  key="${drop:0:2}/${drop:2:2}/$(echo "${drop:4}" | tr -d -)"
  s3 s3 rm "s3://$srcb/$key" >/dev/null
  echo "dropped $key from $srcb after the dump"
fi
s3 s3 mb "s3://$dstb" >/dev/null
s3 s3 sync --only-show-errors "s3://$srcb" "s3://$dstb"
t2=$(date +%s.%N)

# The check: every live storage row of the copy has its object in the copy's bucket.
missing=0
s3 s3 ls --recursive "s3://$dstb" | awk '{print $4}' | sort > /tmp/spike023-keys
while read -r id; do
  hex=$(echo "$id" | tr -d -)
  key="${hex:0:2}/${hex:2:2}/${hex:4}"
  grep -qx "$key" /tmp/spike023-keys || { echo "missing: $id ($key)"; missing=$((missing+1)); }
done < <(psql -d "$dst" -Atc "SELECT id FROM storage_object WHERE deleted_at IS NULL AND backend = 's3'")
t3=$(date +%s.%N)
printf 'dump %.1fs, bucket copy %.1fs, check %.1fs\n' "$(echo "$t1-$t0" | bc)" "$(echo "$t2-$t1" | bc)" "$(echo "$t3-$t2" | bc)"
if [ "$missing" -gt 0 ]; then echo "check failed: $missing objects missing"; exit 3; fi
echo "check passed: $(psql -d "$dst" -Atc "SELECT count(*) FROM storage_object WHERE deleted_at IS NULL") objects"
