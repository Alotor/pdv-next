# run1

Peak (memory.peak): 18730 MiB; steady 270–510 s: 15070 MiB (anon 13638 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3489 | 3472 |
| exp_shadow | 2062 | 2061 |
| backend | 3202 | 2293 |
| storybook | 1565 | 933 |
| fe_tools | 1283 | 786 |
| exp_node | 1273 | 1103 |
| mcp | 166 | 129 |
| serena | 4041 | 3305 |
| wasm_build | 2295 | 0 |
| other | 1184 | 992 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | ./manage.sh run-devenv --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 8.0 |  |
| serena_window | 8.0 |  |
| exp_wasm_built | 8.3 | 0.33s |
| storybook_ready | 24.4 |  |
| exp_main_built | 66.3 | files=374 compiled=309 warnings=0 secs=28.22 |
| exp_node_started | 69.0 |  |
| backend_ready | 69.3 | http=200 |
| fe_wasm_built | 87.6 | 1m 19s |
| fe_shadow_started | 104.9 |  |
| fe_storybook_built | 165.1 | files=583 compiled=527 warnings=0 secs=51.76 |
| fe_main_built | 165.1 | files=1292 compiled=1272 warnings=0 secs=60.11 |
| fe_worker_built | 165.1 | files=1041 compiled=1039 warnings=0 secs=60.82 |
| editor_ready | 183.1 | attempt=1 login_s=6.1 open_s=10.1 |
