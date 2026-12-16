# run2

Peak (memory.peak): 14272 MiB; steady 270–510 s: 12393 MiB (anon 10232 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 1414 | 1387 |
| exp_shadow | 1220 | 1220 |
| backend | 1405 | 1291 |
| storybook | 1560 | 1020 |
| fe_tools | 1376 | 896 |
| exp_node | 1290 | 1122 |
| mcp | 193 | 157 |
| serena | 4696 | 3893 |
| wasm_build | 2693 | 0 |
| other | 1413 | 1399 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.4 |  |
| mcp_window | 7.9 |  |
| serena_window | 7.9 |  |
| exp_wasm_built | 8.2 | 0.22s |
| storybook_ready | 17.6 |  |
| exp_main_built | 62.8 | files=374 compiled=309 warnings=0 secs=22.99 |
| exp_node_started | 63.0 |  |
| backend_ready | 63.4 | http=200 |
| fe_wasm_built | 90.6 | 1m 09s |
| fe_shadow_started | 107.7 |  |
| fe_storybook_built | 174.5 | files=583 compiled=527 warnings=0 secs=65.57 |
| fe_main_built | 174.5 | files=1293 compiled=1273 warnings=0 secs=65.87 |
| fe_worker_built | 174.5 | files=1041 compiled=1039 warnings=0 secs=66.82 |
| editor_ready | 192.6 | attempt=1 login_s=6.9 open_s=9.0 |
