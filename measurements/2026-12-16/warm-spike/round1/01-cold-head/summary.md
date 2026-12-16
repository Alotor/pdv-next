# 01-cold-head

Peak (memory.peak): 13967 MiB; steady 270–510 s: 12260 MiB (anon 11344 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3493 | 3476 |
| exp_shadow | 2455 | 2452 |
| backend | 3224 | 3161 |
| storybook | 1496 | 966 |
| fe_tools | 1067 | 610 |
| exp_node | 1280 | 1034 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 2564 | 0 |
| other | 1125 | 954 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| exp_wasm_built | 5.4 | 0.23s |
| storybook_ready | 24.1 |  |
| exp_main_built | 58.7 | files=374 compiled=309 warnings=0 secs=23.41 |
| exp_node_started | 60.9 |  |
| backend_ready | 61.2 | http=200 |
| fe_wasm_built | 76.9 | 1m 09s |
| fe_shadow_started | 91.7 |  |
| fe_storybook_built | 146.9 | files=583 compiled=527 warnings=0 secs=55.30 |
| fe_main_built | 149.0 | files=1293 compiled=1273 warnings=0 secs=55.65 |
| fe_worker_built | 149.0 | files=1041 compiled=1039 warnings=0 secs=56.31 |
| editor_ready | 167.1 | attempt=1 login_s=6.5 open_s=9.8 |
