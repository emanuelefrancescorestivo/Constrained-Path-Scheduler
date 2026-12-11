#!/usr/bin/env bash
# Put `main` live on the pilot's server (DECISIONS.md D75). GitHub's Deploy workflow
# runs it over SSH after CI passes, with a key that may run this script and nothing
# else (docs/HETZNER.md, step 8), and names the commit CI passed on: that commit goes
# live, not a newer one merged while CI ran (AUDIT 173). The key's forced command
# hands that name over as SSH_ORIGINAL_COMMAND; anything that is not a commit of
# `main` is ignored, and the newest `main` goes live, as it does when you run it by
# hand on the server: /srv/study-plan/deploy/hetzner/deploy.sh
#
# It builds the new image, starts it, and waits until the app answers /health; if
# it does not within three minutes, it fails, and so does the workflow (GitHub then
# e-mails you). The data volume is never touched.
#
# Everything is inside main(), called on the last line, so bash has read the whole
# file before `git reset` replaces it with the new version.
set -euo pipefail

main() {
	cd "$(dirname "$(readlink -f "$0")")/../.."
	git fetch --quiet origin main
	local asked="${SSH_ORIGINAL_COMMAND:-${1:-}}" commit=origin/main
	if [[ "$asked" =~ ^[0-9a-f]{40}$ ]] && git merge-base --is-ancestor "$asked" origin/main 2>/dev/null; then
		commit="$asked"
	fi
	git reset --quiet --hard "$commit"
	docker compose -f deploy/hetzner/compose.yaml up --detach --build --remove-orphans --wait --wait-timeout 180
	docker image prune --force >/dev/null
	echo "study-plan: $(git log -1 --format='%h %s') is live"
}

main "$@"
