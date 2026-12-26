#!/bin/sh
# Autostart for the sender as a systemd service (root, or the user "dualsense" with --user) - instead of an own autostart
# as a normal user, who has no access to /dev/hidraw (rumble: "no permission") or to the low-latency mode.
#
#   doas ./install-service.sh                     sender arguments: --config sender.toml (the file next to the script)
#   doas ./install-service.sh 192.168.1.4 --key X  your own sender arguments (the key goes to the environment file)
#   doas ./install-service.sh --own-root ...      make root the owner of the sender code (see below)
#   doas ./install-service.sh --user ...          run as the system user "dualsense" instead of root (docs/PRIVILEGES.md)
#   doas ./install-service.sh --allow-insecure ...  install even though another user can change the code (not recommended)
#   doas ./install-service.sh --remove            remove the service
#
# Security (docs/SECURITY.md):
# - the key from --key does not go to ExecStart (any user can see it in ps / /proc/PID/cmdline), only to
#   /etc/dualsense-sender.env (0600, root) as PADKEY;
# - the service has systemd restrictions (NoNewPrivileges, a read-only file system outside the repository...);
# - the service runs as root while the code sits in an ordinary user's folder: that user (and any program of theirs) can
#   change the code that runs as root. --own-root hands the repository to root (the update from the window keeps working -
#   git pull then runs as root; run ./setup-update-key.sh through doas in that case). It also needs every folder above the
#   repository to be root's and not writable by others: in /home/USER the user could simply rename the repository and put
#   their own in its place. --own-root refuses such a place and tells how to move the repository (e.g. to /opt).
#   A plain install refuses such a repository too (code owned by another user, or a folder above it that others can
#   change): the documented way is a clone by root in /opt. --allow-insecure installs anyway, with a warning.
#
# Log: journalctl -u dualsense-sender
# Tests: ROOT=directory - the files go under ROOT, the service is not started.
set -eu
NAME=dualsense-sender
DIR=$(cd "$(dirname "$0")" && pwd -P)    # -P: no symbolic link in the path that ends up in the unit
ROOT=${ROOT:-}
UNIT="$ROOT/etc/systemd/system/$NAME.service"
RB_UNIT="$ROOT/etc/systemd/system/$NAME-rollback.service"    # OnFailure= of the service: undoes an update that keeps failing
RB_DIR="$ROOT/usr/local/lib/$NAME"                            # the rollback script: a root copy outside the repository
ENVF="$ROOT/etc/$NAME.env"
REPO=$(cd "$DIR/.." && pwd -P)
SVC_USER=dualsense                                            # --user: the service's own user and group
DROPIN="$ROOT/etc/systemd/system/$NAME.service.d/10-user.conf"
UDEV="$ROOT/etc/udev/rules.d/99-$NAME.rules"
DBUS="$ROOT/etc/dbus-1/system.d/$NAME.conf"

live() { [ -z "$ROOT" ]; }           # a real install (not a test run)
# The owner a safe folder may have: root; a test run may name its own user (SAFE_UID), a real install never.
if live; then SAFE_UID=0; else SAFE_UID=${SAFE_UID:-0}; fi

# Print the first folder above $1 that someone other than root can change (not root's, or writable by the group / others);
# nothing when the whole chain up to / is safe. Such a folder lets its owner swap the repository for their own code.
unsafe_parent() {
	d=$(dirname "$1")
	while :; do
		read -r uid perm <<-EOF
		$(stat -c '%u %a' "$d")
		EOF
		if { [ "$uid" -ne 0 ] && [ "$uid" -ne "$SAFE_UID" ]; } || [ $(( 0$perm & 022 )) -ne 0 ]; then
			printf '%s\n' "$d"
			return
		fi
		[ "$d" = / ] && return
		d=$(dirname "$d")
	done
}

