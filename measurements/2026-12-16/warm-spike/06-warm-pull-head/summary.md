# 06-warm-pull-head

Peak (memory.peak): 16485 MiB; steady 270–510 s: 15132 MiB (anon 14486 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 4003 | 4002 |
| exp_shadow | 4197 | 4197 |
| backend | 3260 | 3227 |
| storybook | 2463 | 1754 |
| fe_tools | 1086 | 623 |
| exp_node | 1300 | 1055 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 1961 | 0 |
| other | 1569 | 932 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 11.8 |  |
| storybook_ready | 19.2 |  |
| fe_wasm_built | 44.4 | 31.80s |
| exp_wasm_built | 49.3 | 3.70s |
| backend_ready | 57.7 | http=200 |
| fe_shadow_started | 66.7 |  |
| exp_main_built | 95.9 | files=374 compiled=309 warnings=0 secs=29.33 |
| exp_node_started | 98.5 |  |
| fe_storybook_built | 140.5 | files=583 compiled=527 warnings=0 secs=72.25 |
| fe_main_built | 140.5 | files=1293 compiled=1273 warnings=0 secs=72.53 |
| fe_worker_built | 140.5 | files=1041 compiled=1039 warnings=0 secs=73.29 |
| editor_ready | 158.3 | attempt=1 login_s=5.9 open_s=9.7 |
