# shellcheck shell=bash
# ssh-opts.sh — Sourced by run.sh and deploy.sh: sets MDT_KEY and SSH_OPTS.
#
# Only the key of mdt is offered: with several keys in the agent, the board would close the
# connection before the right one is tried ("Too many authentication failures").

MDT_KEY="$HOME/.config/mdt/keys/mdt.key"
if [ ! -f "$MDT_KEY" ]; then
    echo "Error: mdt key not found at $MDT_KEY" >&2
    echo "  Run: mdt shell (to generate key on first connection)" >&2
    exit 1
fi

SSH_OPTS=(-i "$MDT_KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o ConnectTimeout=5)

# In the container of apps/coral.sh the user has no entry in /etc/passwd, and ssh refuses to
# run without one ("No user exists for uid"). libnss_wrapper adds the entry for this process
# only. The container is new each time, so it does not keep the board's host key either.
if ! getent passwd "$(id -u)" > /dev/null; then
    if [ ! -e "$HOME/.passwd" ]; then
        echo "coral:x:$(id -u):$(id -g)::$HOME:/bin/sh" > "$HOME/.passwd"
    fi
    export LD_PRELOAD=libnss_wrapper.so NSS_WRAPPER_PASSWD="$HOME/.passwd" NSS_WRAPPER_GROUP=/etc/group
    SSH_OPTS+=(-o UserKnownHostsFile=/dev/null -o LogLevel=ERROR)
fi