if live; then
	if [ "$(id -u)" -ne 0 ]; then
		echo "Run as root: doas $0 with the same arguments" >&2
		exit 1
	fi
	if [ ! -d /run/systemd/system ]; then
		echo "This system does not run systemd - the sender service needs systemd." >&2
		exit 1
	fi
fi

# udev and D-Bus read their files again; the nodes of pads already connected get the new owner
reload_system() {
	live || return 0
	udevadm control --reload || true
	udevadm trigger --subsystem-match=input --subsystem-match=hidraw --subsystem-match=leds \
		--subsystem-match=rfkill --subsystem-match=misc || true
	systemctl reload dbus || true
}

# Remove what --user installed (also on a later install without it). The user stays: it may own the repository.
remove_user_mode() {
	[ -e "$DROPIN" ] || [ -e "$UDEV" ] || [ -e "$DBUS" ] || return 0
	rm -f "$DROPIN" "$UDEV" "$DBUS"
	rmdir "$(dirname "$DROPIN")" 2>/dev/null || true      # kept when it holds your own overrides
	reload_system
}

create_user() {
	if id "$SVC_USER" >/dev/null 2>&1; then
		if [ "$(id -u "$SVC_USER")" -ge 1000 ]; then
			echo "A regular user named $SVC_USER exists - --user needs a system user of that name." >&2
			exit 1
		fi
	elif command -v useradd >/dev/null 2>&1; then
		useradd --system --user-group --no-create-home --home-dir "/var/lib/$NAME" --shell /usr/sbin/nologin "$SVC_USER"
	else                                                   # busybox (Alpine, postmarketOS)
		addgroup -S "$SVC_USER" 2>/dev/null || true
		adduser -S -D -H -h "/var/lib/$NAME" -s /sbin/nologin -G "$SVC_USER" "$SVC_USER"
	fi
}

if [ "${1:-}" = "--remove" ]; then
	live && { systemctl disable --now "$NAME" || true; }
	rm -f "$UNIT" "$RB_UNIT" "$ENVF" "$RB_DIR/rollback.py"
	rmdir "$RB_DIR" 2>/dev/null || true
	remove_user_mode
	live && systemctl daemon-reload
	echo "Removed the $NAME service"
	exit 0
fi

OWN_ROOT=0
USER_MODE=0
ALLOW_INSECURE=0
while :; do
	case ${1:-} in
		--own-root) OWN_ROOT=1; shift ;;
		--user) USER_MODE=1; shift ;;
		--allow-insecure) ALLOW_INSECURE=1; shift ;;
		*) break ;;
	esac
done

if [ $OWN_ROOT -eq 1 ] && [ $USER_MODE -eq 1 ]; then
	echo "--own-root and --user exclude each other: the repository belongs either to root or to $SVC_USER." >&2
	exit 1
fi

if [ $# -eq 0 ]; then
	if [ -f "$DIR/sender.toml" ]; then
		set -- --config "$DIR/sender.toml"
	else
		echo "Missing $DIR/sender.toml - copy sender.example.toml to sender.toml (set host) or pass arguments," >&2
		echo "e.g.: doas $0 192.168.1.4" >&2
		exit 1
	fi
fi

# The folder goes into the unit unquoted (WorkingDirectory, the script path, ReadWritePaths) - safe characters only.
case $REPO in
	*[!A-Za-z0-9/._+:-]*)
		echo "The sender folder has a space or a special character: $DIR" >&2
		echo "Move the repository to a folder with a plain name (e.g. ~/controller-udp-bridge) and run the script again." >&2
		exit 1 ;;
esac

BAD_PARENT=$(unsafe_parent "$REPO")
if [ $OWN_ROOT -eq 1 ] && [ -n "$BAD_PARENT" ]; then
	echo "--own-root is not enough here: $BAD_PARENT can be changed by a user other than root, so the repository" >&2
	echo "could be replaced by their own code. Move it to a root folder and install from there:" >&2
	echo "  doas mkdir -p /opt && doas mv $REPO /opt/ && cd /opt/$(basename "$REPO")/sender && doas ./install-service.sh --own-root ..." >&2
	exit 1
