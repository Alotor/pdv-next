# run1

Peak (memory.peak): 18968 MiB; steady 270–510 s: 16831 MiB (anon 13825 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3544 | 3498 |
| exp_shadow | 2451 | 2368 |
| backend | 3232 | 2301 |
| storybook | 1436 | 859 |
| fe_tools | 1250 | 796 |
| exp_node | 1271 | 1106 |
| mcp | 160 | 123 |
| serena | 4039 | 3166 |
| wasm_build | 2067 | 0 |
| other | 1123 | 832 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 4.0 | exit=0 |
| tmux_session | 5.4 |  |
| setup_done | 5.5 |  |
| mcp_window | 8.1 |  |
| serena_window | 8.1 |  |
| exp_wasm_built | 8.3 | 0.29s |
| storybook_ready | 20.5 |  |
| exp_main_built | 59.9 | files=374 compiled=309 warnings=0 secs=21.16 |
| exp_node_started | 62.4 |  |
| backend_ready | 63.0 | http=200 |
| fe_wasm_built | 87.6 | 1m 09s |
| fe_shadow_started | 104.6 |  |
| fe_storybook_built | 163.7 | files=583 compiled=527 warnings=0 secs=57.83 |
| fe_main_built | 163.7 | files=1293 compiled=1273 warnings=0 secs=58.13 |
| fe_worker_built | 163.7 | files=1041 compiled=1039 warnings=0 secs=58.68 |
| editor_ready | 179.9 | attempt=1 login_s=6.1 open_s=8.9 |
