# 10-warm-switch-b

Peak (memory.peak): 13043 MiB; steady 270–510 s: 11794 MiB (anon 10666 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3553 | 3549 |
| exp_shadow | 1727 | 1727 |
| backend | 3267 | 3201 |
| storybook | 1651 | 928 |
| fe_tools | 1199 | 630 |
| exp_node | 1275 | 1041 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1855 | 0 |
| other | 718 | 613 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| storybook_ready | 14.3 |  |
| fe_wasm_built | 40.1 | 34.57s |
| exp_wasm_built | 53.1 | 10.28s |
| backend_ready | 53.3 | http=200 |
| fe_shadow_started | 57.7 |  |
| exp_main_built | 88.5 | files=372 compiled=80 warnings=0 secs=20.69 |
| exp_node_started | 90.7 |  |
| fe_storybook_built | 113.8 | files=583 compiled=174 warnings=0 secs=55.08 |
| fe_main_built | 115.9 | files=1292 compiled=744 warnings=0 secs=55.43 |
| fe_worker_built | 115.9 | files=1041 compiled=144 warnings=0 secs=56.41 |
| editor_ready | 133.5 | attempt=1 login_s=7.3 open_s=9.5 |
