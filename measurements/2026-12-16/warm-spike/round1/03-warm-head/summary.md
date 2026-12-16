# 03-warm-head

Peak (memory.peak): 12583 MiB; steady 270–510 s: 12433 MiB (anon 12110 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 5165 | 5074 |
| exp_shadow | 1541 | 1541 |
| backend | 3290 | 3240 |
| storybook | 1605 | 948 |
| fe_tools | 1173 | 631 |
| exp_node | 1276 | 1038 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 0 | 0 |
| other | 1164 | 953 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| fe_wasm_built | 5.4 | 0.14s |
| exp_wasm_built | 8.4 | 0.16s |
| storybook_ready | 17.7 |  |
| fe_shadow_started | 27.3 |  |
| exp_main_built | 40.2 | files=374 compiled=4 warnings=0 secs=13.77 |
| exp_node_started | 42.4 |  |
| backend_ready | 51.6 | http=200 |
| fe_storybook_built | 56.0 | files=583 compiled=5 warnings=0 secs=27.47 |
| fe_main_built | 56.0 | files=1293 compiled=5 warnings=0 secs=27.81 |
| fe_worker_built | 56.0 | files=1041 compiled=4 warnings=0 secs=28.63 |
| editor_ready | 71.5 | attempt=1 login_s=6.5 open_s=8.4 |
