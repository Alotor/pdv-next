# run1

Peak (memory.peak): 19744 MiB; steady 270–510 s: 17684 MiB (anon 14546 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3548 | 3536 |
| exp_shadow | 2888 | 2887 |
| backend | 3310 | 2420 |
| storybook | 1374 | 863 |
| fe_tools | 1221 | 799 |
| exp_node | 1278 | 1117 |
| mcp | 163 | 126 |
| serena | 4079 | 3215 |
| wasm_build | 2462 | 0 |
| other | 1048 | 945 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 2.1 |  |
| start_command_done | 4.0 | exit=0 |
| tmux_session | 5.4 |  |
| setup_done | 5.5 |  |
| mcp_window | 8.1 |  |
| serena_window | 8.1 |  |
| exp_wasm_built | 8.2 | 0.34s |
| storybook_ready | 20.7 |  |
| exp_main_built | 60.5 | files=374 compiled=309 warnings=0 secs=23.01 |
| exp_node_started | 63.3 |  |
| backend_ready | 66.3 | http=200 |
| fe_wasm_built | 88.7 | 1m 13s |
| fe_shadow_started | 105.8 |  |
| fe_storybook_built | 163.6 | files=583 compiled=527 warnings=0 secs=56.80 |
| fe_main_built | 163.6 | files=1293 compiled=1273 warnings=0 secs=57.09 |
| fe_worker_built | 163.6 | files=1041 compiled=1039 warnings=0 secs=57.67 |
| editor_ready | 180.2 | attempt=1 login_s=6.6 open_s=8.9 |
