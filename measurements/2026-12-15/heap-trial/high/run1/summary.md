# run1

Peak (memory.peak): 15234 MiB; steady 270–510 s: 13958 MiB (anon 11804 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 2768 | 2767 |
| exp_shadow | 1349 | 1348 |
| backend | 2145 | 1668 |
| storybook | 1531 | 974 |
| fe_tools | 1364 | 860 |
| exp_node | 1303 | 1136 |
| mcp | 191 | 154 |
| serena | 4171 | 3650 |
| wasm_build | 2317 | 0 |
| other | 1569 | 1395 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 4.0 | exit=0 |
| tmux_session | 5.4 |  |
| setup_done | 5.5 |  |
| mcp_window | 8.0 |  |
| serena_window | 8.0 |  |
| exp_wasm_built | 8.3 | 0.21s |
| storybook_ready | 18.3 |  |
| exp_main_built | 59.7 | files=374 compiled=309 warnings=0 secs=21.56 |
| exp_node_started | 62.3 |  |
| backend_ready | 65.6 | http=200 |
| fe_wasm_built | 87.8 | 1m 10s |
| fe_shadow_started | 102.7 |  |
| fe_storybook_built | 162.6 | files=583 compiled=527 warnings=0 secs=57.97 |
| fe_main_built | 162.6 | files=1293 compiled=1273 warnings=0 secs=57.85 |
| fe_worker_built | 162.6 | files=1041 compiled=1039 warnings=0 secs=58.59 |
| editor_ready | 179.8 | attempt=1 login_s=6.4 open_s=8.7 |
