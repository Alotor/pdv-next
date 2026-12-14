# run3

Peak (memory.peak): 18547 MiB; steady 270–510 s: 15327 MiB (anon 14236 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3496 | 3488 |
| exp_shadow | 2605 | 2605 |
| backend | 3240 | 2335 |
| storybook | 1407 | 871 |
| fe_tools | 1322 | 793 |
| exp_node | 1262 | 1100 |
| mcp | 182 | 126 |
| serena | 4749 | 3359 |
| wasm_build | 2318 | 0 |
| other | 1193 | 1001 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | ./manage.sh run-devenv --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.4 |  |
| exp_wasm_built | 5.5 | 0.18s |
| mcp_window | 7.9 |  |
| serena_window | 7.9 |  |
| storybook_ready | 25.1 |  |
| exp_main_built | 64.9 | files=374 compiled=309 warnings=0 secs=26.25 |
| exp_node_started | 65.1 |  |
| backend_ready | 67.6 | http=200 |
| fe_wasm_built | 88.1 | 1m 19s |
| fe_shadow_started | 105.1 |  |
| fe_storybook_built | 162.8 | files=583 compiled=527 warnings=0 secs=57.38 |
| fe_main_built | 162.8 | files=1292 compiled=1272 warnings=0 secs=57.72 |
| fe_worker_built | 162.8 | files=1041 compiled=1039 warnings=0 secs=58.31 |
| editor_ready | 179.9 | attempt=1 login_s=5.9 open_s=9.2 |
