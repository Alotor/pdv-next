# run3

Peak (memory.peak): 14008 MiB; steady 270–510 s: 11860 MiB (anon 9742 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 1406 | 1373 |
| exp_shadow | 1165 | 1161 |
| backend | 1458 | 1342 |
| storybook | 1491 | 1013 |
| fe_tools | 1340 | 883 |
| exp_node | 1286 | 1130 |
| mcp | 194 | 157 |
| serena | 5329 | 3431 |
| wasm_build | 2531 | 0 |
| other | 1565 | 1403 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 7.8 |  |
| serena_window | 7.8 |  |
| exp_wasm_built | 8.1 | 0.19s |
| storybook_ready | 17.9 |  |
| exp_main_built | 60.9 | files=374 compiled=309 warnings=0 secs=23.36 |
| exp_node_started | 61.1 |  |
| backend_ready | 64.2 | http=200 |
| fe_wasm_built | 86.3 | 1m 09s |
| fe_shadow_started | 101.1 |  |
| fe_storybook_built | 167.4 | files=583 compiled=527 warnings=0 secs=64.60 |
| fe_main_built | 167.4 | files=1293 compiled=1273 warnings=0 secs=65.04 |
| fe_worker_built | 167.4 | files=1041 compiled=1039 warnings=0 secs=65.77 |
| editor_ready | 183.7 | attempt=1 login_s=6.1 open_s=9.0 |
