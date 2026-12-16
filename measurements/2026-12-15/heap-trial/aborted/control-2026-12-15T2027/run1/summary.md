# run1

Peak (memory.peak): 20944 MiB; steady 270–510 s: 17640 MiB (anon 13839 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 2915 | 2914 |
| exp_shadow | 2622 | 2587 |
| backend | 3253 | 2508 |
| storybook | 1442 | 859 |
| fe_tools | 1230 | 769 |
| exp_node | 1274 | 1095 |
| mcp | 162 | 125 |
| serena | 4748 | 3425 |
| wasm_build | 2666 | 0 |
| other | 948 | 922 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 --agentic |
| container_running | 5.2 |  |
| start_command_done | 7.0 | exit=0 |
| tmux_session | 8.4 |  |
| setup_done | 8.5 |  |
| mcp_window | 10.8 |  |
| serena_window | 10.8 |  |
| exp_wasm_built | 11.1 | 0.39s |
| storybook_ready | 30.6 |  |
| exp_main_built | 70.0 | files=374 compiled=309 warnings=0 secs=27.22 |
| exp_node_started | 70.2 |  |
| backend_ready | 73.4 | http=200 |
| fe_wasm_built | 91.3 | 1m 18s |
| fe_shadow_started | 106.3 |  |
| fe_storybook_built | 168.0 | files=583 compiled=527 warnings=0 secs=59.91 |
| fe_main_built | 168.0 | files=1293 compiled=1273 warnings=0 secs=60.29 |
| fe_worker_built | 168.0 | files=1041 compiled=1039 warnings=0 secs=61.07 |
| editor_ready | 184.4 | attempt=1 login_s=6.6 open_s=9.0 |
