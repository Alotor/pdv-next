#!/bin/bash
# $1 label, $2 checkout dir in the container, rest docker -v args
label=$1; dir=$2; shift 2
docker run --rm -u 1000:1000 -e HOME=/home/penpot -e CI=true "$@" --entrypoint bash penpotapp/devenv:latest -c "
cd $dir/frontend && start=\$(date +%s) && pnpm install --offline --frozen-lockfile --ignore-scripts --reporter=append-only 2>&1 | grep -iE 'EXDEV|copy|clone|hardlink|import|error|warn|Done' | head -8; echo \"$label: \$(( \$(date +%s) - start ))s\"
f=\$(readlink -f node_modules/.pnpm/node_modules/lodash/package.json 2>/dev/null || find node_modules/.pnpm -name package.json -path '*react-dom*' | head -1); stat -c '$label links=%h %n' \"\$f\"
grep -o '\"packageImportMethod\": *\"[a-z-]*\"\|\"storeDir\": *\"[^\"]*\"' node_modules/.modules.yaml"
