# 01-cold-head

Peak (memory.peak): 14391 MiB; steady 270–510 s: 13434 MiB (anon 11133 MiB)

| Group | Peak MiB | Steady MiB |
|---|---|---|
| fe_shadow | 3594 | 3581 |
| exp_shadow | 2055 | 2055 |
| backend | 3265 | 3215 |
| storybook | 1588 | 965 |
| fe_tools | 1156 | 626 |
| exp_node | 1296 | 1048 |
| mcp | 0 | 0 |
| serena | 0 | 0 |
| wasm_build | 2424 | 0 |
| other | 1158 | 954 |

| Event | Elapsed s | Detail |
|---|---|---|
| start_command | 0.0 | /home/alotor/projects/pdv-next/pdv ws start --ws 2 |
| container_running | 2.1 |  |
| start_command_done | 3.0 | exit=0 |
| tmux_session | 3.1 |  |
| setup_done | 5.3 |  |
| storybook_ready | 16.8 |  |
| exp_wasm_built | 34.8 | 27.54s |
| backend_ready | 59.0 | http=200 |
| fe_wasm_built | 75.0 | 39.44s |
| exp_main_built | 77.6 | files=374 compiled=309 warnings=0 secs=16.82 |
| exp_node_started | 79.8 |  |
| fe_shadow_started | 94.6 |  |
| fe_storybook_built | 149.1 | files=583 compiled=527 warnings=0 secs=54.07 |
| fe_main_built | 149.1 | files=1293 compiled=1273 warnings=0 secs=54.42 |
| fe_worker_built | 151.2 | files=1041 compiled=1039 warnings=0 secs=55.14 |
| editor_ready | 167.8 | attempt=1 login_s=6.1 open_s=8.9 |
