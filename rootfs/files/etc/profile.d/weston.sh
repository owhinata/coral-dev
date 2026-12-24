# Let shells of the user that runs weston.service reach the compositor.
if [ -S /run/weston/wayland-1 ] && [ -O /run/weston ]; then
  : "${XDG_RUNTIME_DIR:=/run/weston}"
  : "${WAYLAND_DISPLAY:=/run/weston/wayland-1}"
  export XDG_RUNTIME_DIR WAYLAND_DISPLAY
fi
