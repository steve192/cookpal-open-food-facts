#!/usr/bin/env bash
# Puts the finished files into the one release of this repository and removes the last ones.
# Usage: ./publish.sh <folder>. Needs gh, signed in, and GITHUB_REPOSITORY=owner/name.
set -euo pipefail

release=data
folder=$1
manifest=products.json
products=$(jq -r .file "$folder/$manifest")

assets() { gh api "repos/$GITHUB_REPOSITORY/releases/tags/$release" --jq ".assets[] | $1"; }
digest() { assets "select(.name == \"$1\") | .digest"; }
expected() { echo "sha256:$(sha256sum "$folder/$1" | cut -d' ' -f1)"; }

upload() {
    gh release upload "$release" "$folder/$1" --clobber --repo "$GITHUB_REPOSITORY"
    if [ "$(digest "$1")" != "$(expected "$1")" ]; then
        echo "$1 did not arrive as it is here" >&2
        exit 1
    fi
}

releases=$(gh api "repos/$GITHUB_REPOSITORY/releases" --jq '.[].tag_name')
if [ -z "$releases" ]; then
    gh release create "$release" --repo "$GITHUB_REPOSITORY" --title "Data" --notes "" >/dev/null
elif [ "$releases" != "$release" ]; then
    echo "Expected no release but '$release', found: $releases" >&2
    exit 1
fi

# The manifest comes second: until then it names the last products, which are still there.
if [ "$(digest "$products")" != "$(expected "$products")" ]; then upload "$products"; fi
upload "$manifest"

gh release edit "$release" --repo "$GITHUB_REPOSITORY" --notes-file - >/dev/null <<NOTES
$(jq -r '"\(.products) products, from the Open Food Facts export of \(.exported)."' "$folder/$manifest")

Data from [Open Food Facts](https://world.openfoodfacts.org), available under the
[Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).
NOTES

for id in $(assets "select(.name != \"$products\" and .name != \"$manifest\") | .id"); do
    gh api --method DELETE "repos/$GITHUB_REPOSITORY/releases/assets/$id"
done
echo "Published."
