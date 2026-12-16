# 04-cold-head

Peak (memory.peak): 14417 MiB; steady 270–510 s: 13483 MiB (anon 11527 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3316 | 3316 |
| exp_shadow | 2599 | 2599 |
| backend | 3306 | 3254 |
| storybook | 1519 | 991 |
| fe_tools | 1148 | 685 |
| exp_node | 1278 | 1036 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 2724 | 0 |
| other | 965 | 957 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| exp_wasm_built | 5.4 | 0.14s |
| storybook_ready | 17.6 |  |
| exp_main_built | 50.0 | files=374 compiled=309 warnings=0 secs=19.39 |
| exp_node_started | 52.7 |  |
| backend_ready | 53.3 | http=200 |
| fe_wasm_built | 75.5 | 1m 01s |
| fe_shadow_started | 88.1 |  |
| fe_storybook_built | 140.8 | files=583 compiled=527 warnings=0 secs=51.79 |
| fe_main_built | 140.8 | files=1293 compiled=1273 warnings=0 secs=52.16 |
| fe_worker_built | 140.8 | files=1041 compiled=1039 warnings=0 secs=52.76 |
| editor_ready | 157.3 | attempt=1 login_s=6.0 open_s=8.7 |
