# run1

Peak (memory.peak): 14050 MiB; steady 270–510 s: 11690 MiB (anon 9535 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 1423 | 1417 |
| exp_shadow | 1137 | 1136 |
| backend | 1448 | 1316 |
| storybook | 1530 | 1023 |
| fe_tools | 1335 | 877 |
| exp_node | 1285 | 1121 |
| mcp | 194 | 157 |
| serena | 4314 | 3241 |
| wasm_build | 2451 | 0 |
| other | 1563 | 1399 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 7.9 |  |
| serena_window | 7.9 |  |
| exp_wasm_built | 8.2 | 0.21s |
| storybook_ready | 17.9 |  |
| exp_main_built | 62.8 | files=374 compiled=309 warnings=0 secs=23.54 |
| exp_node_started | 65.6 |  |
| backend_ready | 68.5 | http=200 |
| fe_wasm_built | 88.7 | 1m 11s |
| fe_shadow_started | 105.7 |  |
| fe_storybook_built | 172.5 | files=583 compiled=527 warnings=0 secs=66.46 |
| fe_main_built | 172.5 | files=1293 compiled=1273 warnings=0 secs=66.89 |
| fe_worker_built | 174.6 | files=1041 compiled=1039 warnings=0 secs=68.30 |
| editor_ready | 191.9 | attempt=1 login_s=6.2 open_s=9.1 |
