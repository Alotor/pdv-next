# 02-warm-head

Peak (memory.peak): 12452 MiB; steady 270–510 s: 11177 MiB (anon 10153 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3317 | 3317 |
| exp_shadow | 1395 | 1392 |
| backend | 3249 | 3200 |
| storybook | 1528 | 934 |
| fe_tools | 1116 | 639 |
| exp_node | 1291 | 1033 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 0 | 0 |
| other | 1163 | 957 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 4.0 | exit=0 |
| tmux_session | 5.3 |  |
| setup_done | 5.4 |  |
| fe_wasm_built | 5.5 | 0.24s |
| exp_wasm_built | 8.0 | 0.18s |
| storybook_ready | 20.3 |  |
| fe_shadow_started | 27.5 |  |
| exp_main_built | 43.2 | files=374 compiled=4 warnings=0 secs=13.55 |
| exp_node_started | 43.3 |  |
| backend_ready | 54.9 | http=200 |
| fe_storybook_built | 57.1 | files=583 compiled=5 warnings=0 secs=28.93 |
| fe_worker_built | 57.1 | files=1041 compiled=4 warnings=0 secs=29.14 |
| fe_main_built | 59.2 | files=1293 compiled=5 warnings=0 secs=29.73 |
| editor_ready | 76.0 | attempt=1 login_s=6.1 open_s=9.3 |
