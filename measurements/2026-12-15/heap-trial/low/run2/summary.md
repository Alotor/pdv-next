# run2

Peak (memory.peak): 15546 MiB; steady 270–510 s: 13968 MiB (anon 11838 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 2691 | 2684 |
| exp_shadow | 1403 | 1403 |
| backend | 1660 | 1562 |
| storybook | 1721 | 1018 |
| fe_tools | 1359 | 844 |
| exp_node | 1299 | 1127 |
| mcp | 194 | 157 |
| serena | 5051 | 3796 |
| wasm_build | 2104 | 0 |
| other | 1568 | 1399 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 7.9 |  |
| serena_window | 7.9 |  |
| exp_wasm_built | 8.2 | 0.20s |
| storybook_ready | 17.0 |  |
| exp_main_built | 59.6 | files=374 compiled=309 warnings=0 secs=22.36 |
| exp_node_started | 62.1 |  |
| backend_ready | 62.4 | http=200 |
| fe_wasm_built | 89.5 | 1m 08s |
| fe_shadow_started | 104.5 |  |
| fe_storybook_built | 164.4 | files=583 compiled=527 warnings=0 secs=58.25 |
| fe_main_built | 164.4 | files=1293 compiled=1273 warnings=0 secs=58.12 |
| fe_worker_built | 164.4 | files=1041 compiled=1039 warnings=0 secs=58.86 |
| editor_ready | 181.6 | attempt=1 login_s=6.5 open_s=8.5 |