fi
if [ $USER_MODE -eq 1 ] && [ -n "$BAD_PARENT" ] && [ $ALLOW_INSECURE -eq 0 ]; then
	echo "Refusing to install: $BAD_PARENT can be changed by a user other than root, so the repository could be replaced" >&2
	echo "by their own code. Move it to a root folder and install from there:" >&2
	echo "  doas mkdir -p /opt && doas mv $REPO /opt/ && cd /opt/$(basename "$REPO")/sender && doas ./install-service.sh --user ..." >&2
	exit 1
fi
# Who else can change the code (a plain install): the repository's owner when it is not root, a folder above it, or a
# repository folder writable by the group / others. Empty = only root can.
EXPOSED=
if [ $OWN_ROOT -eq 0 ] && [ $USER_MODE -eq 0 ]; then
	if [ -n "$BAD_PARENT" ]; then
		EXPOSED=$BAD_PARENT
	else
		read -r r_uid r_perm <<-EOF
		$(stat -c '%u %a' "$REPO")
		EOF
		if { [ "$r_uid" -ne 0 ] && [ "$r_uid" -ne "$SAFE_UID" ]; } || [ $(( 0$r_perm & 022 )) -ne 0 ]; then
			EXPOSED=$REPO
		fi
	fi
fi
if [ -n "$EXPOSED" ] && [ $ALLOW_INSECURE -eq 0 ]; then
	echo "Refusing to install: the service runs as root, but $EXPOSED can be changed by another user (owner:" \
		"$(stat -c %U "$EXPOSED")) - they (and any program of theirs) could run their own code as root." >&2
	echo "Clone the repository as root into /opt and install from there:" >&2
	echo "  doas git clone https://github.com/matt400/controller-udp-bridge /opt/controller-udp-bridge" >&2
	echo "  cd /opt/controller-udp-bridge/sender && doas cp sender.example.toml sender.toml && doas ./install-service.sh" >&2
	echo "or move this one there: doas mv $REPO /opt/ and run doas ./install-service.sh --own-root ... from /opt." >&2
	echo "To install here anyway (not recommended): doas $0 --allow-insecure ..." >&2
	exit 1
fi

