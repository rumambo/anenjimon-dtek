#!/bin/sh
# Публикация своих файлов из out/ в ветку data: sh relay/publish.sh "сообщение" путь…
#
# В ветку data пишут два воркфлоу (1551 и ДТЭК), и работают они одновременно. Поэтому берём свежую
# ветку и заменяем в ней только свои пути: иначе тот, кто закончил позже, вернул бы старые файлы
# другого. Если ветку успели обновить между чтением и записью — повторяем.
# Ветка — одна коммит-«фотография» без истории: она не растёт.
set -eu
msg=$1; shift
export GIT_AUTHOR_NAME="github-actions[bot]" GIT_AUTHOR_EMAIL="41898282+github-actions[bot]@users.noreply.github.com"
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
GIT_DIR=$(git rev-parse --absolute-git-dir); export GIT_DIR
GIT_INDEX_FILE=$(mktemp -u); export GIT_INDEX_FILE
trap 'rm -f "$GIT_INDEX_FILE"' EXIT
cd out
export GIT_WORK_TREE="$PWD"

for try in 1 2 3 4 5; do
    rm -f "$GIT_INDEX_FILE"
    old=$(git ls-remote origin refs/heads/data | cut -f1)
    if [ -n "$old" ]; then
        # ветку могли обновить уже после ls-remote — тогда этого коммита не будет, повторяем
        git fetch -q --depth=1 origin "$old" || { sleep 2; continue; }
        git read-tree "$old"
    fi
    for p in "$@"; do
        git rm -r -f -q --cached --ignore-unmatch -- "$p"
        if [ -e "$p" ]; then git add -A -f -- "$p"; fi
    done
    tree=$(git write-tree)
    if [ -n "$old" ] && [ "$tree" = "$(git rev-parse "$old^{tree}")" ]; then
        echo "Без изменений"
        exit 0
    fi
    commit=$(git commit-tree "$tree" -m "$msg, $(date -u +'%Y-%m-%d %H:%M:%S UTC')")
    if git push -q --force-with-lease="refs/heads/data:$old" origin "$commit:refs/heads/data"; then
        echo "Опубликовано: $commit"
        exit 0
    fi
    echo "Ветку data обновил другой запуск, попытка $try"
    sleep 2
done
echo "Не удалось опубликовать данные" >&2
exit 1
