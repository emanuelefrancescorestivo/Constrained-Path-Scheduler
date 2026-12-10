#!/usr/bin/env bash
# Write the pilot's settings, deploy/hetzner/.env, for the first start (DECISIONS.md
# D181; docs/HETZNER.md, step 6). It asks three things (the domain, the address
# students write to, your name) and makes the two keys itself: the review page's and
# the one that seals students' links (D175). Then, each skipped with Enter (D234):
# the SMTP service that sends the two e-mails, and the Anthropic key for AI, typed
# here on the server so they never pass through a chat; the passwords and the key are
# not shown as they are typed nor printed after. Everything else keeps env.example's
# value and can be changed later with: nano deploy/hetzner/.env
#
# It never overwrites a .env that exists: the keys in it may already be in use.
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"
# A .env with nothing written in it yet (a server's first start used to copy env.example
# there, AUDIT 161) holds no key in use: it is replaced, and kept as .env.blank in case a
# line of it was changed by hand. One with a value the script writes is never touched.
blank=""
if [ -e .env ]; then
	if grep -qE '^(CPS_DOMAIN|CPS_CONTACT|CPS_CONTROLLER|CPS_ADMIN_TOKEN|CPS_SEAL_KEY|CPS_SMTP_PASSWORD|ANTHROPIC_API_KEY)=.' .env; then
		echo "deploy/hetzner/.env exists already; change it with: nano deploy/hetzner/.env" >&2
		exit 1
	fi
	blank=yes
fi

# A value as compose reads it from .env: in double quotes, with \ " and $ escaped, so
# a name such as D'Angelo or an address with a + arrives exactly as typed.
quoted() {
	local value=$1
	value=${value//\\/\\\\}
	value=${value//\"/\\\"}
	value=${value//\$/\$\$}
	printf '"%s"' "$value"
}

ask() { # ask <question> <variable>: again until something is typed
	local answer=""
	while [ -z "$answer" ]; do
		read -r -p "$1 " answer || { echo >&2; exit 1; }
		answer=$(printf '%s' "$answer" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')
	done
	printf -v "$2" '%s' "$answer"
}

ask "The domain the app will answer on (for example plan.yourname.eu):" domain
domain=${domain#http://}
domain=${domain#https://}
domain=${domain%%/*}
domain=${domain,,}
if ! [[ $domain =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]]; then
	echo "\"$domain\" is not a domain name such as plan.yourname.eu" >&2
	exit 1
fi
ask "The e-mail address students can write to about their data:" contact
ask "Your name, as the one who answers for the data:" controller

optional() { # optional <question> <variable> [silent]: Enter, or no more answers, leaves it empty
	local answer=""
	if [ "${3:-}" = silent ]; then
		read -r -s -p "$1 " answer || true
		echo >&2
	else
		read -r -p "$1 " answer || true
	fi
	answer=$(printf '%s' "$answer" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')
	printf -v "$2" '%s' "$answer"
}

declare -A value=(
	[CPS_DOMAIN]=$domain
	[CPS_CONTACT]=$(quoted "$contact")
	[CPS_CONTROLLER]=$(quoted "$controller")
	[CPS_ADMIN_TOKEN]=$(openssl rand -base64 24 | tr -d '/+=')
	[CPS_SEAL_KEY]=$(openssl rand -base64 32 | tr '+/' '-_')
)

echo
echo "Optional, Enter to skip each (or later: nano deploy/hetzner/.env)."
mail=off
optional "E-mail: your SMTP service's server, for example smtp-relay.brevo.com:" smtp_host
if [ -n "$smtp_host" ]; then
	if ! [[ $smtp_host =~ ^[A-Za-z0-9.-]+$ ]]; then
		echo "\"$smtp_host\" is not a server's name such as smtp-relay.brevo.com" >&2
		exit 1
	fi
	optional "Its port, 587 or 465 (Hetzner blocks 465 going out) [587]:" smtp_port
	smtp_port=${smtp_port:-587}
	if ! [[ $smtp_port =~ ^[0-9]{2,5}$ ]]; then
		echo "\"$smtp_port\" is not a port such as 587" >&2
		exit 1
	fi
	optional "Its user name:" smtp_user
	optional "Its password (not shown):" smtp_password silent
	ask "The sender, an address it lets you send from, for example Repetita <ciao@$domain>:" mail_from
	optional "Who delivers the e-mail, its company and country (for the privacy page):" mail_provider
	value[CPS_SMTP_HOST]=$smtp_host
	value[CPS_SMTP_PORT]=$smtp_port
	value[CPS_SMTP_USER]=$(quoted "$smtp_user")
	value[CPS_SMTP_PASSWORD]=$(quoted "$smtp_password")
	value[CPS_MAIL_FROM]=$(quoted "$mail_from")
	value[CPS_MAIL_PROVIDER]=$(quoted "$mail_provider")
	mail=on
fi
ai=off
optional "AI: your Anthropic API key, from platform.claude.com/settings/keys (not shown):" ai_key silent
if [ -n "$ai_key" ]; then
	case $ai_key in
	sk-ant-*) ;;
	*) echo "Note: Anthropic's API keys start with sk-ant-; try it on your review page." >&2 ;;
	esac
	optional "The most AI may spend a month, all students together, in US dollars [10]:" ai_cap
	ai_cap=${ai_cap:-10}
	if ! [[ $ai_cap =~ ^[0-9]+([.][0-9]+)?$ ]]; then
		echo "\"$ai_cap\" is not an amount such as 10" >&2
		exit 1
	fi
	value[ANTHROPIC_API_KEY]=$(quoted "$ai_key")
	value[CPS_AI_MONTHLY_CAP_USD]=$ai_cap
	ai=on
fi

umask 077 # the file holds the keys: readable by you alone
while IFS= read -r line || [ -n "$line" ]; do
	name=${line%%=*}
	if [[ $line == *=* && $name =~ ^[A-Z_]+$ && -v value[$name] ]]; then
		echo "$name=${value[$name]}"
	else
		printf '%s\n' "$line"
	fi
done <env.example >.env.new
if [ -n "$blank" ]; then
	mv .env .env.blank
	echo "deploy/hetzner/.env held nothing yet; it is kept as .env.blank and written anew." >&2
fi
mv .env.new .env
admin=${value[CPS_ADMIN_TOKEN]}
seal=${value[CPS_SEAL_KEY]}

cat <<EOF

Written: deploy/hetzner/.env (readable by you alone; Git ignores it).

Your review page will be https://$domain/admin/$admin
Keep that address, and this seal key, in your password manager:
  $seal

E-mail is $mail, AI is $ai. Once the app runs, try them on your review page:
  https://$domain/admin/$admin/checks
To change anything: nano deploy/hetzner/.env
Then start the app (docs/HETZNER.md, step 7):
  docker compose -f deploy/hetzner/compose.yaml up --detach --build --wait
EOF