# Arguments (e.g. a key with a space, a quote, $ or %) follow the ExecStart rules: each word in "...", \ and " preceded by \,
# % as %%, $ as $$.
dq() { printf '"%s"' "$(printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/%/%%/g' -e 's/\$/$$/g')"; }
# A value in the systemd environment file: in "...", with \ " $ and ` preceded by \ (literally, no variable expansion).
eq() { printf '"%s"' "$(printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/\$/\\$/g' -e 's/`/\\`/g')"; }
NL='
'
ARGS=
KEY=
HAS_KEY=0
NEXT_KEY=0
for a in "$@"; do
	case $a in
		*"$NL"*) echo "An argument with a newline is not supported" >&2; exit 1 ;;
	esac
	if [ $NEXT_KEY -eq 1 ]; then
		KEY=$a; HAS_KEY=1; NEXT_KEY=0; continue
	fi
	case $a in
		--key) NEXT_KEY=1; continue ;;
		--key=*) KEY=${a#--key=}; HAS_KEY=1; continue ;;
	esac
	ARGS="${ARGS:+$ARGS }$(dq "$a")"
done
if [ $NEXT_KEY -eq 1 ]; then
	echo "--key without a value" >&2
	exit 1
fi

mkdir -p "$ROOT/etc/systemd/system"
if [ $HAS_KEY -eq 1 ]; then
	(umask 077; printf 'PADKEY=%s\n' "$(eq "$KEY")" > "$ENVF")
	chmod 600 "$ENVF"
	echo "HMAC key stored in $ENVF (0600), not in ExecStart (which is visible in ps)"
else
	rm -f "$ENVF"
fi
# substitution without sed: the arguments may contain |, & and \ (special characters for sed)
render() {
	U_DIR=$DIR U_REPO=$REPO U_ARGS=$ARGS awk '
		function rep(s, a, b,   out, i) {
			out = ""
			while ((i = index(s, a)) > 0) { out = out substr(s, 1, i - 1) b; s = substr(s, i + length(a)) }
			return out s
		}
		{ print rep(rep(rep($0, "@ARGS@", ENVIRON["U_ARGS"]), "@DIR@", ENVIRON["U_DIR"]), "@REPO@", ENVIRON["U_REPO"]) }
	' "$1" > "$2"
}
render "$DIR/service/$NAME.service" "$UNIT"
chmod 600 "$UNIT"
# the rollback: a copy of the script that an update cannot change (the repository's one may be the broken new version)
mkdir -p "$RB_DIR"
cp "$DIR/service/rollback.py" "$RB_DIR/rollback.py"
chmod 644 "$RB_DIR/rollback.py"
live && chown 0:0 "$RB_DIR/rollback.py"
render "$DIR/service/$NAME-rollback.service" "$RB_UNIT"
chmod 644 "$RB_UNIT"
# the configuration file may contain the HMAC key - owner only (the service reads it as root); never through a symbolic
# link, which would let the folder's owner change the mode of any file
[ -f "$DIR/sender.toml" ] && [ ! -L "$DIR/sender.toml" ] && chmod go-rwx "$DIR/sender.toml"
if [ $USER_MODE -eq 1 ]; then
	mkdir -p "$(dirname "$DROPIN")" "$(dirname "$UDEV")" "$(dirname "$DBUS")"
	cp "$DIR/service/$NAME-user.conf" "$DROPIN"
	cp "$DIR/service/99-$NAME.rules" "$UDEV"
	cp "$DIR/service/$NAME-dbus.conf" "$DBUS"
	chmod 644 "$DROPIN" "$UDEV" "$DBUS"
	if live; then
		create_user
		chown -hR "$SVC_USER:$SVC_USER" "$REPO"
		chmod -R go-w "$REPO"
		if ! su -s /bin/sh -c "test -r '$DIR/sender_controller.py'" "$SVC_USER"; then
			echo "The user $SVC_USER cannot read $DIR - move the repository to /opt and install again." >&2
			exit 1
		fi
	fi
	reload_system
	echo "Repository $REPO is now owned by $SVC_USER; pad devices and BlueZ are open to that user"
else
	remove_user_mode
fi
if [ $OWN_ROOT -eq 1 ]; then
	# -h: a symbolic link inside the repository is changed itself, never the file it points to
	live && chown -hR 0:0 "$REPO"
	live && chmod -R go-w "$REPO"
	echo "Repository $REPO is now owned by root (git pull from the window runs as root)"
elif [ -n "$EXPOSED" ]; then
	echo "WARNING (--allow-insecure): the service runs as root, but $EXPOSED can be changed by another user (owner:" \
		"$(stat -c %U "$EXPOSED")) - they (and any program of theirs) can change code that runs as root." \
		"To prevent it: clone the repository as root into /opt and install from there." >&2
fi
if live; then
	systemctl daemon-reload
	# a service that crashed into its start limit refuses every start until the counter is cleared
	systemctl reset-failed "$NAME" 2>/dev/null || true
	systemctl enable --now "$NAME"
	systemctl restart "$NAME"
fi
RUN_AS=root
[ $USER_MODE -eq 1 ] && RUN_AS="the user $SVC_USER"
echo "Service $NAME (systemd) runs as $RUN_AS: $DIR/sender_controller.py $ARGS"     # not $*: it holds the key from --key
echo "Log: journalctl -u $NAME -f (a rolled-back update: journalctl -u $NAME-rollback)"
echo "Disable any previous sender autostart - two senders at once fight over the pads."
