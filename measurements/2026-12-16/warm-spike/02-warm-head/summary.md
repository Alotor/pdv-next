# 02-warm-head

Peak (memory.peak): 12442 MiB; steady 270–510 s: 11319 MiB (anon 10688 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3496 | 3496 |
| exp_shadow | 1745 | 1745 |
| backend | 3233 | 3170 |
| storybook | 1580 | 975 |
| fe_tools | 1165 | 628 |
| exp_node | 1289 | 1037 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 0 | 0 |
| other | 1164 | 956 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| fe_wasm_built | 5.4 | 0.12s |
| exp_wasm_built | 8.3 | 0.20s |
| storybook_ready | 20.6 |  |
| fe_shadow_started | 27.9 |  |
| exp_main_built | 41.0 | files=374 compiled=4 warnings=0 secs=12.99 |
| exp_node_started | 43.3 |  |
| backend_ready | 52.5 | http=200 |
| fe_storybook_built | 56.7 | files=583 compiled=5 warnings=0 secs=28.00 |
| fe_worker_built | 56.7 | files=1041 compiled=4 warnings=0 secs=28.19 |
| fe_main_built | 56.7 | files=1293 compiled=5 warnings=0 secs=28.74 |
| editor_ready | 73.6 | attempt=1 login_s=6.2 open_s=8.8 |
