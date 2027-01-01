# shellcheck shell=bash
# Sourced by the rendered gates. Selects the one native renderer and the one
# exact-window capture adapter that count as evidence on this host.
miazcore_scripts="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
case "$(uname -s)" in
    Darwin)
        export WGPU_BACKEND=metal
        miazcore_adapter_backend=Metal
        miazcore_capture_window=(swift "$miazcore_scripts/macos-window-capture.swift")
        miazcore_capture_tools=(swift)
        ;;
    Linux)
        export WGPU_BACKEND=vulkan
        miazcore_adapter_backend=Vulkan
        miazcore_capture_window=(python3 "$miazcore_scripts/hyprland-window-capture.py" window)
        miazcore_capture_tools=(hyprctl grim)
        ;;
    *)
        echo "rendered gates support macOS and Linux with Hyprland" >&2
        exit 64
        ;;
esac
