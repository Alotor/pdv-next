# 09-warm-switch-a

Peak (memory.peak): 13264 MiB; steady 270–510 s: 12080 MiB (anon 11032 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3607 | 3582 |
| exp_shadow | 2083 | 2083 |
| backend | 3260 | 3192 |
| storybook | 1682 | 877 |
| fe_tools | 1160 | 673 |
| exp_node | 1279 | 1043 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1424 | 0 |
| other | 875 | 606 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| storybook_ready | 17.2 |  |
| fe_wasm_built | 39.7 | 33.04s |
| backend_ready | 48.3 | http=200 |
| exp_wasm_built | 50.5 | 10.21s |
| fe_shadow_started | 57.3 |  |
| exp_main_built | 82.7 | files=372 compiled=80 warnings=0 secs=18.08 |
| exp_node_started | 84.9 |  |
| fe_storybook_built | 112.7 | files=583 compiled=174 warnings=0 secs=54.51 |
| fe_main_built | 112.7 | files=1291 compiled=743 warnings=0 secs=54.86 |
| fe_worker_built | 112.7 | files=1041 compiled=144 warnings=0 secs=55.78 |
| editor_ready | 130.6 | attempt=1 login_s=6.6 open_s=9.2 |
