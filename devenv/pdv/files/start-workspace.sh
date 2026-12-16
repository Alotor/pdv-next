#!/usr/bin/env bash
# devenv-start-version: 1
#
# Start-up variables (read when set; unset means today's behaviour):
#
#   PENPOT_DEVENV_SERVICES   comma list of frontend, storybook, exporter,
#                            backend, mcp, serena, media-processor, wasm,
#                            plugins, frontend-tests; empty for no service at all
#   PENPOT_DEVENV_BACKEND_HEAP    a JVM size for the backend
#   PENPOT_DEVENV_FRONTEND_HEAP   a JVM size for shadow-cljs
#   PENPOT_DEVENV_EXPORTER_HEAP   a JVM size for the exporter
#   PENPOT_DEVENV_TEST_HEAP       a JVM size for test JVMs
#   PENPOT_DEVENV_CLEAN_CACHE     always | auto | never
#
# When PENPOT_DEVENV_SERVICES is unset, this script opens today's windows.
# When it is set, only the named services get a window (and their setup).

sudo chown penpot:users /home/penpot

cd ~;

source ~/.bashrc

PENPOT_TMUX_SESSION="penpot"
PENPOT_TMUX_ATTACH="${PENPOT_TMUX_ATTACH:-true}"

function attach_or_exit() {
    if [ "$PENPOT_TMUX_ATTACH" = "true" ]; then
        exec tmux -2 attach-session -t "$PENPOT_TMUX_SESSION"
    fi

    echo "[start-workspace.sh] tmux session '$PENPOT_TMUX_SESSION' is running detached"
    exit 0
}

function service_selected() {
    # Unset list: today's windows (mcp/serena only with their flags). Empty list: none.
    if [ -z "${PENPOT_DEVENV_SERVICES+x}" ]; then
        case "$1" in
            frontend|storybook|exporter|backend) return 0 ;;
            mcp) echo "${PENPOT_FLAGS:-}" | grep -q "enable-mcp"; return $? ;;
            serena) [ "${SERENA_ENABLED:-false}" = "true" ]; return $? ;;
            *) return 1 ;;
        esac
    fi
    case ",${PENPOT_DEVENV_SERVICES}," in
        *,"$1",*) return 0 ;;
        *) return 1 ;;
    esac
}

if tmux has-session -t "$PENPOT_TMUX_SESSION" 2>/dev/null; then
    echo "[start-workspace.sh] Reusing existing tmux session '$PENPOT_TMUX_SESSION'"
    attach_or_exit
fi

# mcp in the list enables the flag; the flag adds mcp to the list (as today).
if service_selected mcp; then
    case " ${PENPOT_FLAGS:-} " in
        *" enable-mcp "*) ;;
        *) PENPOT_FLAGS="${PENPOT_FLAGS:+$PENPOT_FLAGS }enable-mcp" ;;
    esac
fi
if echo "${PENPOT_FLAGS:-}" | grep -q "enable-mcp"; then
    if [ -n "${PENPOT_DEVENV_SERVICES+x}" ]; then
        case ",${PENPOT_DEVENV_SERVICES}," in
            *,mcp,*) ;;
            *) PENPOT_DEVENV_SERVICES="${PENPOT_DEVENV_SERVICES:+$PENPOT_DEVENV_SERVICES,}mcp" ;;
        esac
    fi
fi

# Create the tmux session first so attach can connect while setup runs.
tmux -2 new-session -d -s "$PENPOT_TMUX_SESSION"

if [ -n "${PENPOT_DEVENV_SERVICES+x}" ] && [ -z "$PENPOT_DEVENV_SERVICES" ]; then
    tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'shell'
    tmux select-window -t "$PENPOT_TMUX_SESSION:0"
    attach_or_exit
fi

if service_selected frontend || service_selected storybook; then
    echo "[start-workspace.sh] Installing frontend dependencies"
    pushd ~/penpot/frontend/
    ./scripts/setup;
    popd
fi

if service_selected exporter; then
    echo "[start-workspace.sh] Installing exporter dependencies"
    pushd ~/penpot/exporter/
    ./scripts/setup;
    popd
fi

first_window=1

if service_selected frontend; then
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'frontend watch'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'frontend watch'
        tmux select-window -t "$PENPOT_TMUX_SESSION:frontend watch"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/frontend' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" './scripts/watch app' enter
fi

if service_selected storybook; then
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'frontend storybook'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'frontend storybook'
        tmux select-window -t "$PENPOT_TMUX_SESSION:frontend storybook"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/frontend' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" './scripts/watch storybook' enter
fi

if service_selected exporter; then
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'exporter'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'exporter'
        tmux select-window -t "$PENPOT_TMUX_SESSION:exporter"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/exporter' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'rm -f target/app.js*' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" './scripts/watch' enter
    tmux split-window -v -t "$PENPOT_TMUX_SESSION"
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/exporter' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" './scripts/wait-and-start.sh' enter
fi

if service_selected backend; then
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'backend'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'backend'
        tmux select-window -t "$PENPOT_TMUX_SESSION:backend"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/backend' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" './scripts/start-dev' enter
fi

if service_selected mcp; then
    pushd ~/penpot/mcp/
    ./scripts/setup;
    pnpm run build;
    popd

    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'mcp'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'mcp'
        tmux select-window -t "$PENPOT_TMUX_SESSION:mcp"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/mcp' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" './scripts/start-mcp-devenv' enter
fi

if service_selected serena; then
    if [ -n "${SERENA_UPDATE_VERSION}" ]; then
        # update Serena (use sudo since the initial Serena installation is global; see Dockerfile)
        sudo -E uv tool install -p 3.13 serena-agent@${SERENA_UPDATE_VERSION} --prerelease=allow
    fi
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'serena'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'serena'
        tmux select-window -t "$PENPOT_TMUX_SESSION:serena"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" "serena start-mcp-server --transport streamable-http --port 14281 --project penpot --context ${SERENA_CONTEXT} --host 0.0.0.0" enter
fi

if service_selected media-processor; then
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'media-processor'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'media-processor'
        tmux select-window -t "$PENPOT_TMUX_SESSION:media-processor"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/media-processor' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'pnpm run start:dev' enter
fi

if service_selected wasm; then
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'wasm'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'wasm'
        tmux select-window -t "$PENPOT_TMUX_SESSION:wasm"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/render-wasm' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" './watch frontend' enter
fi

if service_selected plugins; then
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'plugins'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'plugins'
        tmux select-window -t "$PENPOT_TMUX_SESSION:plugins"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/plugins' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'pnpm --filter @penpot/plugins-runtime run build:watch' enter
fi

if service_selected frontend-tests; then
    if [ "$first_window" = 1 ]; then
        tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'frontend-tests'
        tmux select-window -t "$PENPOT_TMUX_SESSION:0"
        first_window=0
    else
        tmux new-window -t "$PENPOT_TMUX_SESSION" -n 'frontend-tests'
        tmux select-window -t "$PENPOT_TMUX_SESSION:frontend-tests"
    fi
    tmux send-keys -t "$PENPOT_TMUX_SESSION" 'cd penpot/frontend' enter C-l
    tmux send-keys -t "$PENPOT_TMUX_SESSION" "nodemon -C -d 2 -w target/tests --exec 'node target/tests/test.js'" enter
fi

# A selected list that named nothing usable left window 0 as a blank shell.
if [ "$first_window" = 1 ]; then
    tmux rename-window -t "$PENPOT_TMUX_SESSION:0" 'shell'
    tmux select-window -t "$PENPOT_TMUX_SESSION:0"
fi

attach_or_exit
