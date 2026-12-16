# 08-warm-switch-b

Peak (memory.peak): 13001 MiB; steady 270–510 s: 11690 MiB (anon 10584 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3191 | 3191 |
| exp_shadow | 2077 | 2077 |
| backend | 3301 | 3131 |
| storybook | 1560 | 906 |
| fe_tools | 1203 | 649 |
| exp_node | 1288 | 1044 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1040 | 0 |
| other | 906 | 611 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| storybook_ready | 13.7 |  |
| fe_wasm_built | 36.1 | 30.47s |
| backend_ready | 44.4 | http=200 |
| exp_wasm_built | 46.6 | 9.49s |
| fe_shadow_started | 51.0 |  |
| exp_main_built | 80.8 | files=372 compiled=80 warnings=0 secs=18.70 |
| exp_node_started | 80.8 |  |
| fe_storybook_built | 103.4 | files=583 compiled=174 warnings=0 secs=50.96 |
| fe_main_built | 103.4 | files=1292 compiled=744 warnings=0 secs=51.36 |
| fe_worker_built | 105.5 | files=1041 compiled=144 warnings=0 secs=52.21 |
| editor_ready | 121.1 | attempt=1 login_s=5.8 open_s=8.7 |
