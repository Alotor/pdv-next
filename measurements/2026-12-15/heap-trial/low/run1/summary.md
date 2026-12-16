# run1

Peak (memory.peak): 14445 MiB; steady 270–510 s: 13152 MiB (anon 10975 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 2649 | 2645 |
| exp_shadow | 1235 | 1235 |
| backend | 1674 | 1466 |
| storybook | 1571 | 1021 |
| fe_tools | 1341 | 854 |
| exp_node | 1292 | 1137 |
| mcp | 190 | 153 |
| serena | 4117 | 3212 |
| wasm_build | 2380 | 0 |
| other | 1569 | 1404 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.4 |  |
| mcp_window | 7.9 |  |
| serena_window | 7.9 |  |
| exp_wasm_built | 8.1 | 0.21s |
| storybook_ready | 17.9 |  |
| exp_main_built | 57.8 | files=374 compiled=309 warnings=0 secs=21.27 |
| exp_node_started | 60.4 |  |
| backend_ready | 63.5 | http=200 |
| fe_wasm_built | 86.1 | 1m 08s |
| fe_shadow_started | 101.0 |  |
| fe_storybook_built | 161.0 | files=583 compiled=527 warnings=0 secs=57.55 |
| fe_main_built | 161.0 | files=1293 compiled=1273 warnings=0 secs=57.99 |
| fe_worker_built | 161.0 | files=1041 compiled=1039 warnings=0 secs=58.69 |
| editor_ready | 178.1 | attempt=1 login_s=6.4 open_s=9.0 |
