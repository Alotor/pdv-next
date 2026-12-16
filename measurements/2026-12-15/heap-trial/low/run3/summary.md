# run3

Peak (memory.peak): 14580 MiB; steady 270–510 s: 13393 MiB (anon 11246 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 2621 | 2618 |
| exp_shadow | 1204 | 1204 |
| backend | 1702 | 1484 |
| storybook | 1562 | 1041 |
| fe_tools | 1355 | 843 |
| exp_node | 1261 | 1106 |
| mcp | 194 | 157 |
| serena | 4609 | 3541 |
| wasm_build | 2736 | 0 |
| other | 1565 | 1405 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| mcp_window | 7.9 |  |
| serena_window | 7.9 |  |
| exp_wasm_built | 8.1 | 0.20s |
| storybook_ready | 17.5 |  |
| exp_main_built | 59.0 | files=374 compiled=309 warnings=0 secs=22.28 |
| exp_node_started | 61.7 |  |
| backend_ready | 62.3 | http=200 |
| fe_wasm_built | 86.9 | 1m 10s |
| fe_shadow_started | 101.9 |  |
| fe_storybook_built | 158.9 | files=583 compiled=527 warnings=0 secs=55.56 |
| fe_main_built | 158.9 | files=1293 compiled=1273 warnings=0 secs=56.03 |
| fe_worker_built | 158.9 | files=1041 compiled=1039 warnings=0 secs=56.55 |
| editor_ready | 176.0 | attempt=1 login_s=6.4 open_s=8.9 |
